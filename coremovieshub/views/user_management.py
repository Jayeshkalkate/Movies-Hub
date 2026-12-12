"""Staff-only MoviesHub account and Telegram member management."""

from __future__ import annotations

import logging

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from coremovieshub.models import MembershipVerification, UserActivityEvent
from coremovieshub.services.telegram_accounts import is_member_status, sync_channel_membership
from coremovieshub.services.user_activity import record_user_activity
from coremovieshub.services.telegram_api import method_url

logger = logging.getLogger(__name__)


def _telegram_api(method: str, *, params: dict):
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise RuntimeError("Telegram bot is not configured")
    response = requests.post(
        method_url(method, token=token),
        json=params,
        timeout=(5, 15),
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(payload.get("description") or "Telegram API rejected the request")
    return payload.get("result")


def _fetch_channel_member(telegram_id: str):
    channel_id = getattr(settings, "MAIN_CHANNEL_ID", None)
    if channel_id is None:
        raise RuntimeError("MAIN_CHANNEL_ID is not configured")
    result = _telegram_api(
        "getChatMember", params={"chat_id": channel_id, "user_id": int(telegram_id)}
    )
    telegram_user = result.get("user") or {}
    status = result.get("status", "left")
    is_member = result.get("is_member")
    return telegram_user, status, is_member


def _kick_from_channel(telegram_id: str) -> bool:
    """Kick a member; return False if Telegram did not allow the follow-up unban."""
    channel_id = getattr(settings, "MAIN_CHANNEL_ID", None)
    if channel_id is None:
        raise RuntimeError("MAIN_CHANNEL_ID is not configured")
    _telegram_api(
        "banChatMember",
        params={"chat_id": channel_id, "user_id": int(telegram_id), "revoke_messages": False},
    )
    try:
        _telegram_api(
            "unbanChatMember",
            params={"chat_id": channel_id, "user_id": int(telegram_id), "only_if_banned": True},
        )
    except Exception as exc:  # noqa: BLE001 - the successful ban still removed the user
        logger.warning("Telegram member was banned but follow-up unban failed (%s)", type(exc).__name__)
        return False
    return True


@staff_member_required
def user_management(request):
    # Include every existing MoviesHub account, not only accounts that have
    # already opened their profile or linked Telegram. Backfill only the small
    # one-to-one membership record; this does not invent Telegram identity data.
    User = get_user_model()
    missing_memberships = [
        MembershipVerification(user_id=user_id)
        for user_id in User.objects.exclude(
            pk__in=MembershipVerification.objects.values("user_id")
        ).values_list("pk", flat=True).iterator()
    ]
    if missing_memberships:
        MembershipVerification.objects.bulk_create(missing_memberships, ignore_conflicts=True, batch_size=500)

    memberships = (
        MembershipVerification.objects.select_related("user", "admin_paused_by")
        .annotate(
            activity_count=Count("user__activity_events", distinct=True),
            last_activity=Max("user__activity_events__created_at"),
        )
        .order_by("-last_activity", "-created_at")
    )

    owner_username = (getattr(settings, "MOVIESHUB_OWNER_USERNAME", "") or "").strip()
    owner_user = User.objects.filter(username__iexact=owner_username).first() if owner_username else None

    query = request.GET.get("q", "").strip()[:100]
    status_filter = request.GET.get("status", "all")
    if query:
        memberships = memberships.filter(
            Q(user__username__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
            | Q(telegram_username__icontains=query)
            | Q(telegram_id__icontains=query)
        )

    if status_filter == "active":
        memberships = memberships.filter(
            membership_status=True, admin_paused=False, user__is_active=True
        )
    elif status_filter == "paused":
        memberships = memberships.filter(Q(admin_paused=True) | Q(user__is_active=False))
    elif status_filter == "left":
        memberships = memberships.filter(
            membership_status=False, admin_paused=False
        ).exclude(telegram_id__isnull=True).exclude(telegram_id="")
    elif status_filter == "telegram":
        memberships = memberships.exclude(telegram_id__isnull=True).exclude(telegram_id="")
    elif status_filter == "website":
        memberships = memberships.filter(Q(telegram_id__isnull=True) | Q(telegram_id=""))

    stats = {
        "known_members": MembershipVerification.objects.exclude(telegram_id__isnull=True).exclude(telegram_id="").count(),
        "active_members": MembershipVerification.objects.filter(
            membership_status=True, admin_paused=False, user__is_active=True
        ).count(),
        "paused_members": MembershipVerification.objects.filter(
            Q(admin_paused=True) | Q(user__is_active=False)
        ).count(),
        "telegram_accounts": MembershipVerification.objects.filter(
            account_created_from_telegram=True
        ).count(),
        "total_accounts": User.objects.count(),
    }

    page_obj = Paginator(memberships, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/user_management.html", {
        "memberships": page_obj,
        "page_obj": page_obj,
        "query": query,
        "status_filter": status_filter,
        "stats": stats,
        "owner_user": owner_user,
        "owner_user_id": owner_user.pk if owner_user else None,
        "telegram_bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", ""),
        "main_channel_configured": getattr(settings, "MAIN_CHANNEL_ID", None) is not None,
    })


@staff_member_required
def user_management_detail(request, membership_id):
    membership = get_object_or_404(
        MembershipVerification.objects.select_related("user", "admin_paused_by"),
        pk=membership_id,
    )
    events = UserActivityEvent.objects.filter(user=membership.user).select_related("actor")
    event_page = Paginator(events, 50).get_page(request.GET.get("page"))
    owner_username = (getattr(settings, "MOVIESHUB_OWNER_USERNAME", "") or "").strip()
    is_platform_owner = bool(owner_username and membership.user.username.casefold() == owner_username.casefold())
    context = {
        "membership": membership,
        "managed_user": membership.user,
        "is_platform_owner": is_platform_owner,
        "is_protected_account": bool(is_platform_owner or membership.user.is_staff or membership.user.is_superuser),
        "events": event_page,
        "page_obj": event_page,
        "watchlist_count": membership.user.watchlist_set.count(),
        "rating_count": membership.user.movie_ratings.count(),
        "download_count": events.filter(event_type=UserActivityEvent.EventType.MOVIE_DOWNLOAD).count(),
        "view_count": events.filter(event_type=UserActivityEvent.EventType.MOVIE_VIEWED).count(),
    }
    return render(request, "dashboard/user_detail.html", context)


@staff_member_required
@require_POST
def add_existing_telegram_member(request):
    telegram_id = request.POST.get("telegram_id", "").strip()
    if not telegram_id.isdigit() or len(telegram_id) > 20:
        messages.error(request, "Enter a valid numeric Telegram user ID.")
        return redirect("user_management")

    try:
        telegram_user, status, is_member = _fetch_channel_member(telegram_id)
        if telegram_user.get("is_bot"):
            messages.error(request, "Bot accounts are not added as MoviesHub members.")
            return redirect("user_management")
        if not is_member_status(status, is_member):
            messages.error(request, "That Telegram account is not currently a member of the configured channel.")
            return redirect("user_management")
        profile = {
            "id": telegram_user.get("id"),
            "first_name": telegram_user.get("first_name", ""),
            "last_name": telegram_user.get("last_name", ""),
            "username": telegram_user.get("username", ""),
            "language_code": telegram_user.get("language_code", ""),
        }
        membership = sync_channel_membership(
            chat_id=settings.MAIN_CHANNEL_ID,
            telegram_user=profile,
            status=status,
            is_member=is_member,
            record_join_event=False,
        )
        if not membership:
            messages.error(request, "MoviesHub could not create or link this account.")
            return redirect("user_management")
        record_user_activity(
            membership.user,
            UserActivityEvent.EventType.ADMIN_ADDED,
            "Existing Telegram channel member synced by staff",
            actor=request.user,
            metadata={"source": "staff_member_sync"},
        )
        messages.success(request, f"Synced Telegram member {membership.user.username} with MoviesHub.")
    except Exception as exc:  # noqa: BLE001 - report a safe message, keep tokens private
        logger.warning("Staff Telegram member sync failed (%s)", type(exc).__name__)
        messages.error(request, "Telegram could not verify that user. Check the bot permissions, channel ID and Telegram user ID.")
    return redirect("user_management")


@staff_member_required
@require_POST
def user_management_action(request, membership_id):
    membership = get_object_or_404(
        MembershipVerification.objects.select_related("user"), pk=membership_id
    )
    user = membership.user
    action = request.POST.get("action", "").strip()

    owner_username = (getattr(settings, "MOVIESHUB_OWNER_USERNAME", "") or "").strip()
    is_platform_owner = bool(owner_username and user.username.casefold() == owner_username.casefold())
    if is_platform_owner or user.is_staff or user.is_superuser or user.pk == request.user.pk:
        messages.error(request, "For safety, the platform owner, staff accounts and your own account cannot be changed from this screen.")
        return redirect("user_management_detail", membership_id=membership.pk)

    if action == "pause":
        if not membership.admin_paused:
            membership.was_active_before_admin_pause = bool(user.is_active)
            membership.admin_paused = True
            membership.admin_paused_at = timezone.now()
            membership.admin_paused_by = request.user
            membership.save(update_fields=[
                "admin_paused", "admin_paused_at", "admin_paused_by",
                "was_active_before_admin_pause",
            ])
            user.is_active = False
            user.save(update_fields=["is_active"])
            record_user_activity(user, UserActivityEvent.EventType.ADMIN_PAUSED,
                "MoviesHub account access paused by staff", actor=request.user)
            messages.success(request, "Account access paused. Telegram channel membership is unchanged.")
        else:
            messages.info(request, "This account is already paused.")

    elif action == "resume":
        membership.admin_paused = False
        membership.admin_paused_at = None
        membership.admin_paused_by = None
        membership.save(update_fields=["admin_paused", "admin_paused_at", "admin_paused_by"])
        user.is_active = bool(membership.was_active_before_admin_pause)
        user.save(update_fields=["is_active"])
        record_user_activity(user, UserActivityEvent.EventType.ADMIN_RESUMED,
            "MoviesHub account access resumed by staff", actor=request.user)
        messages.success(request, "Account access resumed. Telegram membership is still checked separately.")

    elif action == "remove_channel":
        if not membership.telegram_id:
            messages.error(request, "This account has no linked Telegram user ID.")
        else:
            try:
                can_rejoin = _kick_from_channel(membership.telegram_id)
                membership.membership_status = False
                membership.save(update_fields=["membership_status"])
                record_user_activity(user, UserActivityEvent.EventType.CHANNEL_REMOVED,
                    "Removed from the official Telegram channel by staff", actor=request.user)
                if can_rejoin:
                    messages.success(request, "Member removed from the Telegram channel. They can rejoin unless separately banned.")
                else:
                    messages.warning(request, "The member was removed, but Telegram did not confirm the unban. They may remain blocked from rejoining; review their ban status in Telegram.")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Telegram channel removal failed (%s)", type(exc).__name__)
                messages.error(request, "Telegram could not remove this member. Check that the bot is an administrator with permission to restrict members.")

    elif action == "delete":
        username = user.username
        deletion_event = record_user_activity(
            user,
            UserActivityEvent.EventType.ADMIN_DELETED,
            "MoviesHub account deleted by staff",
            actor=request.user,
        )
        if deletion_event:
            # Keep an anonymous audit trail, not the deleted person's profile
            # or Telegram identifiers. Historical event metadata is limited to
            # the action/movie context, not contact details or device data.
            UserActivityEvent.objects.filter(user=user).update(
                user=None, target_username="Deleted account", target_telegram_id=""
            )
        user.delete()
        messages.success(request, f"MoviesHub account {username} and its linked account data were deleted. The Telegram subscription was not changed.")
        return redirect("user_management")

    else:
        messages.error(request, "Unknown account action.")

    return redirect("user_management_detail", membership_id=membership.pk)


@staff_member_required
@require_POST
def update_user_admin_note(request, membership_id):
    membership = get_object_or_404(MembershipVerification.objects.select_related("user"), pk=membership_id)
    note = request.POST.get("admin_note", "").strip()[:4000]
    membership.admin_note = note
    membership.save(update_fields=["admin_note"])
    record_user_activity(
        membership.user,
        UserActivityEvent.EventType.ADMIN_NOTE_UPDATED,
        "Staff updated the account management note",
        actor=request.user,
    )
    messages.success(request, "Staff note saved.")
    return redirect("user_management_detail", membership_id=membership.pk)

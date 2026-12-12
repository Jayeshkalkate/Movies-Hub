"""Staff-only MoviesHub website account management."""

from __future__ import annotations

import logging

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
from coremovieshub.services.user_activity import record_user_activity

logger = logging.getLogger(__name__)



@staff_member_required
def user_management(request):
    # Ensure each website account has a moderation record for pause/resume controls.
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
        )

    if status_filter == "active":
        memberships = memberships.filter(admin_paused=False, user__is_active=True)
    elif status_filter == "paused":
        memberships = memberships.filter(Q(admin_paused=True) | Q(user__is_active=False))

    stats = {
        "paused_members": MembershipVerification.objects.filter(
            Q(admin_paused=True) | Q(user__is_active=False)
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
            messages.success(request, "MoviesHub account access paused.")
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
        messages.success(request, "MoviesHub account access resumed.")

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
        messages.success(request, f"MoviesHub account {username} and its linked account data were deleted. ")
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

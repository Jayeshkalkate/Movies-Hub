# coremovieshub/views.py
"""
MoviesHub views.

Sections:
    1. Telegram singleton
    2. Telegram webhook
    3. Playback / download
    4. Movie browsing (detail, category, search, list)
    5. Watchlist
    6. Account / profile
    7. Account access
    8. Admin (staff-only) views
    9. Static pages (home / about / contact)
   10. Utilities
   11. Multiverse (cinematic universes)
"""

from __future__ import annotations

import json
import logging

from coremovieshub.utils.log_sanitizer import sanitize_external_error
from datetime import timedelta

import requests
from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import OperationalError, transaction
from django.db.models import F, Q, Prefetch, Avg, Count
from django.http import (
    HttpResponseRedirect,
    JsonResponse,
    StreamingHttpResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from telegram import Bot, Update

from ..forms import (
    CategoryForm,
    CustomUserChangeForm,
    CustomUserCreationForm,
    TelegramMovieEditForm,
    TelegramMovieUploadForm,
    DownloadRightsReviewForm,
)
from ..models import (
    Category,
    CinematicUniverse,
    ContentRequest,
    DownloadRightsReviewAudit,
    MovieRating,
    TelegramDigestSubscription,
    TelegramChannel,
    TelegramMovie,
    TMDBMovie,
    UniverseMembership,
    WatchList,
)
from ..services.gemini_search import (
    parse_query_to_filters,
    rank_titles_with_gemini,
)
from ..services.recommendations import get_recommendations
from ..services.personalized_recommendations import get_personalized_recommendations
from ..services.where_to_watch import get_watch_options
from ..services.telegram_upload import upload_video_to_channel
from ..services.universe_linker import auto_link_movie

logger = logging.getLogger(__name__)





def _filter_movie_management_queryset(movies, *, q="", category_id="", rights_status=""):
    """Apply the same filters to the paginated list and cross-page bulk selection."""
    q = (q or "").strip()
    if q:
        movies = movies.filter(title__icontains=q)

    if category_id:
        try:
            category_pk = int(category_id)
        except (TypeError, ValueError):
            category_pk = None
        if category_pk is not None:
            movies = movies.filter(category_id=category_pk)

    rights_status = (rights_status or "").strip()
    if rights_status == "awaiting_review":
        movies = movies.filter(download_rights_status__in=["not_reviewed", "pending"])
    elif rights_status in {"not_reviewed", "pending", "rejected"}:
        movies = movies.filter(download_rights_status=rights_status)
    elif rights_status == "approved":
        movies = movies.filter(download_rights_status="approved").filter(
            Q(download_rights_valid_until__isnull=True)
            | Q(download_rights_valid_until__gte=timezone.localdate())
        )
    elif rights_status == "expired":
        movies = movies.filter(
            download_rights_status="approved",
            download_rights_valid_until__lt=timezone.localdate(),
        )
    return movies


@staff_member_required
def movie_management(request):
    q = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    rights_status = request.GET.get("rights_status", "").strip()
    movies = _filter_movie_management_queryset(
        TelegramMovie.objects.select_related("category", "channel").order_by("-created_at", "-pk"),
        q=q,
        category_id=category_id,
        rights_status=rights_status,
    )

    paginator = Paginator(movies, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "admin/movie_management.html",
        {
            "movies": page_obj,
            "page_obj": page_obj,
            "categories": Category.objects.all().order_by("name"),
            "search_query": q,
            "selected_category": category_id,
            "selected_rights_status": rights_status,
            "rights_status_choices": TelegramMovie.DOWNLOAD_RIGHTS_STATUS_CHOICES,
            "rights_basis_choices": TelegramMovie.DOWNLOAD_RIGHTS_CHOICES,
            "rights_pending_count": TelegramMovie.objects.filter(download_rights_status__in=["not_reviewed", "pending"]).count(),
            "filtered_movie_count": paginator.count,
        },
    )


@staff_member_required
def bulk_review_movie_rights(request):
    """Apply one documented decision to selected movies in one atomic transaction.

    A cross-page selection is represented by the active list filters, not by a
    potentially huge array of browser-supplied primary keys. Explicit selections
    remain available for the current page. Record-level invalid data is skipped;
    database errors roll back the whole eligible batch and its audit snapshots.
    """
    if request.method != "POST":
        return redirect("movie_management")

    form = DownloadRightsReviewForm(request.POST, allow_existing_approval_data=True)
    if not form.is_valid():
        errors = "; ".join(
            f"{field}: {', '.join(error_list)}"
            for field, error_list in form.errors.items()
        )
        messages.error(request, f"Bulk review was not applied. {errors}")
        return redirect("movie_management")

    all_matching = request.POST.get("select_all_matching") == "1"
    excluded_ids = []
    for raw_id in request.POST.getlist("exclude_movie_ids"):
        try:
            excluded_ids.append(int(raw_id))
        except (TypeError, ValueError):
            continue

    missing_or_malformed = 0
    if all_matching:
        selected_queryset = _filter_movie_management_queryset(
            TelegramMovie.objects.all(),
            q=request.POST.get("selection_q", ""),
            category_id=request.POST.get("selection_category", ""),
            rights_status=request.POST.get("selection_rights_status", ""),
        ).exclude(pk__in=excluded_ids)
        eligible_count = selected_queryset.count()
        selected_count = eligible_count
    else:
        parsed_ids = []
        for raw_id in request.POST.getlist("movie_ids"):
            try:
                parsed_ids.append(int(raw_id))
            except (TypeError, ValueError):
                missing_or_malformed += 1
        parsed_ids = list(dict.fromkeys(parsed_ids))
        selected_queryset = TelegramMovie.objects.filter(pk__in=parsed_ids)
        found_ids = set(selected_queryset.values_list("pk", flat=True))
        missing_or_malformed += len(set(parsed_ids) - found_ids)
        eligible_count = len(found_ids)
        selected_count = len(parsed_ids) + missing_or_malformed

    if selected_count == 0:
        messages.error(request, "No matching movies were selected; no changes were made.")
        return redirect("movie_management")
    if eligible_count == 0:
        messages.warning(
            request,
            f"Bulk review complete. Selected: {selected_count}; succeeded: 0; skipped: 0; "
            f"failed: {missing_or_malformed}. No matching records were found.",
        )
        return redirect("movie_management")

    data = form.cleaned_data
    decision = data["decision"]
    status = {"approve": "approved", "pending": "pending", "reject": "rejected"}[decision]
    authorized = decision == "approve"
    reviewed_at = timezone.now()
    update_fields = [
        "download_authorized", "download_rights_status", "download_rights_reviewed_by",
        "download_rights_reviewed_at", "updated_at", "download_rights_basis",
        "download_rights_reference", "download_rights_scope", "download_rights_valid_until",
        "download_rights_review_notes",
    ]

    succeeded = 0
    skipped = 0
    failed = missing_or_malformed
    skipped_titles = []

    try:
        with transaction.atomic():
            locked_movies = selected_queryset.select_for_update().order_by("pk")
            updates = []
            audit_rows = []
            for movie in locked_movies.iterator(chunk_size=500):
                # Never create a rights decision against a malformed, untitled row.
                if not (movie.title or "").strip():
                    skipped += 1
                    skipped_titles.append(f"ID {movie.pk} (missing title)")
                    continue

                # Blank optional fields mean "leave the previously recorded value
                # intact". This avoids erasing evidence or review notes in a bulk run.
                if data.get("rights_basis"):
                    movie.download_rights_basis = data["rights_basis"]
                if data.get("evidence_reference"):
                    movie.download_rights_reference = data["evidence_reference"]
                if data.get("distribution_scope"):
                    movie.download_rights_scope = data["distribution_scope"].strip()
                elif data.get("telegram_distribution_confirmed"):
                    existing_scope = (movie.download_rights_scope or "").strip()
                    if "telegram channel distribution" not in existing_scope.casefold():
                        movie.download_rights_scope = (
                            f"Telegram channel distribution; {existing_scope}"
                            if existing_scope else "Telegram channel distribution"
                        )[:300]
                if data.get("valid_until") is not None:
                    movie.download_rights_valid_until = data["valid_until"]
                if (data.get("reviewer_notes") or "").strip():
                    movie.download_rights_review_notes = data["reviewer_notes"].strip()

                # A bulk approval may reuse evidence already recorded on each
                # selected title. Validate the final per-title record before
                # changing its approval state; incomplete records are skipped.
                if decision == "approve":
                    missing_fields = []
                    if movie.download_rights_basis not in dict(TelegramMovie.DOWNLOAD_RIGHTS_CHOICES):
                        missing_fields.append("legal basis")
                    if not movie.download_rights_reference:
                        missing_fields.append("evidence reference")
                    if "telegram channel distribution" not in (movie.download_rights_scope or "").casefold():
                        missing_fields.append("Telegram distribution confirmation")
                    if movie.download_rights_valid_until and movie.download_rights_valid_until < timezone.localdate():
                        missing_fields.append("expired permission")
                    if missing_fields:
                        skipped += 1
                        skipped_titles.append(f"ID {movie.pk} ({', '.join(missing_fields)})")
                        continue

                movie.download_rights_status = status
                movie.download_authorized = authorized
                movie.download_rights_reviewed_by = request.user
                movie.download_rights_reviewed_at = reviewed_at
                movie.updated_at = reviewed_at
                updates.append(movie)
                audit_rows.append(DownloadRightsReviewAudit(
                    movie=movie,
                    movie_title=movie.title[:255],
                    decision=decision,
                    rights_basis=movie.download_rights_basis,
                    evidence_reference=movie.download_rights_reference,
                    distribution_scope=movie.download_rights_scope,
                    valid_until=movie.download_rights_valid_until,
                    reviewer_notes=movie.download_rights_review_notes,
                    reviewed_by=request.user,
                    reviewed_at=reviewed_at,
                ))
                if len(updates) >= 500:
                    TelegramMovie.objects.bulk_update(updates, update_fields, batch_size=500)
                    DownloadRightsReviewAudit.objects.bulk_create(audit_rows, batch_size=500)
                    succeeded += len(updates)
                    updates.clear()
                    audit_rows.clear()

            if updates:
                TelegramMovie.objects.bulk_update(updates, update_fields, batch_size=500)
                DownloadRightsReviewAudit.objects.bulk_create(audit_rows, batch_size=500)
                succeeded += len(updates)

    except Exception:  # noqa: BLE001 - transaction must fail closed on any persistence error.
        logger.exception("Bulk download-rights review failed; transaction rolled back")
        failed += max(eligible_count - skipped, 0)
        succeeded = 0
        messages.error(
            request,
            f"Bulk review rolled back. Selected: {selected_count}; succeeded: 0; "
            f"skipped: {skipped}; failed: {failed}. No eligible record changes were kept.",
        )
        return redirect("movie_management")

    if skipped_titles:
        details = "; ".join(skipped_titles[:5])
        if len(skipped_titles) > 5:
            details += f"; and {len(skipped_titles) - 5} more"
    else:
        details = ""

    decision_label = {"approve": "approved", "pending": "marked pending", "reject": "rejected"}[decision]
    summary = (
        f"Bulk rights review complete ({decision_label}). Selected: {selected_count}; "
        f"succeeded: {succeeded}; skipped: {skipped}; failed: {failed}."
    )
    if details:
        summary += f" Skipped records: {details}."
    if decision == "approve":
        summary += " Confirm the supplied evidence and scope cover every selected title."
    if failed:
        summary += " Some selected IDs were missing or malformed."
    if succeeded:
        messages.success(request, summary)
    else:
        messages.warning(request, summary)
    return redirect("movie_management")


@staff_member_required
def review_movie_rights(request, movie_id):
    movie = get_object_or_404(TelegramMovie, pk=movie_id)
    if request.method == "POST":
        form = DownloadRightsReviewForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            decision = data["decision"]
            reviewed_at = timezone.now()
            if data.get("rights_basis"):
                movie.download_rights_basis = data["rights_basis"]
            if data.get("evidence_reference"):
                movie.download_rights_reference = data["evidence_reference"]
            if data.get("distribution_scope"):
                movie.download_rights_scope = data["distribution_scope"].strip()
            elif data.get("telegram_distribution_confirmed"):
                existing_scope = (movie.download_rights_scope or "").strip()
                if "telegram channel distribution" not in existing_scope.casefold():
                    movie.download_rights_scope = (
                        f"Telegram channel distribution; {existing_scope}"
                        if existing_scope else "Telegram channel distribution"
                    )[:300]
            if data.get("valid_until") is not None:
                movie.download_rights_valid_until = data["valid_until"]
            if (data.get("reviewer_notes") or "").strip():
                movie.download_rights_review_notes = data["reviewer_notes"].strip()
            movie.download_rights_reviewed_by = request.user
            movie.download_rights_reviewed_at = reviewed_at

            if decision == "approve":
                movie.download_rights_status = "approved"
                movie.download_authorized = True
                message = f"Website distribution approved for '{movie.title}'."
            elif decision == "reject":
                movie.download_rights_status = "rejected"
                movie.download_authorized = False
                message = f"Website distribution rejected for '{movie.title}'."
            else:
                movie.download_rights_status = "pending"
                movie.download_authorized = False
                message = f"Rights review for '{movie.title}' remains pending."

            movie.updated_at = reviewed_at
            with transaction.atomic():
                movie.save(update_fields=[
                    "download_authorized", "download_rights_basis", "download_rights_reference",
                    "download_rights_status", "download_rights_scope", "download_rights_valid_until",
                    "download_rights_review_notes", "download_rights_reviewed_by",
                    "download_rights_reviewed_at", "updated_at",
                ])
                DownloadRightsReviewAudit.objects.create(
                    movie=movie,
                    movie_title=movie.title[:255],
                    decision=decision,
                    rights_basis=movie.download_rights_basis,
                    evidence_reference=movie.download_rights_reference,
                    distribution_scope=movie.download_rights_scope,
                    valid_until=movie.download_rights_valid_until,
                    reviewer_notes=movie.download_rights_review_notes,
                    reviewed_by=request.user,
                    reviewed_at=reviewed_at,
                )
            messages.success(request, message)
            return redirect("movie_management")
    else:
        initial = {
            "decision": "approve" if movie.download_rights_status == "approved" else "pending",
            "rights_basis": movie.download_rights_basis,
            "evidence_reference": movie.download_rights_reference,
            "distribution_scope": movie.download_rights_scope,
            "valid_until": movie.download_rights_valid_until,
            "reviewer_notes": movie.download_rights_review_notes,
        }
        form = DownloadRightsReviewForm(initial=initial)

    return render(request, "admin/review_download_rights.html", {"movie": movie, "form": form})


@staff_member_required
def add_category(request):
    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                f'Category "{form.cleaned_data["name"]}" added successfully!',
            )
            return redirect("add_category")
    else:
        form = CategoryForm()

    categories = Category.objects.all().order_by("name")
    return render(
        request,
        "categories/add_category.html",
        {"form": form, "categories": categories},
    )


@staff_member_required
def delete_movie(request, movie_id):
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    if request.method == "POST":
        movie.delete()
        messages.success(request, "Movie deleted successfully.")
        return redirect("movie_management")

    return render(
        request,
        "admin/delete_movie.html",
        {"movie": movie},
    )


@staff_member_required
def upload_movie(request):
    if request.method == "POST":
        form = TelegramMovieUploadForm(request.POST, request.FILES)

        if form.is_valid():
            category = form.cleaned_data["category"]

            try:
                channel = TelegramChannel.objects.get(category=category)
            except TelegramChannel.DoesNotExist:
                messages.error(
                    request,
                    f"No Telegram channel configured for "
                    f"category '{category.name}'.",
                )
                return redirect("upload_movie")

            caption = (
                f"{form.cleaned_data['title']}\n"
                f"Year: {form.cleaned_data.get('year', 'N/A')}\n"
                f"Quality: {form.cleaned_data.get('quality', 'N/A')}"
            )

            try:
                sent_message = async_to_sync(upload_video_to_channel)(
                    file_obj=request.FILES["movie_file"],
                    chat_id=channel.chat_id,
                    caption=caption,
                )
            except Exception as exc:  # noqa: BLE001
                # Telegram exceptions may include Bot API URLs containing the
                # bot token. Never expose or log their unredacted text.
                logger.error(
                    "Telegram upload failed (%s): %s",
                    type(exc).__name__,
                    sanitize_external_error(exc, limit=500),
                )
                messages.error(
                    request,
                    "Telegram upload failed. Check the bot/channel settings and try again.",
                )
                return redirect("upload_movie")

            public_username = (getattr(getattr(sent_message, "chat", None), "username", "") or "").strip().lstrip("@")
            if public_username and channel.public_username != public_username:
                channel.public_username = public_username
                channel.save(update_fields=["public_username"])

            movie = form.save(commit=False)
            movie.channel = channel
            movie.telegram_message_id = sent_message.message_id

            # Capture file_id from either video or document
            if sent_message.video:
                movie.telegram_file_id = sent_message.video.file_id
                if sent_message.video.file_size:
                    movie.file_size = f"{round(sent_message.video.file_size / (1024 ** 3), 2)} GB"
                    movie.file_size_bytes = sent_message.video.file_size
            elif sent_message.document:
                movie.telegram_file_id = sent_message.document.file_id
                if sent_message.document.file_size:
                    movie.file_size = f"{round(sent_message.document.file_size / (1024 ** 3), 2)} GB"
                    movie.file_size_bytes = sent_message.document.file_size

            # Build the t.me/c/... link
            chat_link_part = str(channel.chat_id)
            if chat_link_part.startswith("-100"):
                chat_link_part = chat_link_part[4:]

            movie.telegram_message_link = (
                f"https://t.me/c/{chat_link_part}/{sent_message.message_id}"
            )
            movie.save()

            # Same auto-distribution the bot uses: no manual multiverse
            # linking step needed for titles already in the registry.
            try:
                auto_link_movie(movie)
            except Exception:
                logger.exception("auto_link_movie failed for upload %s", movie.pk)

            messages.success(
                request, f"Movie '{movie.title}' uploaded successfully!"
            )
            return redirect("admin_dashboard")

    else:
        form = TelegramMovieUploadForm()

    return render(request, "admin/upload_movie.html", {"form": form})


@staff_member_required
def edit_movie(request, movie_id):
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    if request.method == "POST":
        form = TelegramMovieEditForm(
            request.POST, request.FILES, instance=movie
        )
        if form.is_valid():
            saved = form.save()
            # Title/year may have changed → try to re-link it into the
            # correct multiverse. Safe to call any time.
            try:
                auto_link_movie(saved)
            except Exception:
                logger.exception("auto_link_movie failed on edit for %s", saved.pk)
            messages.success(request, "Movie updated successfully.")
            return redirect("movie_management")
    else:
        form = TelegramMovieEditForm(instance=movie)

    return render(
        request,
        "admin/edit_movie.html",
        {"form": form, "movie": movie},
    )


@staff_member_required
def admin_dashboard(request):
    stats = {
        "total_movies": TelegramMovie.objects.count(),
        "open_content_requests": ContentRequest.objects.filter(status__in=["new", "reviewing", "searching"]).count(),
        "total_categories": Category.objects.count(),
        "total_channels": TelegramChannel.objects.count(),
        "total_universes": CinematicUniverse.objects.count(),
        "active_accounts": get_user_model().objects.filter(is_active=True).count(),
        "latest_movies": (
            TelegramMovie.objects
            .select_related("category")
            .order_by("-created_at")[:10]
        ),
        "top_movies": TelegramMovie.objects.order_by("-views")[:10],
        "rights_pending_count": TelegramMovie.objects.filter(download_rights_status__in=["not_reviewed", "pending"]).count(),
        "rights_approved_count": TelegramMovie.objects.filter(
            download_rights_status="approved", download_authorized=True
        ).filter(
            Q(download_rights_valid_until__isnull=True)
            | Q(download_rights_valid_until__gte=timezone.localdate())
        ).count(),
        "rights_rejected_count": TelegramMovie.objects.filter(download_rights_status="rejected").count(),
        "rights_expired_count": TelegramMovie.objects.filter(download_rights_status="approved", download_rights_valid_until__lt=timezone.localdate()).count(),
        "rights_review_queue": (
            TelegramMovie.objects
            .filter(download_rights_status__in=["not_reviewed", "pending"])
            .select_related("category")
            .order_by("created_at", "id")[:6]
        ),
    }
    owner_username = (getattr(settings, "MOVIESHUB_OWNER_USERNAME", "") or "").strip()
    User = get_user_model()
    stats.update({
        "owner_user": User.objects.filter(username__iexact=owner_username).first() if owner_username else None,
        "telegram_bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", ""),
    })
    return render(request, "dashboard/admin_dashboard.html", stats)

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





@staff_member_required
def movie_management(request):
    movies = (
        TelegramMovie.objects
        .select_related("category", "channel")
        .order_by("-created_at")
    )

    # Optional filters
    q = request.GET.get("q", "").strip()
    if q:
        movies = movies.filter(title__icontains=q)

    category_id = request.GET.get("category")
    if category_id:
        movies = movies.filter(category_id=category_id)

    rights_status = request.GET.get("rights_status", "").strip()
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
        },
    )


@staff_member_required
def bulk_review_movie_rights(request):
    """Apply one documented rights-review decision to selected movie records."""
    if request.method != "POST":
        return redirect("movie_management")

    raw_ids = request.POST.getlist("movie_ids")
    movie_ids = []
    for raw_id in raw_ids:
        try:
            movie_ids.append(int(raw_id))
        except (TypeError, ValueError):
            continue
    movie_ids = list(dict.fromkeys(movie_ids))

    if not movie_ids:
        messages.error(request, "Select at least one movie first.")
        return redirect("movie_management")
    if len(movie_ids) > 100:
        messages.error(request, "Select no more than 100 movies in one bulk review.")
        return redirect("movie_management")

    form = DownloadRightsReviewForm(request.POST)
    if not form.is_valid():
        errors = "; ".join(
            f"{field}: {', '.join(error_list)}"
            for field, error_list in form.errors.items()
        )
        messages.error(request, f"Bulk review was not applied. {errors}")
        return redirect("movie_management")

    data = form.cleaned_data
    movies = list(TelegramMovie.objects.filter(pk__in=movie_ids))
    if len(movies) != len(movie_ids):
        messages.error(request, "One or more selected movies could not be found. No changes were made.")
        return redirect("movie_management")

    decision = data["decision"]
    status = {"approve": "approved", "pending": "pending", "reject": "rejected"}[decision]
    authorized = decision == "approve"
    reviewed_at = timezone.now()
    update_fields = [
        "download_authorized", "download_rights_basis", "download_rights_reference",
        "download_rights_status", "download_rights_scope", "download_rights_valid_until",
        "download_rights_review_notes", "download_rights_reviewed_by",
        "download_rights_reviewed_at", "updated_at",
    ]

    with transaction.atomic():
        for movie in movies:
            movie.download_rights_basis = data.get("rights_basis") or ""
            movie.download_rights_reference = data.get("evidence_reference") or ""
            movie.download_rights_scope = data.get("distribution_scope") or ""
            movie.download_rights_valid_until = data.get("valid_until")
            movie.download_rights_review_notes = (data.get("reviewer_notes") or "").strip()
            movie.download_rights_reviewed_by = request.user
            movie.download_rights_reviewed_at = reviewed_at
            movie.download_rights_status = status
            movie.download_authorized = authorized
            movie.save(update_fields=update_fields)

    decision_label = {"approve": "approved", "pending": "marked pending", "reject": "rejected"}[decision]
    messages.success(request, f"{len(movies)} selected movie(s) {decision_label} in one bulk review.")
    return redirect("movie_management")


@staff_member_required
def review_movie_rights(request, movie_id):
    movie = get_object_or_404(TelegramMovie, pk=movie_id)
    if request.method == "POST":
        form = DownloadRightsReviewForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            decision = data["decision"]
            movie.download_rights_basis = data.get("rights_basis") or ""
            movie.download_rights_reference = data.get("evidence_reference") or ""
            movie.download_rights_scope = data.get("distribution_scope") or ""
            movie.download_rights_valid_until = data.get("valid_until")
            movie.download_rights_review_notes = (data.get("reviewer_notes") or "").strip()
            movie.download_rights_reviewed_by = request.user
            movie.download_rights_reviewed_at = timezone.now()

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

            movie.save(update_fields=[
                "download_authorized", "download_rights_basis", "download_rights_reference",
                "download_rights_status", "download_rights_scope", "download_rights_valid_until",
                "download_rights_review_notes", "download_rights_reviewed_by",
                "download_rights_reviewed_at", "updated_at",
            ])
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

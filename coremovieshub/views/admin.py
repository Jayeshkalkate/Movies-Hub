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
    7. Verification flow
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
from django.db import OperationalError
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
)
from ..models import (
    Category,
    CinematicUniverse,
    ContentRequest,
    MembershipVerification,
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
from ..telegram_utils import (
    check_telegram_membership,
    generate_verification_code,
)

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

    paginator = Paginator(movies, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "admin/movie_management.html",
        {
            "movies": page_obj,
            "page_obj": page_obj,
            "categories": Category.objects.all().order_by("name"),
        },
    )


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
        "verified_users": MembershipVerification.objects.filter(
            membership_status=True, admin_paused=False, user__is_active=True
        ).count(),
        "known_telegram_members": MembershipVerification.objects.exclude(
            telegram_id__isnull=True
        ).exclude(telegram_id="").count(),
        "latest_movies": (
            TelegramMovie.objects
            .select_related("category")
            .order_by("-created_at")[:10]
        ),
        "top_movies": TelegramMovie.objects.order_by("-views")[:10],
        "unverified_users": MembershipVerification.objects.filter(
            membership_status=False
        ).count(),
    }
    owner_username = (getattr(settings, "MOVIESHUB_OWNER_USERNAME", "") or "").strip()
    User = get_user_model()
    stats.update({
        "owner_user": User.objects.filter(username__iexact=owner_username).first() if owner_username else None,
        "telegram_bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", ""),
    })
    return render(request, "dashboard/admin_dashboard.html", stats)

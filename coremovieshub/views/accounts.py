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
from datetime import timedelta

import requests
from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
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
from ..services.user_activity import record_user_activity
from ..models import (
    Category,
    CinematicUniverse,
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





@login_required
def edit_profile(request):
    if request.method == "POST":
        form = CustomUserChangeForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            record_user_activity(request.user, "profile_updated", "Updated MoviesHub profile")
            messages.success(request, "Profile updated successfully.")
            return redirect("profile")
    else:
        form = CustomUserChangeForm(instance=request.user)

    return render(request, "accounts/edit_profile.html", {"form": form})


def register(request):
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            record_user_activity(user, "account_created", "Created a MoviesHub website account")
            messages.success(request, "Registration successful!")
            return redirect("home")
    else:
        form = CustomUserCreationForm()

    return render(request, "accounts/register.html", {"form": form})


def content_access_consent(request):
    """Collect or withdraw the explicit consent required for media delivery."""
    if not request.user.is_authenticated:
        return redirect("login")

    next_url = request.GET.get("next") or request.POST.get("next") or ""
    safe_next = next_url if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ) else ""

    if request.method == "POST":
        action = request.POST.get("action", "accept")
        if action == "withdraw":
            request.user.content_access_consent = False
            request.user.content_access_consent_at = None
            request.user.content_access_consent_version = ""
            request.user.save(update_fields=[
                "content_access_consent",
                "content_access_consent_at",
                "content_access_consent_version",
            ])
            messages.success(request, "MoviesHub playback and download consent has been withdrawn.")
            return redirect("profile")

        if request.POST.get("accept_terms") == "on":
            request.user.content_access_consent = True
            request.user.content_access_consent_at = timezone.now()
            request.user.content_access_consent_version = getattr(
                settings, "CONTENT_ACCESS_CONSENT_VERSION", "1"
            )
            request.user.save(update_fields=[
                "content_access_consent",
                "content_access_consent_at",
                "content_access_consent_version",
            ])
            messages.success(request, "MoviesHub playback and download access is enabled.")
            return redirect(safe_next or "video_list")

        messages.error(request, "Please tick the agreement checkbox to enable playback and downloads.")

    current_version = getattr(settings, "CONTENT_ACCESS_CONSENT_VERSION", "1")
    has_current_consent = bool(
        request.user.content_access_consent
        and request.user.content_access_consent_version == current_version
    )
    return render(
        request,
        "accounts/content_access_consent.html",
        {
            "next_url": safe_next,
            "consent_version": current_version,
            "has_consent": has_current_consent,
        },
    )


@login_required
def profile(request):
    current_version = getattr(settings, "CONTENT_ACCESS_CONSENT_VERSION", "1")
    has_media_consent = bool(
        request.user.content_access_consent
        and request.user.content_access_consent_version == current_version
    )
    return render(
        request,
        "accounts/profile.html",
        {"has_media_consent": has_media_consent},
    )

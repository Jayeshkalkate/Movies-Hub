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
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.db.models import F, Q, Prefetch, Avg, Count
from django.http import (
    HttpResponseRedirect,
    JsonResponse,
    StreamingHttpResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from coremovieshub.services.featured import get_homepage_featured_movies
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





def healthz(request):
    """DB-free health check.

    The CORS header lets the static loader page (another origin) read the answer;
    while the service is asleep Render replies without it, so the loader keeps waiting.
    """
    response = JsonResponse({"status": "ok"})
    response["Access-Control-Allow-Origin"] = "*"
    response["Cache-Control"] = "no-store"
    return response


def contact(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        email = request.POST.get("email", "").strip()
        subject = request.POST.get("subject", "").strip()
        message = request.POST.get("message", "").strip()

        if not (name and email and subject and message):
            messages.error(request, "Please fill in all fields.")
            return redirect("contact")

        full_message = (
            f"Name: {name}\n"
            f"Email: {email}\n\n"
            f"Message:\n{message}"
        )

        recipient = getattr(settings, "CONTACT_EMAIL", None) or settings.EMAIL_HOST_USER

        try:
            send_mail(
                subject=f"MoviesHub Contact: {subject}",
                message=full_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient],
                fail_silently=False,
            )
            messages.success(request, "Your message has been sent successfully!")
        except Exception as exc:  # noqa: BLE001
            logger.exception("Contact form email failed: %s", exc)
            messages.error(
                request,
                "Failed to send message. Please try again later.",
            )

        return redirect("contact")

    # Context for the GET branch (contact info panel)
    def _setting(name: str, default: str = "") -> str:
        return getattr(settings, name, default) or default

    return render(
        request,
        "home/contact.html",
        {
            "contact_email": _setting("CONTACT_EMAIL", "support@movieshub.com"),
            "contact_instagram": _setting("CONTACT_INSTAGRAM"),
            "contact_linkedin": _setting("CONTACT_LINKEDIN"),
            "contact_github": _setting("CONTACT_GITHUB"),
            "contact_portfolio": _setting("CONTACT_PORTFOLIO"),
            "contact_bot_url": _setting("CONTACT_BOT_URL"),
            "contact_group_url": _setting("CONTACT_GROUP_URL"),
            "contact_channel_url": _setting("CONTACT_CHANNEL_URL"),
        },
    )


def favicon(request):
    """Browsers always request /favicon.ico; point them at the real logo (no more 404 noise)."""
    from django.contrib.staticfiles.storage import staticfiles_storage
    from django.http import HttpResponse, HttpResponsePermanentRedirect

    try:
        return HttpResponsePermanentRedirect(
            staticfiles_storage.url("images/movieshublogo.png")
        )
    except Exception:  # noqa: BLE001 - e.g. manifest missing before collectstatic
        return HttpResponse(status=204)


def about(request):
    return render(request, "home/about.html")


def home(request):
    """
    Home page. Resilient to DB outages so the marketing page still
    renders even if Postgres is temporarily unavailable.
    """
    latest_movies: list = []
    featured_movies: list = []
    categories: list = []
    featured_universes: list = []
    has_media_consent = False

    try:
        latest_movies = list(
            TelegramMovie.objects
            .select_related("category", "channel")
            .order_by("-created_at")[:12]
        )
        featured_movies = get_homepage_featured_movies(limit=8)
        categories = list(Category.objects.all().order_by("name"))
        featured_universes = list(
            CinematicUniverse.objects
            .filter(is_featured=True)
            .order_by("name")[:6]
        )

        if request.user.is_authenticated:
            current_version = getattr(settings, "CONTENT_ACCESS_CONSENT_VERSION", "1")
            has_media_consent = bool(
                request.user.content_access_consent
                and request.user.content_access_consent_version == current_version
            )

    except DatabaseError as exc:
        logger.exception("Home page DB error: %s", exc)
        # Fall through to empty defaults

    return render(
        request,
        "home/home.html",
        {
            "latest_movies": latest_movies,
            "featured_movies": featured_movies,
            "featured_spotlight": featured_movies[0] if featured_movies else None,
            "featured_supporting": featured_movies[1:4],
            "categories": categories,
            "featured_universes": featured_universes,
            "has_media_consent": has_media_consent,
        },
    )

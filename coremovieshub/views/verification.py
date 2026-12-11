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
from urllib.parse import urlencode

import requests
from asgiref.sync import async_to_sync
from django.conf import settings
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
from django.utils.http import url_has_allowed_host_and_scheme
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





def verification_expired(verification: MembershipVerification) -> bool:
    """Return True if the verification is older than 7 days."""
    if not verification.verified_at:
        return True
    return (timezone.now() - verification.verified_at) > timedelta(days=7)


def _safe_next_url(request):
    """Return a same-host next URL only; never permit an open redirect."""
    candidate = request.GET.get("next", "")
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return ""


@login_required
def verify_telegram(request):
    """
    Render the verification instructions page.

    The verification code is regenerated ONLY if it doesn't already
    exist — refreshing the page must not invalidate the bot link that
    the user has already opened.
    """
    verification, created = MembershipVerification.objects.get_or_create(
        user=request.user
    )

    next_url = _safe_next_url(request)
    if verification.membership_status:
        messages.info(request, "You are already verified!")
        return redirect(next_url or "video_list")

    # Only generate a fresh code when one doesn't exist yet
    if not verification.verification_code:
        generate_verification_code(request.user)
        # Re-read — generate_verification_code saves it
        verification.refresh_from_db(fields=["verification_code"])
        code = verification.verification_code
    else:
        code = verification.verification_code

    bot_username = settings.TELEGRAM_BOT_USERNAME
    telegram_deep_link = f"https://t.me/{bot_username}?start=verify_{code}"

    return render(
        request,
        "telegram/verify.html",
        {
            "telegram_deep_link": telegram_deep_link,
            "channel_url": getattr(settings, "TELEGRAM_CHANNEL_URL", ""),
            "is_verified": verification.membership_status,
            "next_url": next_url,
        },
    )


@login_required
def join_channel(request, movie_id):
    """
    Require channel membership before allowing a specific download.

    NOTE: `check_telegram_membership` is an async function and must be
    called through `async_to_sync`, otherwise it returns a truthy
    coroutine object and every check silently passes.
    """
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    verification = (
        MembershipVerification.objects
        .filter(user=request.user, membership_status=True)
        .first()
    )
    if not verification or not verification.telegram_id:
        messages.warning(request, "Please verify your Telegram account first.")
        return redirect("verify_telegram")

    if request.method == "POST":
        try:
            is_member = async_to_sync(check_telegram_membership)(
                int(verification.telegram_id),
                movie.channel.chat_id,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "join_channel: check_telegram_membership failed: %s", exc
            )
            is_member = False

        if is_member:
            messages.success(request, "Verification successful.")
            return redirect("download_movie", movie_id=movie.id)

        messages.error(request, "Please join the channel first.")

    return render(
        request,
        "telegram/join_channel.html",
        {"movie": movie},
    )


@login_required
def check_verification(request):
    """
    Verify endpoint.

    Behaviour:
      * AJAX request (X-Requested-With: XMLHttpRequest) → always JSON.
        This is the branch that `check_status.html` polls against.
      * Non-AJAX GET → friendly redirect.
    """
    verification, _ = MembershipVerification.objects.get_or_create(
        user=request.user
    )
    next_url = _safe_next_url(request)

    # ─── AJAX branch must come FIRST ───
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({
            "verified": verification.membership_status,
            "telegram_id": verification.telegram_id or None,
            "next_url": next_url or None,
        })

    # ─── Regular browser visit ───
    if verification.membership_status:
        messages.success(request, "You are already verified! Enjoy the videos.")
        return redirect(next_url or "video_list")

    messages.warning(
        request,
        "You are not verified yet. Please join the Telegram channel and verify.",
    )
    return redirect(f"/verify/?{urlencode({'next': next_url})}") if next_url else redirect("verify_telegram")

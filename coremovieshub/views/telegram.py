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

from ..bot import get_application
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





_telegram_app = None



@csrf_exempt
@require_http_methods(["POST"])
def telegram_webhook(request):
    """
    Receive updates from Telegram.

    Telegram authenticates via the `X-Telegram-Bot-Api-Secret-Token`
    header set when the webhook was registered (set_webhook command).
    """
    secret_token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if secret_token != settings.TELEGRAM_SECRET:
        logger.warning("Webhook rejected: bad secret token")
        return JsonResponse({"error": "Unauthorized"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        logger.warning("Webhook received malformed JSON: %s", exc)
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    # One-line diagnostic — helpful but not spammy
    kind = next(iter(data.keys() - {"update_id"}), "unknown")
    logger.info("Webhook update: type=%s id=%s", kind, data.get("update_id"))

    try:
        app = get_telegram_app()
        update = Update.de_json(data, app.bot)
        async_to_sync(app.process_update)(update)
        return JsonResponse({"status": "ok"})
    except Exception as exc:  # noqa: BLE001
        logger.exception("Webhook processing failed: %s", exc)
        return JsonResponse(
            {"error": "Internal server error", "details": str(exc)},
            status=500,
        )


def get_telegram_app():
    """Return the singleton Telegram bot application."""
    global _telegram_app
    if _telegram_app is None:
        _telegram_app = get_application()
    return _telegram_app

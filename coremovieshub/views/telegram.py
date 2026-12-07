"""Telegram webhook ingress. Keep this endpoint fast and side-effect-light."""

from __future__ import annotations

import hmac
import json
import logging

from django.conf import settings
from django.db import IntegrityError, DatabaseError
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from ..models import TelegramWebhookUpdate


logger = logging.getLogger(__name__)
MAX_WEBHOOK_BODY_BYTES = 1024 * 1024


@csrf_exempt
@require_POST
def telegram_webhook(request):
    """Validate and enqueue an update, then acknowledge Telegram immediately.

    Metadata lookups and Telegram handler execution are processed by the
    ``process_telegram_updates`` management command, never inside Gunicorn.
    """
    expected = str(getattr(settings, "TELEGRAM_SECRET", "") or "")
    supplied = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    authenticated = False
    if expected and supplied:
        try:
            authenticated = hmac.compare_digest(
                supplied.encode("utf-8"), expected.encode("utf-8")
            )
        except (AttributeError, UnicodeError, TypeError):
            authenticated = False
    if not authenticated:
        logger.warning("Telegram webhook rejected: invalid secret header")
        return JsonResponse({"error": "Unauthorized"}, status=403)

    # Reject oversized requests from the header before reading the body.
    content_length = request.META.get("CONTENT_LENGTH", "")
    if content_length:
        try:
            declared_length = int(content_length)
            if declared_length < 0:
                return JsonResponse({"error": "Invalid Content-Length"}, status=400)
            if declared_length > MAX_WEBHOOK_BODY_BYTES:
                return JsonResponse({"error": "Payload too large"}, status=413)
        except (TypeError, ValueError):
            return JsonResponse({"error": "Invalid Content-Length"}, status=400)

    body = request.body
    if len(body) > MAX_WEBHOOK_BODY_BYTES:
        return JsonResponse({"error": "Payload too large"}, status=413)

    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"error": "Invalid update payload"}, status=400)

    update_id = data.get("update_id")
    if isinstance(update_id, bool) or not isinstance(update_id, int) or update_id < 0:
        return JsonResponse({"error": "Missing or invalid update_id"}, status=400)

    known_update_kinds = (
        "message", "edited_message", "channel_post", "edited_channel_post",
        "callback_query", "inline_query", "chosen_inline_result",
        "my_chat_member", "chat_member", "chat_join_request",
    )
    kind = next((key for key in known_update_kinds if key in data), "other")
    try:
        _, created = TelegramWebhookUpdate.objects.get_or_create(
            update_id=update_id,
            defaults={
                "payload": data,
                "status": TelegramWebhookUpdate.Status.PENDING,
                "available_at": timezone.now(),
            },
        )
    except IntegrityError:
        # Another Gunicorn worker may have inserted the same Telegram update.
        created = False
    except DatabaseError as exc:
        logger.error("Could not persist Telegram update id=%s (%s)", update_id, type(exc).__name__)
        return JsonResponse({"error": "Queue temporarily unavailable"}, status=503)

    logger.info(
        "Telegram update accepted: id=%s type=%s created=%s",
        update_id, kind, created,
    )
    # Free-tier friendly: drain the queue in a background thread of this process.
    try:
        from ..services.inline_worker import kick

        kick()
    except Exception as exc:  # noqa: BLE001 - never fail the webhook ack
        logger.warning("Could not start inline Telegram worker (%s)", type(exc).__name__)
    return JsonResponse({"status": "queued" if created else "duplicate"}, status=200)


@require_POST
def telegram_login(request):
    """Authenticate a browser session using a signed Telegram Login Widget payload.

    The widget proves Telegram identity; getChatMember checks that the user is
    currently in the configured channel before the website session is created.
    """
    from asgiref.sync import async_to_sync
    from django.contrib.auth import login
    from django.urls import reverse

    from ..services.telegram_accounts import (
        sync_channel_membership,
        validate_telegram_login_payload,
    )
    from ..telegram_utils import check_telegram_membership

    content_length = request.META.get("CONTENT_LENGTH", "")
    if content_length:
        try:
            declared_length = int(content_length)
            if declared_length < 0:
                return JsonResponse({"ok": False, "error": "Invalid request."}, status=400)
            if declared_length > 16 * 1024:
                return JsonResponse({"ok": False, "error": "Login data is too large."}, status=413)
        except (TypeError, ValueError):
            return JsonResponse({"ok": False, "error": "Invalid request."}, status=400)

    body = request.body
    if len(body) > 16 * 1024:
        return JsonResponse({"ok": False, "error": "Login data is too large."}, status=413)

    try:
        payload = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Invalid Telegram login data."}, status=400)

    if not validate_telegram_login_payload(payload):
        return JsonResponse(
            {"ok": False, "error": "Telegram could not verify this login. Please try again."},
            status=401,
        )

    telegram_id = str(payload.get("id", ""))
    channel_id = getattr(settings, "MAIN_CHANNEL_ID", None)
    if channel_id is None or not getattr(settings, "TELEGRAM_BOT_TOKEN", ""):
        return JsonResponse(
            {"ok": False, "error": "Telegram sign-in is not configured on this site."},
            status=503,
        )

    try:
        is_member = async_to_sync(check_telegram_membership)(int(telegram_id), channel_id)
    except Exception as exc:  # noqa: BLE001 - authentication fails closed
        logger.warning("Telegram login membership check failed (%s)", type(exc).__name__)
        is_member = False

    if not is_member:
        return JsonResponse(
            {"ok": False, "error": "Join the official MoviesHub Telegram channel before signing in."},
            status=403,
        )

    profile = {
        "id": telegram_id,
        "first_name": payload.get("first_name", ""),
        "last_name": payload.get("last_name", ""),
        "username": payload.get("username", ""),
        "language_code": payload.get("language_code", ""),
    }
    verification = sync_channel_membership(
        chat_id=channel_id,
        telegram_user=profile,
        status="member",
        record_join_event=False,
    )
    if not verification:
        return JsonResponse({"ok": False, "error": "Could not create your MoviesHub account."}, status=500)

    login(request, verification.user, backend="django.contrib.auth.backends.ModelBackend")
    logger.info("Telegram login completed for MoviesHub account_id=%s", verification.user_id)
    return JsonResponse({"ok": True, "redirect": reverse("video_list")})

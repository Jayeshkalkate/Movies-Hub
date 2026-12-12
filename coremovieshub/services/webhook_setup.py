"""Register the Telegram webhook automatically when the web service starts.

The Render service uses dashboard commands, so the ``render.yaml`` build step is
not guaranteed to run ``set_webhook``. Doing it here (idempotent, once per
worker start) means channel posts always reach ``/webhook/``.
"""

from __future__ import annotations

import logging
import time

import requests
from django.conf import settings
from .telegram_api import method_url

logger = logging.getLogger(__name__)

ALLOWED_UPDATES = [
    "message", "edited_message", "channel_post",
    "edited_channel_post", "callback_query", "my_chat_member", "chat_member",
]


def ensure_webhook() -> None:
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "") or ""
    secret = getattr(settings, "TELEGRAM_SECRET", "") or ""
    if not token or not secret:
        logger.warning("Telegram webhook not registered: TELEGRAM_BOT_TOKEN/TELEGRAM_SECRET missing.")
        return

    url = f"{settings.BASE_URL.rstrip('/')}/webhook/"

    for attempt in range(1, 4):
        try:
            result = requests.post(
                method_url("setWebhook", token=token),
                json={
                    "url": url,
                    "secret_token": secret,
                    "max_connections": 1,
                    "allowed_updates": ALLOWED_UPDATES,
                },
                timeout=(5, 15),
            ).json()
            info = requests.get(method_url("getWebhookInfo", token=token), timeout=(5, 15)).json().get("result", {})
            logger.info(
                "Telegram webhook ok=%s url=%s pending=%s last_error=%s allowed=%s",
                result.get("ok"), info.get("url"), info.get("pending_update_count"),
                info.get("last_error_message") or "none", info.get("allowed_updates"),
            )
            if not result.get("ok"):
                logger.error("Telegram rejected setWebhook: %s", result.get("description"))
            break
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Telegram webhook setup attempt %s failed (%s)", attempt, type(exc).__name__)
            time.sleep(3 * attempt)

    # Process anything that was queued while no consumer was running.
    try:
        from .inline_worker import kick

        kick()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not start inline Telegram worker (%s)", type(exc).__name__)

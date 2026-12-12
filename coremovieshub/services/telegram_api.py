"""Shared Telegram Bot API URL and client configuration.

All Bot API traffic must use the same endpoint. This is important when a bot
is migrated from Telegram's hosted API to the official Local Bot API server.
"""

from django.conf import settings


def api_root() -> str:
    return (getattr(settings, "TELEGRAM_API_BASE_URL", "https://api.telegram.org") or "https://api.telegram.org").rstrip("/")


def method_url(method: str, *, token: str | None = None) -> str:
    bot_token = token or getattr(settings, "TELEGRAM_BOT_TOKEN", "")
    if not bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured.")
    clean_method = str(method).strip().lstrip("/")
    if not clean_method or "/" in clean_method:
        raise ValueError("Invalid Telegram Bot API method.")
    return f"{api_root()}/bot{bot_token}/{clean_method}"


def bot_client_kwargs() -> dict:
    """Return python-telegram-bot constructor arguments for current mode."""
    root = api_root()
    local_mode = bool(getattr(settings, "TELEGRAM_LOCAL_API_ENABLED", False))
    return {
        "base_url": f"{root}/bot",
        "base_file_url": f"{root}/file/bot",
        "local_mode": local_mode,
    }

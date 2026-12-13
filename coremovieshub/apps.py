import logging

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class CoremovieshubConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "coremovieshub"

    def ready(self):
        # The Telegram bot is NOT started here. Webhook updates are queued by
        # the web process and consumed by `python manage.py process_telegram_updates`
        # (or polled locally with `python manage.py runbot`).
        # Register user activity audit signals without starting the Telegram bot.
        from . import signals  # noqa: F401
        from .services import featured  # noqa: F401 - registers automatic featured refresh signal
        logger.debug("coremovieshub ready; Telegram bot runs via management command.")

"""Send the weekly MoviesHub discovery digest to opted-in private chats.

Schedule this command once a week using Render Cron, GitHub Actions, or
another scheduler. Users control delivery with /digest_subscribe and
/digest_unsubscribe.
"""

import asyncio
import logging
from datetime import timedelta

from asgiref.sync import async_to_sync
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from telegram import Bot

from coremovieshub.models import TelegramDigestSubscription, TelegramMovie
from coremovieshub.services.telegram_digest import build_weekly_digest
from coremovieshub.utils.log_sanitizer import sanitize_external_error
from coremovieshub.services.telegram_api import bot_client_kwargs

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Send a weekly movie discovery digest to opted-in Telegram users."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Build the digest without sending it.")

    def handle(self, *args, **options):
        token = getattr(settings, "TELEGRAM_BOT_TOKEN", None)
        if not token and not options["dry_run"]:
            raise CommandError("TELEGRAM_BOT_TOKEN must be configured to send the digest.")

        week_ago = timezone.now() - timedelta(days=7)
        movies = list(
            TelegramMovie.objects.filter(created_at__gte=week_ago)
            .order_by("-views", "-rating", "-created_at")[:5]
        )
        if not movies:
            movies = list(
                TelegramMovie.objects.order_by("-views", "-rating", "-created_at")[:5]
            )

        message = build_weekly_digest(
            movies,
            settings.BASE_URL,
            region=getattr(settings, "WATCH_PROVIDER_REGION", "IN"),
        )
        subscriptions = list(
            TelegramDigestSubscription.objects.filter(is_active=True)
            .values_list("chat_id", flat=True)
        )

        if options["dry_run"]:
            self.stdout.write(message)
            self.stdout.write(self.style.SUCCESS(
                f"Dry run: {len(subscriptions)} active subscriber(s); no messages sent."
            ))
            return

        if not subscriptions:
            self.stdout.write("No active digest subscribers. Nothing sent.")
            return

        async def send_all():
            sent = 0
            failed = 0
            async with Bot(token=token, **bot_client_kwargs()) as bot:
                for chat_id in subscriptions:
                    try:
                        await bot.send_message(
                            chat_id=chat_id,
                            text=message,
                            disable_web_page_preview=True,
                        )
                        sent += 1
                    except Exception as exc:  # Telegram errors are per-recipient.
                        failed += 1
                        logger.warning("Weekly digest delivery failed for chat=%s (%s): %s", chat_id, type(exc).__name__, sanitize_external_error(exc, limit=500))
            return sent, failed

        sent, failed = async_to_sync(send_all)()
        self.stdout.write(self.style.SUCCESS(f"Weekly digest sent: {sent} succeeded, {failed} failed."))

"""Resolve public Telegram usernames and repair direct message links for existing titles.

Run after deploying the public_username schema migration:
    python manage.py sync_telegram_channel_links

The bot must be a member/admin of each configured channel so Telegram's getChat
method can resolve the channel username. Private channels keep their t.me/c links.
"""

import asyncio
import logging

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from telegram import Bot

from coremovieshub.models import TelegramChannel, TelegramMovie

logger = logging.getLogger(__name__)


async def fetch_channel_usernames(token, channels):
    """Fetch usernames via Telegram, without accessing any media file bytes."""
    results = {}
    async with Bot(token=token) as bot:
        for channel in channels:
            try:
                chat = await bot.get_chat(chat_id=channel.chat_id)
                results[channel.pk] = str(getattr(chat, "username", "") or "").strip().lstrip("@")
            except Exception as exc:  # noqa: BLE001 - report per channel and continue
                logger.warning(
                    "Could not resolve Telegram channel %s (%s): %s",
                    channel.pk, channel.chat_id, type(exc).__name__,
                )
                results[channel.pk] = None
    return results


class Command(BaseCommand):
    help = "Sync Telegram public usernames and repair existing movie post URLs."

    def handle(self, *args, **options):
        token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
        if not token:
            raise CommandError("TELEGRAM_BOT_TOKEN is not configured.")

        channels = list(TelegramChannel.objects.all().order_by("pk"))
        if not channels:
            self.stdout.write(self.style.WARNING("No Telegram channels are configured."))
            return

        usernames = asyncio.run(fetch_channel_usernames(token, channels))
        channels_synced = 0
        links_updated = 0
        private_channels = 0
        failed_channels = 0

        for channel in channels:
            username = usernames.get(channel.pk)
            if username is None:
                failed_channels += 1
                continue
            if username:
                if channel.public_username != username:
                    channel.public_username = username
                    channel.save(update_fields=["public_username"])
                channels_synced += 1
            else:
                # No public username means a private channel; retain its /c/ URLs.
                if channel.public_username:
                    channel.public_username = ""
                    channel.save(update_fields=["public_username"])
                private_channels += 1

            for movie in TelegramMovie.objects.filter(
                channel_id=channel.pk,
                telegram_message_id__isnull=False,
            ).only("pk", "telegram_message_id", "telegram_message_link"):
                target = channel.get_message_url(movie.telegram_message_id)
                if target and movie.telegram_message_link != target:
                    TelegramMovie.objects.filter(pk=movie.pk).update(
                        telegram_message_link=target
                    )
                    links_updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                "Telegram link sync finished: "
                f"{channels_synced} public channel(s), "
                f"{private_channels} private channel(s), "
                f"{links_updated} post link(s) updated, "
                f"{failed_channels} channel lookup(s) failed."
            )
        )

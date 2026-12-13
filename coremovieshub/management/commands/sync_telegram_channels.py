"""Sync public usernames for configured Telegram channels using the Bot API."""

import asyncio

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from telegram import Bot

from coremovieshub.models import TelegramChannel


class Command(BaseCommand):
    help = "Fetch public usernames/invite links for configured Telegram channels."

    def handle(self, *args, **options):
        token = (getattr(settings, "TELEGRAM_BOT_TOKEN", "") or "").strip()
        if not token:
            raise CommandError("TELEGRAM_BOT_TOKEN is not configured.")
        asyncio.run(self._sync(token))

    async def _sync(self, token):
        updated = 0
        failed = 0
        async with Bot(token=token) as bot:
            for channel in TelegramChannel.objects.all().iterator():
                try:
                    chat = await bot.get_chat(chat_id=channel.chat_id)
                    username = (getattr(chat, "username", "") or "").strip().lstrip("@")
                    invite_link = (getattr(chat, "invite_link", "") or "").strip()
                    changed = []
                    if username and channel.public_username != username:
                        channel.public_username = username
                        changed.append("public_username")
                    if invite_link and channel.invite_link != invite_link:
                        channel.invite_link = invite_link
                        changed.append("invite_link")
                    if changed:
                        channel.save(update_fields=changed)
                        updated += 1
                except Exception as exc:  # noqa: BLE001 - report per-channel failures and continue
                    failed += 1
                    self.stderr.write(f"Could not sync channel {channel.name} ({channel.chat_id}): {type(exc).__name__}")
        self.stdout.write(self.style.SUCCESS(f"Telegram channel sync complete: {updated} updated, {failed} failed."))

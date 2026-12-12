"""Register the Telegram webhook using Render's configured public URL."""

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from coremovieshub.services.telegram_api import method_url


class Command(BaseCommand):
    help = "Set Telegram bot webhook"

    def handle(self, *args, **options):
        if not settings.TELEGRAM_BOT_TOKEN:
            raise CommandError("TELEGRAM_BOT_TOKEN is not configured.")
        if not settings.TELEGRAM_SECRET:
            raise CommandError("TELEGRAM_SECRET is not configured.")

        webhook_url = f"{settings.BASE_URL.rstrip('/')}/webhook/"
        url = method_url("setWebhook")
        try:
            response = requests.post(
                url,
                json={
                    "url": webhook_url,
                    "secret_token": settings.TELEGRAM_SECRET,
                    "max_connections": 1,
                    # Telegram keeps the PREVIOUS list if this is omitted, which can
                    # silently exclude channel posts. Always send it explicitly.
                    "allowed_updates": [
                        "message", "edited_message", "channel_post",
                        "edited_channel_post", "callback_query", "my_chat_member",
                        "chat_member",
                    ],
                },
                timeout=(5, 15),
            )
            response.raise_for_status()
            result = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise CommandError(f"Could not set Telegram webhook: {type(exc).__name__}") from exc

        if not result.get("ok"):
            raise CommandError(f"Telegram rejected webhook setup: {result.get('description', 'unknown error')}")
        self.stdout.write(self.style.SUCCESS(f"Webhook registered: {webhook_url}"))

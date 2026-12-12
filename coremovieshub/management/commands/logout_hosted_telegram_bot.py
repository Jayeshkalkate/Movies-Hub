"""One-time, explicit migration step from Telegram's hosted Bot API to local mode."""

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Log the MoviesHub bot out of Telegram's hosted Bot API before moving it "
        "to the official Local Bot API server. This is a one-time migration step."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Confirm that the Local Bot API service is deployed and ready.",
        )

    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError(
                "Not run. Deploy the Local Bot API service first, then rerun with --confirm."
            )
        if getattr(settings, "TELEGRAM_LOCAL_API_ENABLED", False):
            raise CommandError(
                "Local Bot API mode is already enabled. This command only logs out the hosted Bot API."
            )

        token = getattr(settings, "TELEGRAM_BOT_TOKEN", "") or ""
        if not token:
            raise CommandError("TELEGRAM_BOT_TOKEN is not configured.")

        try:
            response = requests.post(
                f"https://api.telegram.org/bot{token}/logOut",
                timeout=(10, 30),
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise CommandError(
                f"Telegram hosted Bot API logout failed ({type(exc).__name__}). Check the service logs and retry only after reviewing the Telegram response."
            ) from exc

        if not payload.get("ok") or payload.get("result") is not True:
            description = payload.get("description", "Telegram did not confirm logout.")
            raise CommandError(description)

        self.stdout.write(self.style.SUCCESS(
            "Telegram confirmed hosted Bot API logout. Switch TELEGRAM_LOCAL_API_ENABLED=true "
            "and redeploy MoviesHub and its Telegram worker now. Telegram documents a 10-minute "
            "cooldown before this bot can return to the hosted Bot API."
        ))

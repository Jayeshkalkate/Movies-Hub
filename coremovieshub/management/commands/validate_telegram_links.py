from urllib.parse import urlsplit

from django.core.management.base import BaseCommand

from coremovieshub.models import TelegramMovie


class Command(BaseCommand):
    help = (
        "Audit every stored MoviesHub Telegram post reference. This validates local "
        "link structure only; it does not prove that Telegram still serves a post "
        "or that a user has access to a private channel."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--show-invalid",
            action="store_true",
            help="Print every title whose Telegram post reference is missing or malformed.",
        )

    def handle(self, *args, **options):
        queryset = TelegramMovie.objects.select_related("channel").order_by("pk")
        totals = {
            "total": 0,
            "valid": 0,
            "missing_channel": 0,
            "missing_message_id": 0,
            "missing_url": 0,
            "malformed_url": 0,
            "private_links": 0,
            "public_links": 0,
            "rights_approved": 0,
            "rights_blocked": 0,
        }
        invalid_rows = []

        for movie in queryset.iterator(chunk_size=500):
            totals["total"] += 1
            reasons = []

            if not movie.channel_id:
                totals["missing_channel"] += 1
                reasons.append("missing channel")

            if not movie.telegram_message_id:
                totals["missing_message_id"] += 1
                reasons.append("missing message ID")

            url = movie.get_telegram_message_url()
            if not url:
                totals["missing_url"] += 1
                reasons.append("no resolved Telegram URL")
            else:
                try:
                    parsed = urlsplit(url)
                    path_parts = [part for part in parsed.path.split("/") if part]
                    valid = (
                        parsed.scheme.lower() == "https"
                        and (parsed.hostname or "").lower() in {"t.me", "telegram.me"}
                        and len(path_parts) >= 2
                        and not parsed.username
                        and not parsed.password
                        and parsed.port in (None, 443)
                    )
                except ValueError:
                    valid = False
                    path_parts = []

                if not valid:
                    totals["malformed_url"] += 1
                    reasons.append("malformed or untrusted URL")
                elif path_parts and path_parts[0] == "c":
                    totals["private_links"] += 1
                else:
                    totals["public_links"] += 1

            if movie.can_open_on_telegram:
                totals["rights_approved"] += 1
            else:
                totals["rights_blocked"] += 1

            if reasons:
                invalid_rows.append((movie.pk, movie.title, ", ".join(reasons)))

        self.stdout.write(self.style.MIGRATE_HEADING("MoviesHub Telegram link audit"))
        for key in (
            "total",
            "valid",
            "missing_channel",
            "missing_message_id",
            "missing_url",
            "malformed_url",
            "private_links",
            "public_links",
            "rights_approved",
            "rights_blocked",
        ):
            value = totals[key]
            if key == "valid":
                value = totals["total"] - len(invalid_rows)
            self.stdout.write(f"{key.replace('_', ' ').title()}: {value}")

        self.stdout.write(
            self.style.WARNING(
                "Note: a structurally valid t.me link is not a live Telegram availability check. "
                "Private-channel links require the visitor to be a channel member."
            )
        )

        if options["show_invalid"] and invalid_rows:
            self.stdout.write(self.style.WARNING("Titles with invalid local references:"))
            for movie_id, title, reason in invalid_rows:
                self.stdout.write(f"  ID {movie_id} | {title} | {reason}")
        elif invalid_rows:
            self.stdout.write(
                f"Run `python manage.py validate_telegram_links --show-invalid` "
                f"to list the {len(invalid_rows)} affected titles."
            )

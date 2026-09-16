# coremovieshub/management/commands/backfill_trailers.py
"""
Find and cache YouTube trailers for movies that don't have one yet.

    python manage.py backfill_trailers              # all movies, no trailer
    python manage.py backfill_trailers --limit 50   # first 50
    python manage.py backfill_trailers --force      # re-check misses
"""

import time
from django.core.management.base import BaseCommand

from coremovieshub.models import TelegramMovie
from coremovieshub.services.trailer_finder import (
    find_and_cache_trailer,
    _miss_key,   # so --force can clear the negative cache
)
from django.core.cache import cache


class Command(BaseCommand):
    help = "Auto-fetch and cache YouTube trailers."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=0,
                            help="Max movies to process (0 = no limit).")
        parser.add_argument("--sleep", type=float, default=0.4,
                            help="Seconds between lookups (default 0.4).")
        parser.add_argument("--force", action="store_true",
                            help="Clear negative cache and retry misses.")

    def handle(self, *args, **opts):
        qs = TelegramMovie.objects.filter(trailer_url__isnull=True)
        qs = qs | TelegramMovie.objects.filter(trailer_url="")
        qs = qs.order_by("-created_at").distinct()

        if opts["limit"]:
            qs = qs[: opts["limit"]]

        total = qs.count()
        found = missed = 0
        self.stdout.write(f"Processing {total} movie(s)…")

        for i, movie in enumerate(qs, start=1):
            if opts["force"]:
                cache.delete(_miss_key(movie.pk))
            url = find_and_cache_trailer(movie)
            if url:
                found += 1
                self.stdout.write(self.style.SUCCESS(f"  ✓ {movie.title} → {url}"))
            else:
                missed += 1
                self.stdout.write(self.style.WARNING(f"  · {movie.title} — no trailer"))
            if opts["sleep"]:
                time.sleep(opts["sleep"])
            if i % 25 == 0:
                self.stdout.write(f"  … {i}/{total}  found={found} missed={missed}")

        self.stdout.write(self.style.SUCCESS(
            f"\nDone. {found} cached, {missed} not found."
        ))
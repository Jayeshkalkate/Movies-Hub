# coremovieshub/management/commands/fix_multiverse_links.py
"""
Fill orphaned UniverseMembership rows (movie=NULL) by fuzzy-matching
their canonical title/year against every TelegramMovie in the DB.

Usage:
    python manage.py fix_multiverse_links                    # dry-run
    python manage.py fix_multiverse_links --apply            # write changes
    python manage.py fix_multiverse_links --threshold 0.90   # stricter
    python manage.py fix_multiverse_links --universe kgf     # one universe only

Safety gates (both must pass):
    1.  title-similarity score  >= --threshold        (default 0.85)
    2.  token-overlap ratio     >= --token-overlap    (default 0.60)

The token gate stops cases like "Ip Man" → "Iron Man" or
"Race 2" → "Stree 2", where the char-level similarity is high but the
titles share almost no meaningful words.
"""
from __future__ import annotations

import logging
import re

from django.core.management.base import BaseCommand
from django.db import transaction

from coremovieshub.models import TelegramMovie, UniverseMembership
from coremovieshub.services.universe_linker import (
    YEAR_TOLERANCE,
    _normalize,
    _title_score,
)

logger = logging.getLogger(__name__)

# Words that don't carry identifying signal on their own.
_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "to", "in", "on",
    "for", "with", "part", "chapter", "vol", "volume",
    "movie", "film", "series",
}


def _meaningful_tokens(text: str) -> set[str]:
    """Tokens worth matching on — strips stopwords, single chars, digits."""
    tokens = set(_normalize(text).split())
    return {
        t for t in tokens
        if t not in _STOPWORDS and len(t) > 1 and not t.isdigit()
    }


def _token_overlap(a: str, b: str) -> float:
    """Fraction of the *smaller* token set that appears in the other."""
    ta, tb = _meaningful_tokens(a), _meaningful_tokens(b)
    if not ta or not tb:
        return 0.0
    smaller, larger = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return len(smaller & larger) / len(smaller)


class Command(BaseCommand):
    help = "Fill orphaned UniverseMembership rows via fuzzy title matching."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true",
                            help="Write the changes (default is dry-run).")
        parser.add_argument("--threshold", type=float, default=0.85,
                            help="Minimum fuzzy score (default 0.85).")
        parser.add_argument("--token-overlap", type=float, default=0.60,
                            help="Minimum meaningful-token overlap (default 0.60).")
        parser.add_argument("--universe", type=str, default="",
                            help="Only process a universe whose slug contains this.")

    def handle(self, *args, **opts):
        apply = opts["apply"]
        threshold = opts["threshold"]
        min_overlap = opts["token_overlap"]
        universe_filter = (opts["universe"] or "").lower().strip()

        qs = (
            UniverseMembership.objects
            .filter(movie__isnull=True)
            .select_related("universe")
            .order_by("universe__name", "watch_order")
        )
        if universe_filter:
            qs = qs.filter(universe__slug__icontains=universe_filter)

        orphans = list(qs)
        if not orphans:
            self.stdout.write(self.style.SUCCESS(
                "No orphaned memberships — nothing to do."
            ))
            return

        self.stdout.write(
            f"Found {len(orphans)} orphaned membership(s). "
            f"threshold={threshold}, token_overlap={min_overlap}\n"
        )

        all_movies = list(
            TelegramMovie.objects.only("id", "title", "year").order_by("id")
        )
        if not all_movies:
            self.stdout.write(self.style.WARNING("No movies in DB."))
            return

        filled = skipped = 0

        for orphan in orphans:
            best = None  # (year_ok, score, overlap, movie)

            for movie in all_movies:
                # --- year gate ---
                if orphan.year and movie.year:
                    if abs(orphan.year - movie.year) > YEAR_TOLERANCE:
                        continue
                    year_ok = True
                else:
                    year_ok = False

                score = _title_score(orphan.title, movie.title)
                if score < threshold:
                    continue

                overlap = _token_overlap(orphan.title, movie.title)
                if overlap < min_overlap:
                    continue

                candidate = (year_ok, score, overlap, movie)
                if best is None or candidate[:3] > best[:3]:
                    best = candidate

            if best is not None:
                year_ok, score, overlap, movie = best
                self.stdout.write(self.style.SUCCESS(
                    f"  ✓ [{orphan.universe.name}] "
                    f"{orphan.title!r} ({orphan.year}) "
                    f"→ id={movie.id} {movie.title!r} ({movie.year}) "
                    f"[score={score:.2f}, overlap={overlap:.2f}, year_ok={year_ok}]"
                ))
                if apply:
                    with transaction.atomic():
                        orphan.movie = movie
                        orphan.save(update_fields=["movie"])
                filled += 1
            else:
                self.stdout.write(self.style.WARNING(
                    f"  · [{orphan.universe.name}] "
                    f"{orphan.title!r} ({orphan.year}) → no match"
                ))
                skipped += 1

        self.stdout.write("")
        if apply:
            self.stdout.write(self.style.SUCCESS(
                f"Applied: {filled} linked · {skipped} still orphaned."
            ))
        else:
            self.stdout.write(self.style.NOTICE(
                f"DRY-RUN: would link {filled}, would leave {skipped} orphaned.\n"
                f"Re-run with --apply to write changes."
            ))
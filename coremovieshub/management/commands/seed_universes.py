# coremovieshub/management/commands/seed_universes.py
"""
One-time seed of the cinematic-universe registry + a first link pass
against whatever is already in the database.

The registry itself lives in `coremovieshub/universe_data.py` — that's
the single place to add a new universe. This command, and the real-time
auto-linker in `coremovieshub/services/universe_linker.py`, both read
from it, so nothing needs to be duplicated or kept in sync by hand.

PERFORMANCE NOTE
----------------
Older versions of this command ran up to 4 `title__icontains` queries per
title. `icontains` forces a full table scan in Postgres, so on any
reasonably-sized catalogue that meant hundreds of full scans and
multi-minute (sometimes multi-hour) runtimes.

This version loads every movie ONCE into memory (single indexed query),
then does all title matching in Python. It runs in a few seconds even
on 100k+ rows, and takes the same arguments as before.

Usage:
    python manage.py seed_universes
    python manage.py seed_universes --reset
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from coremovieshub.models import (
    CinematicUniverse,
    TelegramMovie,
    UniverseMembership,
)
from coremovieshub.universe_data import UNIVERSES
from coremovieshub.services.universe_linker import ensure_universe_backdrop

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Seed popular cinematic universes and auto-link existing movies."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing universes before re-seeding.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=2000,
            help="Rows to fetch per DB cursor iteration (default 2000).",
        )

    # ------------------------------------------------------------------
    # Fast in-memory index of every TelegramMovie
    # ------------------------------------------------------------------
    def _build_movie_index(self, batch_size: int):
        """
        Return (exact_index, title_index, all_titles).

        exact_index   : {(title_lower, year) -> movie}
        title_index   : {title_lower       -> [movie, ...]}
        all_titles    : [(title_lower, movie), ...]  # for substring fallback
        """
        exact_index = {}
        title_index = {}
        all_titles = []

        qs = (
            TelegramMovie.objects
            .only("id", "title", "year")
            .order_by("id")
        )

        count = 0
        for movie in qs.iterator(chunk_size=batch_size):
            title_raw = (movie.title or "").strip()
            if not title_raw:
                continue
            title_lower = title_raw.lower()

            exact_index[(title_lower, movie.year)] = movie
            title_index.setdefault(title_lower, []).append(movie)
            all_titles.append((title_lower, movie))

            count += 1

        return exact_index, title_index, all_titles, count

    @staticmethod
    def _find_movie(title: str, year, exact_index, title_index, all_titles):
        """
        Three-tier lookup, all in memory (no DB queries):

          1. Exact (title, year)
          2. Exact title, ignore year (any year)
          3. Substring match either way (registry title in DB title, or
             vice versa — catches "KGF: Chapter 1" vs "KGF Chapter 1")
        """
        if not title:
            return None

        t = title.strip().lower()

        # 1. exact title + exact year
        hit = exact_index.get((t, year))
        if hit is not None:
            return hit

        # 2. exact title, any year
        candidates = title_index.get(t)
        if candidates:
            return candidates[0]

        # 3. substring in either direction
        for db_title_lower, movie in all_titles:
            if t in db_title_lower or db_title_lower in t:
                return movie

        return None

    # ------------------------------------------------------------------
    # Main handler
    # ------------------------------------------------------------------
    @transaction.atomic
    def handle(self, *args, **opts):
        reset = opts.get("reset", False)
        batch_size = opts.get("batch_size", 2000)

        if reset:
            self.stdout.write(self.style.WARNING("Resetting existing universes…"))
            # Delete cascade removes UniverseMembership rows too.
            CinematicUniverse.objects.all().delete()

        # ---- 1. Load every movie into memory once -----------------
        self.stdout.write("Indexing existing movies…")
        exact_index, title_index, all_titles, total_movies = \
            self._build_movie_index(batch_size)

        self.stdout.write(self.style.SUCCESS(
            f"  Indexed {total_movies} movie(s)."
        ))

        total_universes = 0
        total_linked = 0
        total_missing = 0

        # ---- 2. Walk the registry and link ------------------------
        for spec in UNIVERSES:
            universe, u_created = CinematicUniverse.objects.update_or_create(
                slug=slugify(spec["name"]),
                defaults={
                    "name": spec["name"],
                    "studio": spec.get("studio", ""),
                    "accent_color": spec.get("accent_color", "#e50914"),
                    "is_featured": spec.get("is_featured", False),
                    "description": spec.get("description", ""),
                    "logo_url": spec.get("logo_url") or None,
                    "backdrop_url": spec.get("backdrop_url") or None,
                },
            )

            status = "created" if u_created else "updated"
            self.stdout.write(self.style.SUCCESS(
                f"  [{status}] {universe.name}"
            ))

            for order, (title, year, character, notes) in enumerate(
                spec["titles"], start=1
            ):
                movie = self._find_movie(
                    title, year,
                    exact_index, title_index, all_titles,
                )

                UniverseMembership.objects.update_or_create(
                    universe=universe,
                    title=title,
                    year=year,
                    defaults={
                        "watch_order": order,
                        "character_name": character,
                        "notes": notes,
                        "movie": movie,
                    },
                )

                if movie:
                    total_linked += 1
                    self.stdout.write(self.style.SUCCESS(
                        f"    ✓ #{order:>2}  {title} ({year})"
                        f" → linked to #{movie.id}"
                    ))
                else:
                    total_missing += 1
                    self.stdout.write(self.style.WARNING(
                        f"    · #{order:>2}  {title} ({year})"
                        f" → not in DB yet"
                    ))

            # Fill backdrop from the first linked movie in this universe
            # if none was set explicitly in the registry.
            ensure_universe_backdrop(universe)
            total_universes += 1

        # ---- 3. Summary -------------------------------------------
        self.stdout.write(self.style.SUCCESS(
            f"\nDone. "
            f"{total_universes} universes · "
            f"{total_linked} titles linked · "
            f"{total_missing} waiting for upload."
        ))
        self.stdout.write(
            "\nWhen a missing movie gets uploaded later, re-run:\n"
            "    python manage.py seed_universes\n"
            "…to auto-link it. Or link it manually in Django admin."
        )
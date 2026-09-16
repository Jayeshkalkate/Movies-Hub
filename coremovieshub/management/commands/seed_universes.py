# coremovieshub/management/commands/seed_universes.py
"""
One-time seed of the cinematic-universe registry + a first link pass
against whatever is already in the database.

The registry itself now lives in `coremovieshub/universe_data.py` — that's
the single place to add a new universe. This command, and the real-time
auto-linker in `coremovieshub/services/universe_linker.py`, both read from
it, so nothing needs to be duplicated or kept in sync by hand.

Usage:
    python manage.py seed_universes
    python manage.py seed_universes --reset
"""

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


class Command(BaseCommand):
    help = "Seed popular cinematic universes and auto-link existing movies."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing universes before re-seeding.",
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            self.stdout.write(self.style.WARNING("Resetting existing universes…"))
            CinematicUniverse.objects.all().delete()

        total_created = 0
        total_linked = 0
        total_missing = 0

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

            for order, (title, year, character, notes) in enumerate(spec["titles"], start=1):
                # Try to find a matching movie in the DB
                movie = (
                    TelegramMovie.objects.filter(title__iexact=title, year=year).first()
                    or TelegramMovie.objects.filter(title__icontains=title, year=year).first()
                    or TelegramMovie.objects.filter(title__iexact=title).first()
                    or TelegramMovie.objects.filter(title__icontains=title).first()
                )

                membership, created = UniverseMembership.objects.update_or_create(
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
                    mark = "✓"
                    colour = self.style.SUCCESS
                else:
                    total_missing += 1
                    mark = "·"
                    colour = self.style.WARNING

                self.stdout.write(colour(
                    f"    {mark} #{order:>2}  {title} ({year})"
                    + (f" → linked to #{movie.id}" if movie else " → not in DB yet")
                ))

            ensure_universe_backdrop(universe)
            total_created += 1

        self.stdout.write(self.style.SUCCESS(
            f"\nDone. "
            f"{total_created} universes · "
            f"{total_linked} titles linked · "
            f"{total_missing} waiting for upload."
        ))
        self.stdout.write(
            "\nWhen a missing movie gets uploaded later, re-run:\n"
            "    python manage.py seed_universes\n"
            "…to auto-link it. Or link it manually in Django admin."
        )
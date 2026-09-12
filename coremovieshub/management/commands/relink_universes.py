# coremovieshub/management/commands/relink_universes.py
"""
Re-scan every existing TelegramMovie against the universe registry.

Real-time auto-linking (see coremovieshub/services/universe_linker.py)
handles new uploads going forward automatically. Use this command for:

  - The first run after deploying this feature, to link titles that were
    already uploaded before auto-linking existed.
  - After adding a new universe (or new titles) to
    coremovieshub/universe_data.py, to pick up matches among movies that
    are already in the database.

Usage:
    python manage.py relink_universes
"""

from django.core.management.base import BaseCommand

from coremovieshub.services.universe_linker import relink_all


class Command(BaseCommand):
    help = "Re-scan all existing movies for cinematic-universe matches."

    def handle(self, *args, **opts):
        self.stdout.write("Scanning existing movies for universe matches…")
        stats = relink_all()
        self.stdout.write(self.style.SUCCESS(
            f"Done. Checked {stats['checked']} movies · "
            f"{stats['linked']} matched/linked to a universe."
        ))

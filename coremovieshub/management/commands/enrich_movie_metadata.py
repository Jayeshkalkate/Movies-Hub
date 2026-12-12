"""Backfill missing metadata for every existing MoviesHub title.

Usage:
    python manage.py enrich_movie_metadata --dry-run
    python manage.py enrich_movie_metadata
    python manage.py enrich_movie_metadata --limit 25
    python manage.py enrich_movie_metadata --all-records --skip-trailers

The command preserves every populated admin field. Data that cannot be
verified from the configured catalogues, Telegram caption, filename, or
stored Telegram file-size metadata remains empty.
"""
from __future__ import annotations

import time

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from coremovieshub.models import TelegramMovie
from coremovieshub.services.metadata_enrichment import enrich_movie_record


class Command(BaseCommand):
    help = "Fill missing metadata on all existing MoviesHub movies and series."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=0, help="Maximum records to process (0 = all).")
        parser.add_argument("--sleep", type=float, default=1.0, help="Pause between records to avoid API bursts (default: 1 second).")
        parser.add_argument("--dry-run", action="store_true", help="Look up metadata and report proposed changes without saving.")
        parser.add_argument("--all-records", action="store_true", help="Re-check every record, including records that appear complete.")
        parser.add_argument("--skip-trailers", action="store_true", help="Do not search for missing YouTube trailers.")

    def handle(self, *args, **options):
        try:
            from metadata.manager import Manager, get_manager
            if options["dry_run"]:
                # Disable the manager's TMDB cache write during previews.
                manager = Manager(save_metadata_fn=lambda data, **kwargs: data)
            else:
                manager = get_manager()
        except Exception as exc:
            raise CommandError(
                "Metadata providers could not be initialized. Check TMDB_API_KEY and provider configuration. "
                f"({type(exc).__name__})"
            ) from exc

        queryset = TelegramMovie.objects.select_related("channel__category", "category").order_by("pk")
        if not options["all_records"]:
            queryset = queryset.filter(
                Q(year__isnull=True)
                | Q(release_date__isnull=True)
                | Q(quality="")
                | Q(language="")
                | Q(duration__isnull=True)
                | Q(poster__isnull=True) | Q(poster="")
                | Q(banner__isnull=True) | Q(banner="")
                | Q(overview="")
                | Q(status="")
                | Q(description="")
                | Q(rating__isnull=True)
                | Q(genres="")
                | Q(tags="")
                | Q(tmdb_id__isnull=True)
                | Q(category__isnull=True)
                | Q(trailer_url__isnull=True) | Q(trailer_url="")
                | (Q(content_type__in=("series", "anime", "tvshow")) & (Q(season__isnull=True) | Q(episode__isnull=True)))
                | (Q(file_size="") & Q(file_size_bytes__isnull=False))
            )

        if options["limit"]:
            if options["limit"] < 0:
                raise CommandError("--limit must be zero or a positive integer.")
            queryset = queryset[: options["limit"]]

        total = queryset.count()
        if not total:
            self.stdout.write(self.style.SUCCESS("No incomplete content records found."))
            return

        self.stdout.write(
            f"Processing {total} record(s){' (dry run)' if options['dry_run'] else ''}. "
            "Existing populated fields will be preserved."
        )
        processed = changed_records = unchanged = failed = 0
        field_counts: dict[str, int] = {}

        # Materialize only primary keys before making provider/network calls.
        # Keeping QuerySet.iterator() open across HTTP requests can invalidate
        # PostgreSQL server-side cursors when the connection is reset or when
        # the database uses transaction pooling (e.g. hosted Postgres/PgBouncer).
        movie_ids = list(queryset.values_list("pk", flat=True))
        for movie_id in movie_ids:
            movie = TelegramMovie.objects.select_related("channel__category", "category").get(pk=movie_id)
            processed += 1
            try:
                changed = enrich_movie_record(
                    movie,
                    manager,
                    dry_run=options["dry_run"],
                    fetch_trailer=not options["skip_trailers"],
                )
                if changed:
                    changed_records += 1
                    for field in changed:
                        field_counts[field] = field_counts.get(field, 0) + 1
                    self.stdout.write(self.style.SUCCESS(
                        f"[{processed}/{total}] {movie.title}: {', '.join(changed)}"
                    ))
                else:
                    unchanged += 1
                    self.stdout.write(f"[{processed}/{total}] {movie.title}: no reliable missing values found")
            except Exception as exc:  # keep a single bad record from aborting the batch
                failed += 1
                self.stderr.write(self.style.ERROR(
                    f"[{processed}/{total}] {movie.title}: failed ({type(exc).__name__})"
                ))

            if options["sleep"] > 0 and processed < total:
                time.sleep(options["sleep"])

        self.stdout.write("\nMetadata enrichment summary")
        self.stdout.write(f"Processed: {processed}")
        self.stdout.write(f"Records with fields filled: {changed_records}")
        self.stdout.write(f"No reliable additions: {unchanged}")
        self.stdout.write(f"Failed lookups/records: {failed}")
        if field_counts:
            self.stdout.write("Fields filled:")
            for field, count in sorted(field_counts.items()):
                self.stdout.write(f"  {field}: {count}")
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("Dry run only: database records were not changed."))
        elif failed:
            self.stdout.write(self.style.WARNING("Batch finished with some failures. Re-run the command later to retry incomplete records."))
        else:
            self.stdout.write(self.style.SUCCESS("Batch finished."))

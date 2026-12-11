"""Copy existing Telegram-sourced media into MoviesHub's configured storage.

This is a one-time server-side migration for titles already indexed from a
Telegram channel. After a file is copied into ``content_file``, website users
can play and download it without opening Telegram. The command uses the same
Telethon user-session configuration as ``backfill_telegram``.

Examples:
    python manage.py import_telegram_media --dry-run
    python manage.py import_telegram_media --movie-id 123
    python manage.py import_telegram_media --limit 10

Required environment variables:
    TELEGRAM_API_ID
    TELEGRAM_API_HASH
    TELEGRAM_USER_SESSION (optional when interactive login is available)
"""

from __future__ import annotations

import asyncio
import inspect
import os
import tempfile
from pathlib import Path

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import PhoneNumberInvalidError

from coremovieshub.models import TelegramMovie


def _run_if_awaitable(loop, result):
    """Resolve Telethon calls in both async and telethon.sync modes.

    Telethon's sync compatibility layer may run a call immediately and return
    its result (sometimes None). Without that layer, async methods return an
    awaitable. Only pass actual awaitables to run_until_complete().
    """
    if inspect.isawaitable(result):
        return loop.run_until_complete(result)
    return result


def _format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    return f"{size / (1024 ** 2):.1f} MB"


@sync_to_async
def _pending_movies(movie_id=None, limit=None):
    queryset = (
        TelegramMovie.objects
        .filter(Q(content_file__isnull=True) | Q(content_file=""))
        .exclude(channel__isnull=True)
        .exclude(telegram_message_id__isnull=True)
        .select_related("channel")
        .order_by("pk")
    )
    if movie_id:
        queryset = queryset.filter(pk=movie_id)
    if limit:
        queryset = queryset[:limit]
    return [
        (movie.pk, str(movie.channel.chat_id), movie.telegram_message_id, movie.title)
        for movie in queryset
    ]


@sync_to_async
def _save_media(movie_id: int, downloaded_path: str):
    movie = TelegramMovie.objects.get(pk=movie_id)
    path = Path(downloaded_path)
    size = path.stat().st_size
    with path.open("rb") as source:
        movie.content_file.save(path.name, File(source), save=False)
    movie.file_size_bytes = size
    movie.file_size = _format_size(size)
    movie.save(update_fields=["content_file", "file_size_bytes", "file_size"])
    return movie.content_file.name, size


class Command(BaseCommand):
    help = "Copy existing Telegram channel media into MoviesHub media storage."

    def add_arguments(self, parser):
        parser.add_argument("--movie-id", type=int, help="Import one MoviesHub movie row.")
        parser.add_argument("--limit", type=int, help="Maximum number of files to import.")
        parser.add_argument("--dry-run", action="store_true", help="List eligible rows without downloading.")

    def handle(self, *args, **options):
        api_id = os.getenv("TELEGRAM_API_ID", "").strip()
        api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
        if not api_id or not api_hash:
            raise CommandError("Set TELEGRAM_API_ID and TELEGRAM_API_HASH before importing Telegram media.")

        session_string = os.getenv("TELEGRAM_USER_SESSION", "").strip()
        session = StringSession(session_string) if session_string else str(settings.BASE_DIR / "movieshub_backfill")

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        client = TelegramClient(session, int(api_id), api_hash)
        try:
            # Telethon prompts for a phone number when no saved session exists.
            # Enter it in international format, e.g. +91XXXXXXXXXX.
            # Some projects import telethon.sync elsewhere, which wraps these
            # methods and executes them automatically when the loop is stopped.
            _run_if_awaitable(loop, client.start())
            me = _run_if_awaitable(loop, client.get_me())
            if not me or getattr(me, "bot", False):
                raise CommandError("A Telegram user session is required; bot accounts cannot read channel history.")
            loop.run_until_complete(self._run(client, options))
        except PhoneNumberInvalidError as exc:
            raise CommandError(
                "Telegram rejected the phone number. Enter the full number in international format "
                "(for India: +91 followed by the 10-digit mobile number), with no spaces. "
                "Also confirm that this number has an active Telegram account."
            ) from exc
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("Import interrupted."))
        finally:
            try:
                # disconnect() may be synchronous (telethon.sync) or return an
                # awaitable (async Telethon). Resolve it safely in either mode.
                if client.is_connected():
                    _run_if_awaitable(loop, client.disconnect())
            except Exception as cleanup_error:  # noqa: BLE001
                self.stderr.write(self.style.WARNING(
                    f"Telegram disconnect cleanup warning: {type(cleanup_error).__name__}: {cleanup_error}"
                ))
            finally:
                if not loop.is_closed():
                    loop.close()
                asyncio.set_event_loop(None)

    async def _run(self, client, options):
        movies = await _pending_movies(options.get("movie_id"), options.get("limit"))
        if not movies:
            self.stdout.write(self.style.WARNING("No Telegram-sourced titles without a MoviesHub media file were found."))
            return

        if options.get("dry_run"):
            for movie_id, chat_id, message_id, title in movies:
                self.stdout.write(f"Would import #{movie_id}: {title} (channel {chat_id}, message {message_id})")
            self.stdout.write(self.style.SUCCESS(f"Dry run: {len(movies)} title(s) eligible."))
            return

        imported = 0
        failed = 0
        for movie_id, chat_id, message_id, title in movies:
            try:
                entity = await client.get_entity(int(chat_id))
                message = await client.get_messages(entity, ids=message_id)
                if not message or not getattr(message, "media", None):
                    failed += 1
                    self.stderr.write(self.style.WARNING(f"Skipped #{movie_id} {title}: source message has no downloadable media."))
                    continue

                with tempfile.TemporaryDirectory(prefix="movieshub-media-") as temp_dir:
                    downloaded_path = await client.download_media(message, file=temp_dir)
                    if not downloaded_path or not Path(downloaded_path).is_file():
                        failed += 1
                        self.stderr.write(self.style.WARNING(f"Skipped #{movie_id} {title}: Telegram did not return a media file."))
                        continue
                    storage_name, size = await _save_media(movie_id, str(downloaded_path))

                imported += 1
                self.stdout.write(self.style.SUCCESS(
                    f"Imported #{movie_id} {title}: {storage_name} ({_format_size(size)})"
                ))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                self.stderr.write(self.style.ERROR(
                    f"Failed #{movie_id} {title}: {type(exc).__name__}: {exc}"
                ))

        self.stdout.write(self.style.SUCCESS(f"Finished: {imported} imported, {failed} failed or skipped."))

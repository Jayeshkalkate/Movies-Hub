# coremovieshub/management/commands/backfill_telegram.py
"""
One-time backfill of existing Telegram channel content into MoviesHub.

Bots CANNOT read channel history. This command uses Telethon with a USER
session to page through the channel. Run it ONCE locally (interactive login),
then use the saved StringSession for headless servers.

    pip install telethon

Env vars (add to .env):
    TELEGRAM_API_ID         # https://my.telegram.org
    TELEGRAM_API_HASH       # https://my.telegram.org
    TELEGRAM_USER_SESSION   # StringSession (for headless servers)

Usage:
    # Interactive login (first time only – creates movieshub_backfill.session)
    python manage.py backfill_telegram --channel=-1001234567890 --limit=25

    # Preview without saving (dry run)
    python manage.py backfill_telegram --channel=-1001234567890 --limit=25 --dry-run

    # Full historical import
    python manage.py backfill_telegram --channel=-1001234567890 --all

    # Resume from where you left off
    python manage.py backfill_telegram --channel=-1001234567890 --all --min-id=12345

IMPORTANT
---------
Backfilled movies intentionally have NO telegram_file_id. Telethon returns
the internal document id (an int), which is NOT a Bot API file_id. Storing it
would not be a Bot API file_id and must not be stored as one.

Backfilled movies are accessed via their Telegram deep link. The end-user
Download on Telegram button uses that post URL; MoviesHub does not need the Bot
API file_id to proxy or download the media.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Optional

from asgiref.sync import sync_to_async
from django.core.management.base import BaseCommand, CommandError

from telethon import TelegramClient
from telethon.sessions import StringSession

from coremovieshub.models import TelegramChannel, TelegramMovie

# ---------------------------------------------------------------------------
# Optional dependencies – degrade gracefully
# ---------------------------------------------------------------------------

try:
    from metadata.manager import get_manager
    _HAS_METADATA_MANAGER = True
except Exception as _exc:   # noqa: BLE001
    _HAS_METADATA_MANAGER = False
    get_manager = None          # type: ignore
    logging.getLogger(__name__).warning(
        "metadata.manager unavailable (%s) – falling back to movie_parser only.",
        _exc,
    )

try:
    from coremovieshub.utils.movie_parser import parse_movie
except Exception:   # noqa: BLE001
    def parse_movie(text: str) -> dict:   # type: ignore
        return {"title": text[:120].strip() if text else ""}


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Sync DB helpers (called from async code via sync_to_async)
# ---------------------------------------------------------------------------

@sync_to_async
def _create_channel(chat_id: str) -> TelegramChannel:
    from coremovieshub.models import Category

    category = Category.objects.filter(telegram_channel__isnull=True).order_by("name").first()
    if category is None:
        category, _ = Category.objects.get_or_create(name="Telegram Uploads")
    channel, _ = TelegramChannel.objects.get_or_create(
        chat_id=str(chat_id),
        defaults={"name": f"Channel {chat_id}"[:100], "category": category},
    )
    return channel


@sync_to_async
def _get_channel(chat_id: str) -> Optional[TelegramChannel]:
    return (
        TelegramChannel.objects
        .select_related("category")
        .filter(chat_id=chat_id)
        .first()
    )


@sync_to_async
def _exists(chat_id: str, message_id: int) -> bool:
    return TelegramMovie.objects.filter(
        channel__chat_id=chat_id,
        telegram_message_id=message_id,
    ).exists()


@sync_to_async
def _save_movie(channel: TelegramChannel, message, metadata: dict):
    """
    Upsert a TelegramMovie from a Telethon message + metadata dict.

    NOTE: telegram_file_id is deliberately left empty – see module docstring.
    """
    chat_id = str(channel.chat_id).lstrip("-")
    if chat_id.startswith("100"):
        chat_id = chat_id[3:]
    link = f"https://t.me/c/{chat_id}/{message.id}"

    # ---- file size & duration via Telethon's convenience object ----
    size_bytes: Optional[int] = None
    duration_min: Optional[int] = None
    file_info = getattr(message, "file", None)
    if file_info is not None:
        size_bytes = getattr(file_info, "size", None)
        dur_secs = getattr(file_info, "duration", None)
        if dur_secs:
            duration_min = int(dur_secs // 60)

    if size_bytes:
        if size_bytes >= 1024 ** 3:
            size_str = f"{round(size_bytes / (1024 ** 3), 2)} GB"
        else:
            size_str = f"{round(size_bytes / (1024 ** 2), 2)} MB"
    else:
        size_str = ""

    # ---- languages ----
    languages = metadata.get("languages") or []
    if isinstance(languages, list):
        language = ", ".join(sorted({str(x).lower() for x in languages}))
    else:
        language = str(languages or "")

    # ---- tmdb_id (safe cast – string → int) ----
    tmdb_id: Optional[int] = None
    if str(metadata.get("source")) == "tmdb":
        try:
            tmdb_id = int(metadata.get("external_id"))
        except (TypeError, ValueError):
            tmdb_id = None

    # ---- rating (safe cast) ----
    rating: Optional[float] = None
    raw_rating = metadata.get("rating")
    if raw_rating is not None:
        try:
            rating = float(raw_rating)
        except (TypeError, ValueError):
            rating = None

    defaults = {
        "title": (metadata.get("title") or "Untitled")[:300],
        "content_type": (
            "series" if str(metadata.get("content_type") or "").lower() in {"tv", "tvshow", "series"}
            else str(metadata.get("content_type") or "movie").lower()
            if str(metadata.get("content_type") or "movie").lower() in {"movie", "anime", "documentary"}
            else "series" if metadata.get("season") is not None or metadata.get("episode") is not None
            else "movie"
        ),
        "category": channel.category,
        "year": metadata.get("year"),
        "season": metadata.get("season"),
        "episode": metadata.get("episode"),
        "quality": metadata.get("quality") or "",
        "description": (message.message or "")[:5000],
        "poster": metadata.get("poster") or "",
        "banner": metadata.get("backdrop") or metadata.get("poster") or "",
        "overview": metadata.get("overview") or "",
        "rating": rating,
        "tmdb_id": tmdb_id,
        "language": language,
        "file_size": size_str,
        "file_size_bytes": size_bytes,
        "duration": duration_min,
        "telegram_file_id": "",      # intentionally empty – see docstring
        "telegram_message_link": link,
    }

    movie, created = TelegramMovie.objects.get_or_create(
        channel=channel,
        telegram_message_id=message.id,
        defaults=defaults,
    )

    if not created:
        # Never overwrite an existing real file_id (from the live webhook).
        changed = False
        for k, v in defaults.items():
            if k == "telegram_file_id":
                continue
            if getattr(movie, k) != v:
                setattr(movie, k, v)
                changed = True
        if changed:
            movie.save()

    # Backfilled titles get the same automatic universe distribution as
    # live bot forwards and web uploads.
    from coremovieshub.services.universe_linker import auto_link_movie
    auto_link_movie(movie)

    return movie, created


# ---------------------------------------------------------------------------
# Management command
# ---------------------------------------------------------------------------

class Command(BaseCommand):
    help = "Backfill existing Telegram channel messages (uses a user session)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--channel", type=str, required=True,
            help="Channel chat_id, e.g. -1001234567890 (must already exist "
                 "as a TelegramChannel row).",
        )
        parser.add_argument(
            "--limit", type=int, default=1000,
            help="Max messages to scan (default 1000). Ignored with --all.",
        )
        parser.add_argument(
            "--all", action="store_true",
            help="Scan the entire channel history (ignores --limit).",
        )
        parser.add_argument(
            "--min-id", type=int, default=0,
            help="Only process messages with id > min-id (for resuming).",
        )
        parser.add_argument(
            "--sleep", type=float, default=0.2,
            help="Seconds between metadata lookups (default 0.2).",
        )
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Fetch and enrich but do not write to the database.",
        )

    # ------------------------------------------------------------------
    def handle(self, *args, **opts):
        api_id = os.getenv("TELEGRAM_API_ID")
        api_hash = os.getenv("TELEGRAM_API_HASH")
        if not api_id or not api_hash:
            raise CommandError(
                "TELEGRAM_API_ID and TELEGRAM_API_HASH must be set. "
                "Get them free at https://my.telegram.org"
            )

        session_str = os.getenv("TELEGRAM_USER_SESSION", "").strip()
        if session_str:
            session = StringSession(session_str)
            self.stdout.write(self.style.NOTICE(
                "Using StringSession (headless mode)."
            ))
        else:
            session = "movieshub_backfill"
            self.stdout.write(self.style.WARNING(
                "No TELEGRAM_USER_SESSION set – interactive login will start. "
                "A .session file will be created next to manage.py."
            ))

        # Python 3.12+ (and especially 3.14) no longer auto-creates an
        # event loop for the current thread. Telethon's TelegramClient
        # reads `self.loop` inside __init__ (before any coroutine is
        # running), so we must create and register a loop *first*, then
        # drive everything from that same loop with run_until_complete
        # instead of asyncio.run() (which would create a *second*,
        # unrelated loop and break the client).
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        client = TelegramClient(session, int(api_id), api_hash)
        
        try:
            loop.run_until_complete(self._run(client, opts["channel"], opts))
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING(
                "\nInterrupted by user – nothing else was saved."
            ))
        finally:
            loop.close()
            asyncio.set_event_loop(None)

    # ------------------------------------------------------------------
    async def _run(self, client: TelegramClient, chat_id: str, opts):
        await client.start()
        me = await client.get_me()
        self.stdout.write(self.style.SUCCESS(
            f"Logged in as {me.username or me.first_name} (id={me.id})."
        ))

        if getattr(me, "bot", False):
            await client.disconnect()
            raise CommandError(
                "You logged in with a BOT token. Bots cannot read channel history. "
                "Run again and enter YOUR OWN phone number with country code "
                "(example: +919876543210), not a bot token."
            )

        channel = await _get_channel(chat_id)
        if not channel and not opts["dry_run"]:
            channel = await _create_channel(chat_id)
            self.stdout.write(self.style.WARNING(
                f"Created TelegramChannel row for {chat_id} automatically."
            ))
        elif not channel:
            self.stdout.write(self.style.WARNING(
                f"(dry run) TelegramChannel {chat_id} does not exist yet; it will be created on a real run."
            ))
            await client.disconnect()
            return

        # Resolve and persist the public username when this is a public channel.
        # That lets MoviesHub generate a public post permalink rather than a
        # private-only t.me/c/... link for imported historical messages.
        try:
            entity = await client.get_entity(int(channel.chat_id))
            public_username = (getattr(entity, "username", "") or "").strip().lstrip("@")
            if public_username and channel.public_username != public_username and not opts["dry_run"]:
                channel.public_username = public_username
                await sync_to_async(channel.save)(update_fields=["public_username"])
        except Exception as exc:  # noqa: BLE001 - history import can continue without link metadata
            self.stderr.write(f"Could not resolve public channel username ({type(exc).__name__}).")

        self.stdout.write(self.style.SUCCESS(f"Backfilling: {channel.name}"))
        if opts["dry_run"]:
            self.stdout.write(self.style.WARNING("DRY RUN – no DB writes."))

        # ---- metadata manager ----
        manager = get_manager() if _HAS_METADATA_MANAGER else None
        if manager is None:
            self.stdout.write(self.style.WARNING(
                "Metadata manager unavailable – using movie_parser only."
            ))

        # ---- iteration options ----
        limit = None if opts["all"] else opts["limit"]
        min_id = opts["min_id"]
        sleep_s = opts["sleep"]
        dry_run = opts["dry_run"]

        scanned = imported = skipped = failed = 0
        target_id = int(channel.chat_id)
        started = time.monotonic()

        try:
            async for message in client.iter_messages(
                target_id,
                limit=limit,
                min_id=min_id,
                reverse=False,          # newest → oldest
            ):
                scanned += 1
                media = message.video or message.document
                if not media:
                    continue

                # Idempotent: skip if already imported
                if not dry_run and await _exists(str(channel.chat_id), message.id):
                    skipped += 1
                    continue

                caption = message.message or ""
                filename = ""
                file_info = getattr(message, "file", None)
                if file_info is not None:
                    filename = getattr(file_info, "name", "") or ""

                # ---- enrich ----
                metadata = None
                if manager is not None:
                    try:
                        metadata = await manager.process_caption(
                            caption=caption,
                            filename=filename,
                            telegram_file_id=None,  # never fake a Bot API id
                        )
                    except Exception as exc:   # noqa: BLE001
                        logger.exception(
                            "Metadata lookup failed for msg %s: %s",
                            message.id, exc,
                        )
                        metadata = None

                if not metadata:
                    parsed = parse_movie(caption) if caption else {}
                    content_type = "series" if parsed.get("season") is not None or parsed.get("episode") is not None else "movie"
                    # Reuse the same detector as the live webhook so an anime
                    # season still gets anime-first classification when the
                    # metadata providers have no match or are temporarily down.
                    if caption:
                        try:
                            from metadata.extractor import extract
                            from metadata.detector import ContentType, detect

                            detected = detect(extract(caption))
                            if detected == ContentType.ANIME:
                                content_type = "anime"
                            elif detected == ContentType.TV:
                                content_type = "series"
                        except Exception:  # noqa: BLE001
                            pass
                    metadata = {
                        "title": parsed.get("title") or "Untitled",
                        "year": parsed.get("year"),
                        "season": parsed.get("season"),
                        "episode": parsed.get("episode"),
                        "quality": parsed.get("quality"),
                        "languages": parsed.get("languages") or [],
                        "overview": caption[:400],
                        "content_type": content_type,
                        "source": "fallback",
                    }

                # ---- save ----
                if dry_run:
                    imported += 1
                    self.stdout.write(
                        f"  [dry] #{message.id}  {metadata.get('title')!r}"
                    )
                else:
                    try:
                        movie, created = await _save_movie(
                            channel, message, metadata
                        )
                        if created:
                            imported += 1
                            self.stdout.write(self.style.SUCCESS(
                                f"  [+] #{message.id}  {movie.title}"
                            ))
                        else:
                            skipped += 1
                    except Exception as exc:   # noqa: BLE001
                        failed += 1
                        logger.exception(
                            "Save failed for msg %s: %s", message.id, exc
                        )
                        self.stdout.write(self.style.ERROR(
                            f"  [!] #{message.id} FAILED: {exc}"
                        ))

                # ---- progress ----
                if scanned % 25 == 0:
                    elapsed = time.monotonic() - started
                    rate = scanned / elapsed if elapsed else 0
                    self.stdout.write(
                        f"  ...scanned={scanned} imported={imported} "
                        f"skipped={skipped} failed={failed} "
                        f"({rate:.1f} msg/s)"
                    )

                await asyncio.sleep(sleep_s)   # non-blocking

        finally:
            await client.disconnect()

        elapsed = time.monotonic() - started
        self.stdout.write(self.style.SUCCESS(
            f"\nDONE in {elapsed:.1f}s. "
            f"scanned={scanned} imported={imported} "
            f"skipped={skipped} failed={failed}"
        ))

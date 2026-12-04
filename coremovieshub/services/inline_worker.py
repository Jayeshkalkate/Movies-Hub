"""Process the Telegram webhook queue inside the web process.

Render's free plan has no background workers. Without a consumer, updates
accepted by ``/webhook/`` (e.g. channel posts) pile up in the database and
never reach the website. This module starts ONE short-lived daemon thread per
web process that drains the queue and exits when it is empty.

Disable with ``TELEGRAM_INLINE_WORKER=false`` if you run the dedicated
``python manage.py process_telegram_updates`` worker instead. Do not run both
consumers together: row claims prevent duplicate processing, but two consumers
can process successive updates concurrently and therefore out of Telegram order.
"""

from __future__ import annotations

import asyncio
import logging
import threading

from django.conf import settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_thread: threading.Thread | None = None


def kick() -> None:
    """Make sure a drain thread is running (no-op if one already is)."""
    global _thread
    if not getattr(settings, "TELEGRAM_INLINE_WORKER", False):
        return
    with _lock:
        if _thread is not None and _thread.is_alive():
            return
        _thread = threading.Thread(
            target=_drain, name="telegram-inline-worker", daemon=True
        )
        _thread.start()


def _drain() -> None:
    try:
        from coremovieshub.bot import setup_bot
        from coremovieshub.management.commands.process_telegram_updates import Command

        asyncio.run(Command()._run(setup_bot(), 1.0, False, drain=True))
    except Exception as exc:  # noqa: BLE001
        logger.error("Inline Telegram worker stopped (%s)", type(exc).__name__)
    finally:
        try:
            from django.db import connections

            connections.close_all()
        except Exception:  # noqa: BLE001
            pass

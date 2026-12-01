"""Run the durable Telegram webhook queue.

Start exactly one Render Background Worker with:
    python manage.py process_telegram_updates --poll-interval 2

A single worker preserves Telegram ConversationHandler state/order. Failed
updates retry with bounded exponential backoff; stale locks are recovered.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

from asgiref.sync import sync_to_async
from django.core.management.base import BaseCommand
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.utils import timezone
from telegram import Update

from coremovieshub.utils.log_sanitizer import sanitize_external_error

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
LOCK_TIMEOUT = timedelta(minutes=15)


def _claim_next_update():
    """Claim the oldest due update atomically; return a detached payload."""
    from coremovieshub.models import TelegramWebhookUpdate

    now = timezone.now()
    with transaction.atomic():
        # Recover jobs left processing by a worker that crashed or was redeployed.
        TelegramWebhookUpdate.objects.filter(
            status=TelegramWebhookUpdate.Status.PROCESSING,
        ).filter(
            Q(locked_at__isnull=True) | Q(locked_at__lt=now - LOCK_TIMEOUT)
        ).update(
            status=TelegramWebhookUpdate.Status.PENDING,
            locked_at=None,
            available_at=now,
            last_error="Recovered after worker interruption.",
        )

        # Preserve Telegram update order. A delayed retry or an update already
        # being processed must block later ConversationHandler messages; otherwise
        # a user's next message could arrive before the bot has restored its state.
        job = (
            TelegramWebhookUpdate.objects.select_for_update()
            .filter(
                status__in=[
                    TelegramWebhookUpdate.Status.PENDING,
                    TelegramWebhookUpdate.Status.PROCESSING,
                ]
            )
            .order_by("update_id", "id")
            .first()
        )
        if not job:
            return None
        if job.status == TelegramWebhookUpdate.Status.PROCESSING:
            return None
        if job.available_at > now:
            return None

        job.status = TelegramWebhookUpdate.Status.PROCESSING
        job.locked_at = now
        job.attempts += 1
        job.last_error = ""
        job.save(update_fields=["status", "locked_at", "attempts", "last_error", "updated_at"])
        return {"id": job.pk, "payload": job.payload, "attempts": job.attempts}


def _has_pending() -> bool:
    from coremovieshub.models import TelegramWebhookUpdate

    return TelegramWebhookUpdate.objects.filter(
        status__in=[
            TelegramWebhookUpdate.Status.PENDING,
            TelegramWebhookUpdate.Status.PROCESSING,
        ]
    ).exists()


def _get_job_error(job_id: int) -> str:
    from coremovieshub.models import TelegramWebhookUpdate

    return (
        TelegramWebhookUpdate.objects.filter(pk=job_id)
        .values_list("last_error", flat=True)
        .first()
        or ""
    )


def _mark_success(job_id: int) -> None:
    from coremovieshub.models import TelegramWebhookUpdate

    TelegramWebhookUpdate.objects.filter(pk=job_id).update(
        status=TelegramWebhookUpdate.Status.PROCESSED,
        locked_at=None,
        processed_at=timezone.now(),
        last_error="",
    )


def _mark_failure(job_id: int, attempts: int, error: str) -> None:
    from coremovieshub.models import TelegramWebhookUpdate

    permanent = attempts >= MAX_ATTEMPTS
    delay_seconds = min(900, 15 * (2 ** max(0, attempts - 1)))
    TelegramWebhookUpdate.objects.filter(pk=job_id).update(
        status=(
            TelegramWebhookUpdate.Status.FAILED
            if permanent
            else TelegramWebhookUpdate.Status.PENDING
        ),
        locked_at=None,
        available_at=timezone.now() + timedelta(seconds=delay_seconds),
        last_error=(error or "Processing failed")[:2000],
    )


class Command(BaseCommand):
    help = "Process queued Telegram webhook updates outside Gunicorn."

    def add_arguments(self, parser):
        parser.add_argument("--poll-interval", type=float, default=2.0)
        parser.add_argument("--once", action="store_true", help="Process at most one available update and exit.")

    def handle(self, *args, **options):
        from coremovieshub.bot import setup_bot

        poll_interval = max(0.5, min(float(options["poll_interval"]), 30.0))
        asyncio.run(self._run(setup_bot(), poll_interval, options["once"]))

    async def _run(self, application, poll_interval: float, once: bool, drain: bool = False):
        await application.initialize()
        self.stdout.write(self.style.SUCCESS("Telegram queue worker started."))
        # drain mode (used by the in-process worker): stop once the queue is
        # empty, but wait up to 2 minutes for jobs that are scheduled to retry.
        wait_deadline = time.monotonic() + 120
        try:
            while True:
                try:
                    job = await sync_to_async(_claim_next_update, thread_sensitive=True)()
                except DatabaseError as exc:
                    logger.error("Telegram queue database unavailable (%s); retrying shortly", type(exc).__name__)
                    if once:
                        raise
                    await asyncio.sleep(max(poll_interval, 5.0))
                    continue

                if job is None:
                    if once:
                        return
                    if drain:
                        has_waiting = await sync_to_async(_has_pending, thread_sensitive=True)()
                        if not has_waiting or time.monotonic() > wait_deadline:
                            return
                    await asyncio.sleep(poll_interval)
                    continue
                wait_deadline = time.monotonic() + 120

                job_id = job["id"]
                application.bot_data["_movieshub_queue_id"] = job_id
                application.bot_data.pop("_movieshub_queue_error", None)

                try:
                    update = Update.de_json(job["payload"], application.bot)
                    if update is None:
                        raise ValueError("Telegram returned an invalid update payload")
                    await application.process_update(update)
                    handler_error = application.bot_data.get("_movieshub_queue_error")
                    if not handler_error:
                        handler_error = await sync_to_async(
                            _get_job_error, thread_sensitive=True
                        )(job_id)
                    if handler_error:
                        raise RuntimeError(handler_error)
                    await sync_to_async(_mark_success, thread_sensitive=True)(job_id)
                    logger.info("Telegram update processed: queue_id=%s update_id=%s", job_id, job["payload"].get("update_id"))
                except Exception as exc:  # noqa: BLE001
                    error = sanitize_external_error(f"{type(exc).__name__}: {exc}")
                    # Do not log provider exception text or tracebacks: clients may
                    # include full request URLs containing credentials.
                    logger.error(
                        "Telegram update failed: queue_id=%s exception=%s",
                        job_id,
                        type(exc).__name__,
                    )
                    await sync_to_async(_mark_failure, thread_sensitive=True)(
                        job_id, job["attempts"], error
                    )
                finally:
                    application.bot_data.pop("_movieshub_queue_id", None)
                    application.bot_data.pop("_movieshub_queue_error", None)

                if once:
                    return
        finally:
            await application.shutdown()

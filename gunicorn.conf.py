"""Gunicorn settings (auto-loaded from the working directory).

Works with a plain `gunicorn movieshub.wsgi` start command on Render.
Threads let one worker serve many requests, including long file downloads,
without blocking the whole site and without the memory cost of many workers.
"""
import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
workers = int(os.getenv("WEB_CONCURRENCY", "1"))
threads = int(os.getenv("GUNICORN_THREADS", "8"))
worker_class = "gthread"
timeout = int(os.getenv("GUNICORN_TIMEOUT", "5700"))
graceful_timeout = 30
keepalive = 5
max_requests = 1000
max_requests_jitter = 100
accesslog = "-"
errorlog = "-"


def post_worker_init(worker):
    """After the Django app is loaded in the worker: register the Telegram webhook."""
    import threading

    def _run():
        try:
            from django.conf import settings

            if settings.DEBUG:
                return
            from coremovieshub.services.webhook_setup import ensure_webhook

            ensure_webhook()
        except Exception as exc:  # noqa: BLE001 - never block the web worker
            worker.log.warning("Telegram webhook auto-setup failed: %s", type(exc).__name__)

    threading.Thread(target=_run, name="telegram-webhook-setup", daemon=True).start()

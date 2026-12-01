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
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
graceful_timeout = 30
keepalive = 5
max_requests = 1000
max_requests_jitter = 100
accesslog = "-"
errorlog = "-"

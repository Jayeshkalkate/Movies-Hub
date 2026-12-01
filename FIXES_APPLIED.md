# Fixes applied (Dec 2026)

Based on the Render logs and a full code review:

1. `/favicon.ico` returned 404 (logged as a WARNING on every visit) -> new `favicon` view redirects to the logo.
2. Bootstrap JS bundle, Bootstrap CSS and Bootstrap Icons were each loaded TWICE in `base.html`
   (double event handlers can break dropdowns/collapse) -> now loaded once; the blocking head script is gone.
3. Pages are 130-150 KB of HTML -> added `GZipMiddleware`.
4. Gunicorn ran a single sync worker (`gunicorn movieshub.wsgi`), so one file download blocked the whole site
   -> new `gunicorn.conf.py` (gthread, 1 worker x 8 threads, 120s timeout) is auto-loaded by any start command.
5. Website download used `async_to_sync(Bot.get_file)` (can raise "Event loop is closed") and assumed a 2 GB limit.
   Telegram's Bot API only serves files up to 20 MB -> plain HTTPS `getFile`, 20 MB limit, automatic fallback to the
   Telegram post link, stream is closed properly, download counter can no longer break the response.
6. Home page only handled `OperationalError`; now any `DatabaseError` (e.g. missing table) shows the page with empty data.
7. Contact form used `EMAIL_HOST_USER` (can be None) as sender -> uses `DEFAULT_FROM_EMAIL`; SMTP timeout 30s -> 10s.
8. `SESSION_SAVE_EVERY_REQUEST` removed (was a DB write on every request); `CSRF_TRUSTED_ORIGINS` now includes `BASE_URL`.
9. Noisy `print()` in `AppConfig.ready()` replaced with a debug log.
10. `render.yaml` / `Dockerfile` start commands simplified to use `gunicorn.conf.py`.
11. Added `tests/test_site_reliability.py`.

Not changed: the Render dashboard start command `gunicorn movieshub.wsgi` still works as-is.
Note: I could not run the Django test-suite in my sandbox (no network to install Django); all files compile and
template/URL-name cross-checks pass. Run `python manage.py check && python manage.py test` once after deploying.

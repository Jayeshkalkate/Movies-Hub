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


## Round 2 (new logs + "forwarded channel posts don't show on the site")

12. **Posts never reached the site.** Your logs contain no `POST /webhook/` at all and the queue consumer was a
    separate *paid* Render worker. Now: `set_webhook` runs on every deploy (and always sends `allowed_updates`
    incl. `channel_post`, which Telegram otherwise keeps from an older setting) and a built-in thread
    (`services/inline_worker.py`, `TELEGRAM_INLINE_WORKER=true`) drains the queue inside the web service.
13. **Posts without a TMDB match were silently dropped** (new 2026 releases, CAM/HDTC rips, Marathi films).
    They are now saved from the caption (title/year/quality/language) and enriched later if matched.
14. **Release names produced junk titles** ("Tom Dick and Harry 5 1 Lkf", "Blind Game ... season 4 episode 10"). The
    title is now the text before the year; false season/episode values (from "5 1", "10bit", "DS4K") are dropped.
15. **Promo lines** ("Files By @bot", "JOIN @x", "POWERED BY @y", `**bold**`) are stripped before parsing/storing.
16. **Main channel not registered?** If `MAIN_CHANNEL_ID` has no Telegram Channel row it is created automatically.
17. **Gemini 404** (`gemini-2.0-flash` retired): default is `gemini-flash-latest`, with automatic fallback to other
    models and a 30-minute pause after a hard failure, so pages no longer make a failing API call on every view.
    If you set `GEMINI_MODEL` in the Render dashboard, change it (or delete it).
18. Tests: `tests/test_channel_post_parsing.py`.

Posts forwarded BEFORE the webhook worked are not replayed by Telegram. Re-forward them, or run
`python manage.py backfill_telegram` (needs TELEGRAM_API_ID / TELEGRAM_API_HASH / TELEGRAM_USER_SESSION).
Make sure the bot is an **admin of the channel**, otherwise Telegram sends it no channel posts.


## Round 3
19. Your Render service uses *dashboard* build/start commands, so the `render.yaml` `set_webhook` step never ran
    (logs show no `POST /webhook/` at all). The web service now registers the webhook itself on every start
    (`services/webhook_setup.py`, called from `gunicorn.conf.py`) and logs `Telegram webhook ok=... pending=... last_error=...`.
20. `backfill_telegram` auto-creates the channel row and refuses bot-token logins (bots cannot read history).
21. Unregistered channel posts now log exactly which `MAIN_CHANNEL_ID` to set.

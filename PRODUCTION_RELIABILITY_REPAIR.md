# MoviesHub production reliability repair

## What changed

- Telegram webhook requests now validate and persist updates, then return quickly. They do not call TMDb, TVMaze, AniList, or Jikan in a Gunicorn request.
- `TelegramWebhookUpdate` is a durable, idempotent database inbox. Duplicate Telegram `update_id` values are acknowledged without duplicating work.
- The `movieshub-telegram-worker` Render Background Worker processes updates sequentially, preserves Telegram update order across retries (important for `ConversationHandler` state), retries transient failures with bounded backoff, recovers stale/null locks, and exposes failed jobs in Django admin for retry.
- Metadata providers use bounded 8-second request timeouts and at most one client retry. AniList and TVMaze handle rate limits without stacking duplicate HTTP-adapter retries; Retry-After waits are capped. Anime titles prefer AniList/Jikan before general TV providers; TV titles prefer TV providers. Provider HTTP sessions are reused per worker process.
- Caption parsing removes the duplicated/promo title from the reported `Mushoku Tensei` example, preserves bracketed quality/language abbreviations such as `[1080p] [ENG,FRE]`, and uses a bounded duplicate-block scan to avoid pathological CPU use on long captions.
- TMDb API keys and Telegram bot tokens are redacted from logs and stored queue errors. Provider errors are logged by exception class in the webhook worker rather than printing raw request URLs. Admin upload errors also return generic customer-safe messages.
- The shared template context exposes `search_query`, `selected_category`, and `sceneseek_url`; the request context processor is registered exactly once.
- Render production mode forces `DEBUG=False` even if an old `DEBUG=True` variable remains set.
- Render worker and digest services reference the web service's `SECRET_KEY`, Telegram credentials and TMDb key through `fromService`, so the same secrets are used consistently.

## Render deployment

1. Push this source tree to the Git repository connected to the Render Blueprint.
2. Sync the Blueprint. It creates/updates the web app, one Telegram worker, the weekly digest Cron, static loader, and PostgreSQL database.
3. Confirm the web service has the required variables: `SECRET_KEY` (generated), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_SECRET`, `TMDB_API_KEY`, and `MAIN_CHANNEL_ID`. The Blueprint references these same values from the worker and Cron services.
4. Keep exactly **one** `movieshub-telegram-worker` instance. The bot uses a sequential `ConversationHandler`; do not horizontally scale this worker unless persistent conversation state and ordering are redesigned.
5. After the web service is live, register the webhook once:

   ```bash
   python manage.py set_webhook
   ```

   The webhook URL is `${BASE_URL}/webhook/` and uses the configured `TELEGRAM_SECRET` header.
6. Watch Render logs. The worker should log `Telegram queue worker started.` and then `Telegram update processed` messages. The web `/webhook/` handler should return quickly with `queued` or `duplicate`.
7. Inspect **Django admin → Telegram webhook updates** for `pending`, `processing`, `processed`, or `failed` records. Select failed records and use **Retry selected failed Telegram webhook updates** after resolving the cause.

The background worker is a separate Render service and may incur additional Render charges. Do not remove it while the webhook is enabled; otherwise updates will accumulate in the database queue.

## Security action required

The Render log supplied for this repair included a TMDb request URL with the API key exposed in its query string. **Rotate/revoke that TMDb API key in your TMDb account now**, then set the replacement as `TMDB_API_KEY` in the MoviesHub web service. Because the worker and weekly digest reference the web service value, sync the Render Blueprint after changing it. Do not paste the new key into source control or chat.

Set `DEBUG=False` in Render as defense in depth. The application also clamps it off automatically when it detects Render.

## Local checks

```bash
python -m pip install -r requirements.txt
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test coremovieshub.tests
python manage.py set_webhook
python manage.py process_telegram_updates --once
```

The worker command above should only be run locally when the Telegram bot token, webhook secret, database and external provider keys are configured. For a persistent worker, run without `--once`.

## Notes and limitations

- A provider may still return no match for an obscure or misspelled title. A clean no-result is marked processed rather than retried forever.
- If every provider is unavailable, the queue item is retried with backoff. This protects the web request but does not guarantee metadata can be found while third-party APIs or the network are down.
- The full Django test suite and live Render/PostgreSQL/Télégram integration tests must run in CI or the deployment environment; the build container used to prepare this ZIP does not have Django or python-telegram-bot installed and had no package network access.

## Local Docker development

Copy `.env.example` to `.env` and configure real local values only on your machine:

```bash
cp .env.example .env
docker compose up --build
```

To run the Telegram queue worker locally as well, fill `TELEGRAM_BOT_TOKEN`, `TELEGRAM_SECRET`, and `TMDB_API_KEY` in `.env`, then start the optional profile:

```bash
docker compose --profile telegram up --build
```

The web container runs migrations before starting. The optional Telegram worker waits for the web health check so migrations finish before it connects to the queue.


## Additional regression coverage

The current regression suite includes checks for oversized webhook requests, duplicate update idempotency, strict queue ordering, the exact malformed anime caption from the Render log, bracketed quality/language tags, long-caption parsing, context defaults, and credential redaction. The local build environment used to prepare this package does not have Django, python-telegram-bot, or Docker installed, so run the included GitHub Actions workflow (or the local commands above) after deploying dependencies.

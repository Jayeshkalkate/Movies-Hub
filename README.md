# MoviesHub — Movie Discovery Platform

**Live platform:** https://movies-hub-6dhp.onrender.com/

MoviesHub is a Django-based movie discovery platform with searchable titles,
cinematic-universe collections, user watchlists, community ratings,
personalised recommendations, Telegram notifications and legal streaming
availability lookups.

## Connected discovery ecosystem

MoviesHub and SceneSeek are separate applications connected through lightweight
title-search links:

- **SceneSeek → MoviesHub:** after a successful scene identification, SceneSeek
  offers MoviesHub search links for the top three candidate titles.
- **MoviesHub → SceneSeek:** movie detail pages offer **Identify This Movie
  Scene**, taking users to SceneSeek to upload a screenshot or short clip.
- The links pass movie title text only. They do not share login credentials,
  upload data, or SceneSeek's private job access tokens.

SceneSeek: https://sceneseek-web.onrender.com/

## Main features

- User registration, login, profile management and Telegram verification.
- Automatic MoviesHub account creation for new members of the main Telegram
  channel, plus a signed **Continue with Telegram** website login flow.
- Existing movie watchlists, plus new 1–10 community ratings.
- User-specific recommendations based on genres, categories, content types,
  language preferences, watchlists and highly rated titles.
- Existing cinematic-universe linker and multiverse collection pages.
- Movie search and detail pages, including per-title SEO metadata.
- **Where to Watch:** regional provider availability via TMDB's watch-provider
  endpoint when data is available, with a JustWatch title-search fallback.
- Opt-in weekly Telegram discovery digest. Users subscribe with
  `/digest_subscribe` in a private chat and unsubscribe with
  `/digest_unsubscribe`.
- Dynamic `/sitemap.xml` and `/robots.txt`.
- Optional Sentry error monitoring.
- GitHub Actions CI and Docker / Docker Compose support.

## Local development

Requirements: Python 3.13+ and Docker with the Compose plugin (or a local
Python environment).

```bash
cp .env.example .env
docker compose up --build
```

Open http://localhost:8000. Docker Compose starts a local PostgreSQL database
so the database-backed Telegram queue behaves like production. To run the
optional Telegram worker locally, configure Telegram/TMDb keys in `.env` and
start the `telegram` Compose profile:

```bash
docker compose --profile telegram up --build
```

When running without Docker:

```bash
python -m venv .venv
# Activate the virtual environment, then:
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

## Automatic Telegram account creation

New members who join the configured `MAIN_CHANNEL_ID` channel are automatically
created as MoviesHub users when Telegram delivers the `chat_member` event. They
can then open the website and use **Continue with Telegram** to create a browser
session. Members who leave lose access to the library and downloads until they
rejoin. Existing subscribers can send `/start` to the bot once to sync their
account. The bot must be an administrator in the channel, and the Telegram
Login Widget domain must be registered with `@BotFather` using `/setdomain`.

See [TELEGRAM_AUTO_ACCOUNT_SETUP.md](TELEGRAM_AUTO_ACCOUNT_SETUP.md) for the
one-time Telegram setup, deployment steps, data fields and existing-member
limitations. Telegram does not disclose members' phone numbers or email
addresses through these flows.

## Telegram weekly digest

The bot needs `TELEGRAM_BOT_TOKEN`. Users opt in from a private chat:

```text
/digest_subscribe
/digest_unsubscribe
```

The scheduled command sends a metadata-only digest with MoviesHub detail links
and JustWatch searches. It does not attach, stream or distribute movie files.

```bash
python manage.py send_weekly_digest --dry-run
python manage.py send_weekly_digest
```

The Render blueprint includes a weekly Cron service (Monday at 09:00 UTC).
Configure the following values in Render before enabling the job:

- `DATABASE_URL`
- `SECRET_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_SECRET`
- `TMDB_API_KEY`

The web service also needs `TELEGRAM_BOT_TOKEN`, `TELEGRAM_SECRET`, and
`TMDB_API_KEY` because those are required by the existing production settings.

## Configuration

See `.env.example` for the complete list. Important optional settings:

| Variable | Purpose |
|---|---|
| `SCENESEEK_BASE_URL` | SceneSeek destination from MoviesHub (default: deployed SceneSeek URL) |
| `WATCH_PROVIDER_REGION` | TMDB / JustWatch country code (default: `IN`) |
| `TMDB_API_KEY` | Enables metadata and where-to-watch provider data |
| `SENTRY_DSN` | Enables Sentry only when configured |
| `SENTRY_TRACES_SAMPLE_RATE` | Sentry transaction sampling (default: `0.05`) |
| `REDIS_URL` | Optional shared cache backend for production |

## Project structure

- `coremovieshub/views/` — views split into movie, account, Telegram,
  verification, admin, static-page and multiverse modules.
- `coremovieshub/services/` — recommendations, universe linker,
  watch-provider lookup and Telegram digest formatting.
- `coremovieshub/management/commands/` — backfills, Telegram setup, the durable
  Telegram webhook queue worker and the weekly digest command.
- `coremovieshub/tests/` — webhook queue, caption parser, context processor,
  metadata resilience, universe linker, ratings and watch-provider regression tests.
- `templates/` — Django templates.
- `.github/workflows/ci.yml` — Django checks, migration checks and tests.
- `Dockerfile`, `docker-compose.yml` — containerized local/prod startup.

## Quality checks

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test coremovieshub.tests
```

`/sitemap.xml` lists public movie, multiverse and static pages. `/robots.txt`
points crawlers to the sitemap and excludes admin, dashboard and account paths.

## Developer links

- Portfolio: https://devjayesh-portfolio.netlify.app/
- GitHub: https://github.com/Jayeshkalkate
- LinkedIn: https://www.linkedin.com/in/jayesh-kalkate-31a250242/

## Latest UI fixes

- SceneSeek navigation now targets `https://sceneseek-web.onrender.com/` (the deployed web frontend).
- The homepage hero includes an animated poster collage sourced from featured titles, falling back to recent titles when no feature flag is set.
- Pagination's current-page indicator uses theme-aware contrast in both light and dark modes.
- Added responsive poster float, glow, card entrance and hover motion, with `prefers-reduced-motion` support.

After deploying, confirm the Render environment variable `SCENESEEK_BASE_URL` is set to `https://sceneseek-web.onrender.com` if it is explicitly configured in the service dashboard.

## Telegram webhook processing (important)

The webhook endpoint now only validates and saves Telegram updates to the
`TelegramWebhookUpdate` database queue. It returns quickly; it no longer runs
TMDb/TVMaze/AniList/Jikan requests inside a Gunicorn request.

Render deploys one `movieshub-telegram-worker` Background Worker using:

```bash
python manage.py process_telegram_updates --poll-interval 2
```

Keep this worker at **one instance** because the bot uses Telegram
`ConversationHandler` state. The worker retries transient failures up to five
times with backoff and recovers updates left locked by a crashed worker.
Updates at the final failed state can be inspected in Django Admin under
**Telegram webhook updates**.

After deploying, set/re-set the webhook once:

```bash
python manage.py set_webhook
```

The web and worker services must share the same `DATABASE_URL`,
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_SECRET`, `MAIN_CHANNEL_ID`, and
`TELEGRAM_ADMIN_IDS`. Background Worker and Cron plans may incur Render charges.

## Production security and provider keys

Set `DEBUG=false` on Render. Production settings also force debug off when Render
instance environment variables are present. TMDb API keys are redacted from
request logs. If an API key has ever appeared in a shared log or screenshot,
revoke it in the provider console and create a replacement.

## Staff user management

The staff dashboard now includes **Dashboard → Manage Users** (`/dashboard/users/`). It lists MoviesHub accounts and Telegram-linked profiles, with search and status filters. Staff can open a user's detail page to inspect the profile and activity timeline, pause or resume platform access, add an internal staff note, remove a member from the configured Telegram channel, or delete the MoviesHub account. These actions are separate: deleting a MoviesHub account does not unsubscribe the person from Telegram, and pausing a platform account does not remove them from the channel.

Run the database migration after deploying:

```bash
python manage.py migrate --noinput
```

The Telegram bot must be an administrator in the configured channel with permission to manage members. New joins are recorded from `chat_member` updates. Existing channel subscribers who joined before account tracking was enabled can open the MoviesHub bot and send `/start` once; the bot checks their current channel membership and syncs their account. Staff can also use the **Add / sync an existing channel member** field when they already know a Telegram numeric user ID. Telegram's Bot API does not offer a full historic subscriber roster, so the dashboard only counts accounts MoviesHub has learned about—it must not be treated as an authoritative live Telegram subscriber count.

Activity tracking starts after this version is deployed. The timeline records account creation, sign-ins/sign-outs, membership changes, movie detail views, trailer plays, download requests, watchlist changes, ratings, searches (without saving the search phrase), and staff actions. The old aggregate movie view/download counters cannot be retroactively attributed to individual users.


## Owner and Telegram bot role display

The admin/member dashboard displays one configured website account as the **Platform Owner** and the configured Telegram bot separately as **Admin Bot**. Other people remain ordinary subscribers/members; the bot is excluded from the MoviesHub user directory. On Render, set `MOVIESHUB_OWNER_USERNAME` to the owner's Django username if it differs from the default `Jayesh_Kalkate`. `TELEGRAM_BOT_USERNAME` controls the separate bot label.

The admin and user tables use theme-aware colors and horizontal scrolling on narrow screens. The movie detail view now uses a single poster, a consistent two-column layout on desktop, and stacked responsive sections on mobile.

## Member content requests

Members can submit a missing-title request from **Request Content** in the site navigation, the no-results search screen, or a movie detail page. Requests appear in **My Requests** and in the staff-only **Dashboard → Content Requests** queue. The queue tracks the 12-hour review target, status, requester, and any linked MoviesHub title.

Staff can move a request through New, Reviewing, Finding the content, Published on MoviesHub, Not available, or Closed. To mark a request as published, staff must link the actual movie record. Status changes trigger best-effort Telegram direct messages and/or email when the account has a reachable Telegram chat or an email address; the My Requests page always remains the persistent in-site status record. Telegram direct messages require the member to have started the bot in a private chat. If Telegram and email are not configured/reachable, the request update is still visible after sign-in.

**Service target:** the due time is recorded as 12 hours after submission. This is a review target, not a guarantee that every requested title can be sourced or published within that period. Staff should update requests honestly if availability takes longer or the title cannot be found.

Apply the new migration during deployment:

```bash
python manage.py migrate --noinput
```

The homepage Featured on MoviesHub section prefers titles explicitly marked as featured and automatically fills any remaining spaces from available catalogue titles, prioritizing views, rating, and recency. No extra cron job or API key is required.

## MoviesHub-hosted playback and downloads

MoviesHub can now store authorized media files directly in its configured Django media storage and deliver them through authenticated website routes. New user registrations include a required Content Access Terms checkbox. Existing accounts are prompted to accept the same terms before using playback or downloads; consent can be withdrawn from the consent page. Users do not need a Telegram account or Telegram channel membership to use these website media features.

### Uploading media

Use **Admin → Upload Content** to upload a media file directly to MoviesHub. Telegram mirroring is an optional checkbox and is disabled by default. To enable browser playback, prefer MP4 encoded with H.264 video and AAC audio, or WebM. MKV and AVI files may download but are not consistently supported by browsers. Existing Telegram-only files can be copied into MoviesHub storage with `python manage.py import_telegram_media --dry-run` followed by `python manage.py import_telegram_media`. This command uses the project's existing Telethon user session (`TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, and optionally `TELEGRAM_USER_SESSION`) to retrieve each source post and store its media in the configured storage. Small legacy Telegram files can still be proxied by the website when the Telegram bot is configured; large files should be imported or uploaded directly.

### Production storage

For production deployments, configure durable object storage (the project already supports S3-compatible storage) using `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_S3_REGION_NAME`. Without S3 or another persistent media volume, uploaded files may be lost when an ephemeral host restarts or redeploys. The application streams stored files through authenticated endpoints and supports HTTP byte ranges for video seeking.

`TELEGRAM_BOT_TOKEN` is no longer required just to start MoviesHub or serve media hosted in MoviesHub storage. Keep it configured only for optional Telegram bot features such as ingestion, notifications, or mirroring.

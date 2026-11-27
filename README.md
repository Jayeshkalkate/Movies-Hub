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

Open http://localhost:8000. The local Docker setup uses SQLite unless you set
`DATABASE_URL`. When running without Docker:

```bash
python -m venv .venv
# Activate the virtual environment, then:
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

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
- `coremovieshub/management/commands/` — backfills, Telegram setup and the
  weekly digest command.
- `coremovieshub/tests/` — universe-linker and Telegram digest tests.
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

# Database migration and loading animation fix

## Cause

The movie detail page queried `coremovieshub_movierating`, but the production
PostgreSQL database did not contain that table. Migration
`0010_rating_and_digest_subscription` defines it. This indicates unapplied
migrations or drift between `django_migrations` and the physical schema.

## Changes

- Added idempotent migration `0011_repair_discovery_tables`. It creates
  `MovieRating` and `TelegramDigestSubscription` only when the table is missing,
  including the case where migration 0010 is already recorded as applied.
- Render's web start command now runs migrations immediately before Gunicorn.
- Movie-detail rating reads and rating submissions degrade gracefully if the
  rating table is unavailable, preventing another HTTP 500 from that feature.
- Added a global animated loader for initial page load, internal navigation and
  form submissions. It has a timeout and honors reduced-motion preferences.
- Added regression tests for the fallback and migration-created tables.

## Deploy on Render

Push the updated project and ensure the web service uses the changed
`render.yaml`. If the Render dashboard has a manually overridden Start Command,
set it to:

```bash
python manage.py migrate --noinput && exec gunicorn movieshub.wsgi:application --workers 2 --timeout 90
```

Redeploy and verify in logs that migrations `0010` (if pending) and `0011`
complete successfully. A manual dashboard Start Command can override
`render.yaml`, so check the setting explicitly.

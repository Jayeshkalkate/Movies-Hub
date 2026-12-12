# Movie detail page reliability hardening

## Why this update exists

The movie detail view previously performed multiple optional network operations before returning HTML:

- Gemini re-ranking from `get_recommendations()` (up to the configured 20-second API timeout).
- TMDB watch-provider lookup (5-second HTTP timeout).
- Automatic trailer lookup, which can try TMDB, YouTube Data API, and YouTube search scraping sequentially (up to 6 seconds per backend).

A slow third-party API should not delay the primary movie page.

## Changes

- Movie detail recommendations now use database-only ranking (`use_ai=False`). AI-ranked search remains available to other callers.
- Movie detail uses cached watch-provider data only and retains the JustWatch search fallback. Other callers can still opt into network lookup.
- Movie detail uses only trailer URLs already stored on the movie or linked TMDB record. Automatic trailer discovery remains on the explicit Watch Trailer action.
- Optional user activity logging is protected so analytics failures do not break a movie page.
- A `movie_detail served ... duration_ms=...` log entry is emitted after a successful response.
- Recommendation cache keys distinguish AI-ranked and fast rule-based results, and invalidation clears both variants.

## Deployment

Replace the project files with this archive, run `python manage.py check`, then deploy. No database migration is required for these changes.

## Verification limits

Python syntax compilation and ZIP integrity were checked in the build environment. A live Render request and Django runtime checks against the production database were not available here. This change removes known synchronous third-party calls from the movie-detail request, but it does not prove the cause of any earlier Render edge 502. Correlate a reproduced failure with Render Events and logs for the same timestamp.

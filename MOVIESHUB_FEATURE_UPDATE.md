# MoviesHub feature update

This update builds on the supplied MoviesHub codebase. It focuses on the highest-impact usability and safety work from the supplied product roadmap rather than claiming that every roadmap item has been completed.

## Included in this package

### Public discovery
- Movie catalogue, category pages, movie detail pages, and search results are browseable without an account.
- The catalogue has deterministic filters for content type, category, genre, language, quality, release year, and sorting (recent, oldest, popular, rating, title).
- Search supports explicit content-type, genre, language, quality, year-range, minimum-rating, and sorting controls alongside the existing optional Gemini-assisted search.
- Explicit filters are applied before Gemini semantic re-ranking; an explicit sort selection takes precedence over relevance ranking.

### Personal library
- The existing account-scoped library is exposed from movie pages and the signed-in user menu.
- Users can save a title to Want to Watch, Currently Watching, Watched, Favorites, or Not Interested.
- The existing watchlist is reused for Want to Watch, avoiding a duplicate store.
- Library entries are visible only to their owner. Staff can inspect records from Django admin.

### Telegram download handoff
- The movie page shows **Download on Telegram** only for titles with an active staff-reviewed approval, a rights scope that explicitly includes Telegram channel distribution, and a trusted Telegram post URL.
- Clicking **Download on Telegram** redirects visitors to the original Telegram message. Approved titles do not require a MoviesHub sign-in; a signed-in account paused by staff remains blocked. Telegram handles channel access, download transfer, file-size limits, and device storage.
- MoviesHub does not call `getFile`, start background download jobs, proxy large media, assemble parts, or create another copy on the website service.
- Legacy website-stream and download-job URLs are retained only for compatibility. They redirect to the Telegram post or return HTTP 410 for the obsolete job-status endpoint.
- An approval is not inferred from a Telegram post or file ID. Missing, pending, rejected, expired, or incomplete rights records keep the handoff unavailable.

## Deployment / database notes

The supplied archive contains migrations `0017`–`0019` for rights review and audit history, plus `0020` to synchronize the updated Telegram distribution help text. Apply migrations before deploying this code:

```bash
python manage.py migrate --noinput
```

No private media-download gateway is required for the user download flow. If the bot itself uses a Local Bot API service for ingestion or upload operations, keep its Bot API URL configured independently.

Do not enable the Telegram handoff for a title unless the recorded evidence and scope cover distribution through the Telegram channel. The existence of a Telegram source file is not evidence of permission to redistribute it.

## Verification status

- Python source compilation: completed successfully with `python -m compileall -q coremovieshub movieshub metadata`.
- Django system checks and the automated Django test suite were not run in this build environment because Django and the project dependencies were not installed, and package installation could not reach the package index. Run `python manage.py check` and `python manage.py test coremovieshub.tests` in the project environment before deployment.

## Not included yet

The wider roadmap items that still need separate implementation include written reviews and moderation, a normalized series/season/episode model with progress tracking, notification preferences and push notifications, actor/director pages, custom shareable collections, account export/deletion, full analytics dashboards, and a complete accessibility/security audit. They are intentionally not represented as completed features in this package.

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

### Website download flow
- The movie page no longer sends a user to a Telegram post or asks the user to join a Telegram channel to obtain a download.
- Starting a queued download uses a CSRF-protected POST. The user then sees a MoviesHub status page, and a ready file is streamed from MoviesHub.
- Download job status and file endpoints require the initiating user’s session and re-check the title’s distribution approval.
- The hosted Bot API fallback redirects to a GET stream after POST initiation, allowing browser `Range`/resume requests.
- Direct website downloads are disabled by default. Staff must explicitly mark a title as authorized and choose a documented distribution-rights basis in the movie admin form before a direct file can be delivered.
- Multi-part / large-file preparation still requires the private Local Bot API download gateway. Telegram remains a backend source/ingestion integration in this codebase; it is not part of the end-user download journey.

## Deployment / database notes

The supplied archive already contains migration `0017_download_rights_and_personal_library.py` for the rights-approval fields and personal-library table. Apply migrations before deploying this code:

```bash
python manage.py migrate --noinput
```

For large or multi-part files, configure the private Local Bot API service and the MoviesHub download gateway using the existing environment-variable documentation. Hosted Bot API downloads remain subject to Telegram's hosted file-transfer limit.

Do not enable direct downloads for a title unless MoviesHub has verified that it has the required distribution rights. The existence of a Telegram source file is not evidence of permission to redistribute it.

## Verification status

- Python source compilation: completed successfully with `python -m compileall -q coremovieshub movieshub metadata`.
- Django system checks and the automated Django test suite were not run in this build environment because Django and the project dependencies were not installed, and package installation could not reach the package index. Run `python manage.py check` and `python manage.py test coremovieshub.tests` in the project environment before deployment.

## Not included yet

The wider roadmap items that still need separate implementation include written reviews and moderation, a normalized series/season/episode model with progress tracking, notification preferences and push notifications, actor/director pages, custom shareable collections, account export/deletion, full analytics dashboards, and a complete accessibility/security audit. They are intentionally not represented as completed features in this package.

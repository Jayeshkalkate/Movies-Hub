# MoviesHub download-flow and rights update

## Visitor experience

- A visitor browses public movie and series pages without using Telegram.
- An authenticated, active MoviesHub account can request a direct download only when the title has an explicit distribution-rights approval.
- The movie page opens a MoviesHub progress page; it does not open a Telegram post, bot, channel or membership prompt.
- When the private Local Bot API gateway is enabled, MoviesHub queues preparation, polls job status, and streams the completed file to the browser.
- Smaller single-part files can use the hosted Telegram Bot API fallback, subject to its current service limits.

## Rights approval (required)

Direct downloads are disabled by default for every title. In Django Admin, staff must:

1. Verify MoviesHub has the legal right to distribute the exact file.
2. Set **Download authorized**.
3. Select a **Download rights basis** (licensed, written permission, public domain or MoviesHub-owned content).
4. Add a rights-reference URL when one exists.

A Telegram channel post or file ID is not proof of permission. Titles without both the explicit approval flag and a recorded rights basis remain discoverable and can show legal provider links, but cannot be downloaded from the website.

## Deployment

`TELEGRAM_LOCAL_API_ENABLED` remains `false` by default. Do not enable it until the Local Bot API service, persistent disk, API ID/hash, private gateway secret and hosted-bot logout migration are completed. Follow `TELEGRAM_WEBSITE_DOWNLOADS.md` before enabling it.

The background queue requires:

- `TELEGRAM_LOCAL_API_ENABLED=true`
- a reachable private `TELEGRAM_DOWNLOAD_GATEWAY_URL` (or host setting)
- `TELEGRAM_DOWNLOAD_GATEWAY_TOKEN`
- the Bot API service and gateway sharing the prepared-file storage

The website flow does not require visitors to join a Telegram channel or install Telegram.

## Personal Library

The signed-in account menu now includes **My Library** with Want to Watch, Currently Watching, Watched and Favorites. Library status changes are user-scoped and use POST requests with CSRF protection. The existing Watchlist URL remains available for compatibility.

## Database

Run `python manage.py migrate --noinput` after deploying. The rights fields default to disabled, so staff must review existing titles before enabling any direct download.

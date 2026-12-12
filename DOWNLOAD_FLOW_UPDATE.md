# MoviesHub download-flow update

The visitor-facing download flow no longer requires Telegram channel membership.

- Visitors sign in to MoviesHub with their MoviesHub account.
- They click **Download in Background** on a movie page.
- Django starts a background preparation job through the private Telegram download gateway.
- The MoviesHub progress page polls job status and starts the browser download when the file is ready.
- The visitor does not need to open Telegram, join a channel, use a Telegram bot, or provide Telegram credentials.
- The backend bot still needs authorized access to the source channel and the configured file IDs.
- Staff-paused and inactive MoviesHub accounts remain blocked.

## Deployment reminder

`TELEGRAM_LOCAL_API_ENABLED` remains `false` in `render.yaml` intentionally. Do not enable it until the private Local Bot API service, persistent disk, API ID/hash, shared gateway secret, and one-time hosted-bot logout migration are completed. Follow `TELEGRAM_WEBSITE_DOWNLOADS.md` before changing that setting.

This project does not set an arbitrary MoviesHub file-size cap in Local Bot API mode. Actual downloads still depend on Telegram source-file availability, ordered part IDs for split files, available persistent storage, network capacity, and deployment limits.


Telegram membership is not part of download authorization. Visitors use an active MoviesHub website account, and the Download button opens the configured Telegram post.

# Retired website download flow

The former MoviesHub-to-browser download queue, progress page, private file gateway, and streaming response are no longer used. The current download flow is documented in [TELEGRAM_REDIRECT_DOWNLOADS.md](TELEGRAM_REDIRECT_DOWNLOADS.md).

Users click **Download on Telegram** and are redirected to the original Telegram post. The website does not retrieve or proxy the file. The Telegram bot may still use the Local Bot API independently for ingestion or upload tasks, but the download gateway URL/token are not needed for the user-facing handoff.

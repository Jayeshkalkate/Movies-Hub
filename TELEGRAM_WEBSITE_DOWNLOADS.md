# Retired: MoviesHub website media downloads

This download architecture has been retired. MoviesHub no longer retrieves Telegram files through the Bot API, stages files on a local gateway, queues browser downloads, or streams media through Django.

The current flow is documented in [TELEGRAM_REDIRECT_DOWNLOADS.md](TELEGRAM_REDIRECT_DOWNLOADS.md): eligible users click **Download on Telegram** and MoviesHub redirects them to the existing Telegram post. Telegram handles the transfer and its own file-size and account restrictions.

The Local Bot API settings may still be used by the bot for ingestion or upload operations, but the website download workflow no longer requires `TELEGRAM_DOWNLOAD_GATEWAY_URL` or `TELEGRAM_DOWNLOAD_GATEWAY_TOKEN`.

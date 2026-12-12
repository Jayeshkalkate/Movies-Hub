# Telegram membership verification removal

MoviesHub no longer requires visitors to join or verify a Telegram channel. The following visitor-facing features were removed:

- `/verify/`, `/check-verification/`, and `/join-channel/<id>/` routes
- Telegram Login Widget sign-in (normal MoviesHub username/password registration and login remain)
- Verification prompts and navigation links
- Membership checks as a condition for viewing or downloading content

The private Telegram webhook remains because it is used by the administrator's content-ingestion workflow (receiving channel posts, file IDs, captions, and metadata). It is not a visitor verification feature. Existing membership records are retained for backward-compatible admin/account history; no new visitor verification is performed.

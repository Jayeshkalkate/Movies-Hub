# Free Telegram post handoff

MoviesHub's free-tier download button opens the exact public Telegram post stored in
`TelegramMovie.telegram_message_link`. Telegram itself handles the media download;
MoviesHub does not proxy, cache, or report Telegram's download progress.

For each title, set its public Telegram post URL in MoviesHub Admin. The link must
be an HTTPS `t.me` or `telegram.me` message URL. A visitor must have access to the
post (public channel posts are viewable through their public link).

The movie page also includes an **Invite friends to MoviesHub** action. It shares
the MoviesHub movie-page URL, not the Telegram post URL.

## Important Telegram limitation

Telegram's **Restrict Saving Content** setting blocks forwarding and also limits
saving/downloading media from channel posts. Therefore it cannot be enabled if
visitors are expected to download the original file using Telegram's own client.
With that setting disabled, Telegram does not guarantee that visitors cannot
forward or otherwise redistribute the post/media. MoviesHub can encourage users
to share the MoviesHub platform link, but cannot technically enforce that choice
while still allowing native Telegram downloads.

Only link to media that MoviesHub has permission to distribute.

## Render free-tier configuration

The Blueprint no longer provisions the paid Telegram Local Bot API service,
background worker, or scheduled digest service. The website uses the existing
hosted Render web service and public Telegram post links. Telegram bot update
processing runs inline in the web service; background queue throughput and
scheduled digest execution are not provided by this free-only configuration.

## Sharing and automatic metadata enrichment

Movie pages use the browser's native Web Share API where supported. This opens
whatever compatible share targets are available on the visitor's device. If the
browser does not support native sharing, MoviesHub displays fallback links for
WhatsApp, Telegram, Facebook, X, email, and copying the MoviesHub page URL.
Invitations always share the MoviesHub page URL, never the Telegram source URL.

For existing records, select one or more titles in Django Admin and run
**Auto-fill missing metadata (catalogue lookup)** from the Actions menu. The
operation searches the configured metadata catalogues using the title, year,
caption/description, and filename. It fills only fields for which a catalogue
returns reliable data and preserves all values already entered by an admin.
New Telegram channel posts continue to use the existing automatic metadata
pipeline during ingestion. Some fields (for example editorial availability
status, homepage featuring, or file-specific source identifiers) cannot be
reliably inferred from public catalogues and remain admin-controlled. MoviesHub
does not invent values when a provider has no reliable match.

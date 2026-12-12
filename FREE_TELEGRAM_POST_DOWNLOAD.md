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

For existing records, the Django Admin action **Auto-fill missing metadata
(selected records)** remains available. To process the entire catalogue without
selecting each page, run the bulk command from the Render web-service Shell:

```bash
python manage.py enrich_movie_metadata --dry-run --skip-trailers
python manage.py enrich_movie_metadata
```

The command checks all incomplete records by default, searches the configured
metadata catalogues using the upload caption/description, filename and title,
and fills only missing values. Existing admin-entered values are preserved.
It can populate release date/year, synopsis, poster/backdrop, rating, duration,
genres, language, quality, content type, category, tags, TMDB ID and a trailer
when the configured sources provide reliable data. It also derives file size
from Telegram byte counts already stored on the record. See
`ENRICH_EXISTING_CONTENT.md` for batch options and limitations.

New Telegram channel posts continue to use the existing metadata pipeline
during ingestion. Editorial choices (such as homepage featuring) and
source-specific facts that are not available in the database or provider
catalogues remain unchanged. MoviesHub does not invent values when a provider
has no reliable match.

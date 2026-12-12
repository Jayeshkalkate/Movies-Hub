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

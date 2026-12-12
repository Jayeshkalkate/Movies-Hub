# Telegram post links and automatic featured titles

## Telegram download handoff

MoviesHub does not copy, proxy, or stream movie files. After the existing account-access and rights-review checks pass, **Download on Telegram** redirects to the exact Telegram post that contains the content.

The canonical link format is:

- Public channel: `https://t.me/<public_channel_username>/<message_id>`
- Private channel: `https://t.me/c/<internal_channel_id>/<message_id>`

Public channels now use the username returned by Telegram. New channel posts and bot/admin uploads update the saved username automatically. A private channel post can only be opened by Telegram users who are members of that channel; MoviesHub cannot bypass Telegram's membership controls.

### Repair links for content already in the database

After deploying the `0021_telegramchannel_public_username` migration, run once in the project environment (where `TELEGRAM_BOT_TOKEN` is configured):

```bash
python manage.py sync_telegram_channel_links
```

The bot must have access to each channel so `getChat` can return its public username. The command updates only channel usernames and each movie's Telegram post URL. It does not alter movie metadata, rights fields, approval history, or media files. Private channels keep their private post URLs. Channels that the bot cannot resolve are reported and skipped.

You can also set the `public_username` field on a Telegram Channel in Django admin, without the leading `@`, when you already know the correct public username.

## Automatic featured titles

The homepage now selects its featured titles automatically from non-upcoming catalogue records, ranking by views, then rating and recency. It no longer requires an administrator to set the `is_featured` checkbox. The flag is recalculated after movie creation, update, or deletion, and the Render build runs `python manage.py update_featured` once to initialize existing records after deployment.

## Rights and access boundary

A Telegram post existing in a channel is not by itself proof that MoviesHub has distribution permission. The Telegram redirect remains unavailable unless the existing rights workflow records an approved legal basis, evidence reference, reviewer and a scope that explicitly permits Telegram distribution. Private channel access also remains subject to Telegram membership.

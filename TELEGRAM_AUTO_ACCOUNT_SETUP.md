# MoviesHub automatic Telegram accounts

MoviesHub can now create a website account when a person joins the configured
main Telegram channel. The account is linked to the Telegram user ID and can be
opened on the website through **Continue with Telegram**.

## What the integration does

1. Telegram sends a `chat_member` update when a member joins or leaves.
2. The bot handler creates one Django user for a new member, or updates the
   existing linked account. The account has an unusable password and is not
   assigned a fabricated email address.
3. The account stores only the Telegram ID, first and last name, public
   username, and language code when available.
4. On the website, the member chooses **Continue with Telegram**. MoviesHub
   verifies Telegram's signed login data and calls `getChatMember` to check
   that the user is still in the main channel before creating a browser session.
5. When Telegram reports that an automatically created account has left or
   been removed from the main channel, its platform library/download access is
   paused. Rejoining restores access.

Telegram does not provide a phone number or email address in a channel-member
update or the legacy Login Widget payload. MoviesHub does not attempt to infer
or scrape those details.

## Required one-time setup

1. Set `MAIN_CHANNEL_ID` to the numeric ID of the official MoviesHub channel
   (normally a value beginning with `-100`). Keep the existing `TELEGRAM_BOT_TOKEN`,
   `TELEGRAM_SECRET`, and `BASE_URL` values configured for both the web service
   and the Telegram worker.
2. Add the bot as an **administrator** in the official channel. Telegram only
   sends `chat_member` updates about other users to administrator bots.
3. In a private chat with `@BotFather`, run `/setdomain` and select the MoviesHub
   bot. Register the hostname used by `BASE_URL` (for example,
   `movies-hub-6dhp.onrender.com`) for the Telegram Login Widget.
4. Deploy the code and run:

   ```bash
   python manage.py migrate --noinput
   python manage.py set_webhook
   ```

   The webhook command now explicitly subscribes to `chat_member` updates as
   well as the existing update types. The single Telegram queue worker must be
   running to process these events.
5. Add a pinned notice to the channel explaining that joining creates a basic
   MoviesHub account using Telegram profile fields and that users can sign in
   on the website with Telegram. This makes the account-creation behavior
   transparent before members join.

## Existing channel members

Telegram does not provide bots with a general endpoint to enumerate every
channel subscriber, so the project cannot bulk-import historic members just
from the channel ID. Existing members can still create/activate their account
by opening the website and completing **Continue with Telegram**; the sign-in
endpoint validates their Telegram identity and checks live channel membership.

## Local verification

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test coremovieshub.tests.test_telegram_auto_accounts
```

The legacy JavaScript Login Widget is used for compatibility with the existing
bot setup. Telegram's current login documentation also describes its newer
OpenID Connect flow; a future migration can replace the widget without
changing the channel-membership account-sync service.


### Existing password accounts

Members who already have a password-based account should sign in and complete the existing Telegram verification/link flow before relying on automatic creation. Telegram does not provide an email address to match an unlinked account to a channel join, so a separate account may otherwise be created.

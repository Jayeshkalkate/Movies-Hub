# MoviesHub website downloads through Telegram

MoviesHub's download route now keeps the user on MoviesHub and streams files
through the Django server. It does not redirect users to a Telegram post.

## How it works

- A signed-in user must pass the existing official-channel membership check.
- The movie record must contain a Telegram `file_id` that the configured bot
  can access.
- Files up to 20 MB can be downloaded using Telegram's hosted Bot API.
- Larger files require a self-hosted **official Telegram Bot API server**.
  The web app then calls that server's `getFile` and file-download endpoints
  and streams the response to the browser.
- No Telegram user session, OTP, phone number, or browser automation is used
  for downloads. Telegram login is not treated as permission to read a
  person's private Telegram account.

Only use this flow for media MoviesHub is authorized to distribute.

## Environment configuration

For files up to 20 MB, the default configuration is sufficient:

```env
TELEGRAM_BOT_TOKEN=...
TELEGRAM_LOCAL_API_ENABLED=false
```

For larger files:

1. Deploy Telegram's official Bot API server in local mode on infrastructure
   reachable by the Django web service. Follow Telegram's own deployment
   instructions and secure the endpoint so it is not publicly accessible.
2. Configure the web service:

```env
TELEGRAM_API_BASE_URL=http://YOUR_INTERNAL_BOT_API_HOST:8081
TELEGRAM_LOCAL_API_ENABLED=true
```

`TELEGRAM_API_BASE_URL` is the server root (no trailing slash). The application
will request `/bot<TOKEN>/getFile` and `/file/bot<TOKEN>/<file_path>` from it.
Keep the Bot API server and Django service on a private network where possible.
Never expose the bot token in frontend JavaScript or browser URLs.

3. Ensure the bot is an administrator/member of the source channel and that
   the movie's `telegram_file_id` was collected from a message the bot can
   access. A Telegram post URL alone is not sufficient to stream a file.
4. Deploy the updated app and test with one small and one large file that
   MoviesHub has permission to distribute.

## Expected behavior

- Supported file: browser receives an attachment from the MoviesHub domain.
- Missing `file_id`: MoviesHub shows an unavailable message; it does not send
  the visitor to Telegram.
- Large file while local Bot API is disabled: MoviesHub explains that the
  local Bot API service is required; it does not redirect to Telegram.
- Telegram API/network failure: MoviesHub reports a retryable download error.

The existing membership gate and activity logging remain in place.

# MoviesHub Telegram post handoff

## User flow

1. A signed-in user opens a title page and selects **Download on Telegram**.
2. MoviesHub confirms the user's account is active, the title has an unexpired staff-reviewed rights approval, and a trusted Telegram post URL exists.
3. MoviesHub redirects the browser to the original Telegram channel post.
4. Telegram handles joining/visibility rules, download transfer, supported file sizes, and device storage.

MoviesHub does not call Telegram `getFile`, create download jobs, proxy media bytes, assemble file parts, or save another copy on its web service. This avoids consuming MoviesHub web-service storage and bandwidth for large titles.

## Telegram post URL

Public channels use the direct post format `https://t.me/<username>/<message_id>`. The username is learned automatically from new channel posts and bot/admin uploads. For titles already imported before the username field existed, run `python manage.py sync_telegram_channel_links` after deploying migration `0021_telegramchannel_public_username`; the bot must have access to each channel for Telegram's `getChat` method to return its username.

Private channels use `https://t.me/c/<internal_channel_id>/<message_id>`. The app accepts only Telegram post URLs with a valid username/message ID or private channel/message ID structure; other stored URLs are ignored. If neither a valid stored post URL nor a resolvable channel/message ID exists, the download button stays unavailable until the post destination is fixed.

For private channels, the user must have access to the Telegram channel to view/download the post. MoviesHub does not bypass Telegram membership or file-delivery restrictions.

## Rights gate

The redirect is available only when the title has an active, staff-reviewed rights approval, including a legal basis, evidence reference, explicit distribution scope, reviewer identity and review timestamp. The distribution scope must explicitly mention Telegram channel distribution and any territory/format limits. A Telegram post, file ID, or channel membership is not evidence of redistribution permission. Pending, rejected, expired, or incomplete records remain unavailable.

Bulk rights review remains a review workflow only; it must not fabricate evidence or grant rights based solely on a record's presence in the database or channel.

## Legacy routes

The old website-stream and file-job URLs are retained for compatibility but no longer retrieve or stream content. Legacy requests either redirect to the verified Telegram post or return HTTP 410 for the obsolete job-status endpoint.

## Deployment

Deploy the application and run:

```bash
python manage.py migrate
python manage.py sync_telegram_channel_links
python manage.py update_featured
python manage.py check
python manage.py test coremovieshub.tests.test_download_access
python manage.py test coremovieshub.tests.test_download_rights_review
python manage.py test coremovieshub.tests.test_automatic_featured
```

The featured-title list is calculated automatically and refreshed when catalogue rows are created, updated or deleted. The Render build also initializes the featured flags during deployment.

The private download gateway is no longer required for this flow. `TELEGRAM_LOCAL_API_ENABLED` may still be used if the bot itself depends on a Local Bot API server; in that case, `TELEGRAM_API_HOST` or `TELEGRAM_API_BASE_URL` is still required. Gateway URL/token variables are not required by website download clicks.

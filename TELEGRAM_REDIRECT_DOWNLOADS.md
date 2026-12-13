# MoviesHub Telegram post handoff

## User flow

1. A visitor opens a title page and selects **Download on Telegram**. No MoviesHub sign-in is required for an approved title, unless the visitor is signed in to an account that staff have paused.
2. MoviesHub confirms the title has an unexpired staff-reviewed rights approval and a trusted Telegram post URL. The recorded scope is checked for explicit exclusions (for example, “website only”), but it does not have to contain the literal word “Telegram”.
3. MoviesHub redirects the browser to the original Telegram channel post.
4. Telegram handles joining/visibility rules, download transfer, supported file sizes, and device storage.

MoviesHub does not call Telegram `getFile`, create download jobs, proxy media bytes, assemble file parts, or save another copy on its web service. This avoids consuming MoviesHub web-service storage and bandwidth for large titles.

## Telegram post URL

The app uses the stored `telegram_message_link` only when it is an HTTPS URL on `t.me` or `telegram.me`. When that value is missing or unsafe, the app can derive a private-channel message URL from a `-100...` channel ID and a stored Telegram message ID. If neither is available, the download button stays unavailable until the post link is recorded.

For private channels, the user must have access to the Telegram channel to view/download the post. MoviesHub does not bypass Telegram membership or file-delivery restrictions.

## Rights gate

The redirect is available only when the title has an active, staff-reviewed rights approval, including a legal basis, evidence reference, distribution scope, reviewer identity and review timestamp. The scope does not need to contain the literal word “Telegram”; explicit exclusions such as “website only” prevent the handoff. A Telegram post, file ID, or channel membership is not evidence of redistribution permission. Pending, rejected, expired, or incomplete records remain unavailable.

Bulk rights review remains a review workflow only; it must not fabricate evidence or grant rights based solely on a record's presence in the database or channel.

## Legacy routes

The old website-stream and file-job URLs are retained for compatibility but no longer retrieve or stream content. Legacy requests either redirect to the verified Telegram post or return HTTP 410 for the obsolete job-status endpoint.

## Deployment

Migration `0020_telegram_distribution_scope_help_text` synchronizes the updated rights-field help text; it does not alter or delete movie content. Deploy the application and run:

```bash
python manage.py check
python manage.py test coremovieshub.tests.test_download_access
python manage.py test coremovieshub.tests.test_download_rights_review
```

The private download gateway is no longer required for this flow. `TELEGRAM_LOCAL_API_ENABLED` may still be used if the bot itself depends on a Local Bot API server; in that case, `TELEGRAM_API_HOST` or `TELEGRAM_API_BASE_URL` is still required. Gateway URL/token variables are not required by website download clicks.

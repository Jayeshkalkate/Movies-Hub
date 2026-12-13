# MoviesHub: Telegram Distribution Rights Review

The rights-review workflow is part of the staff dashboard and Manage Movies page. Staff do not need to use Django Admin for normal approval work.

## Admin pages

- `/dashboard/`: shows counts for awaiting review, currently approved, rejected, and expired titles, plus a short review queue.
- `/dashboard/movies/`: provides rights status, filters, per-title review, and bulk selection across all matching pages.
- `/dashboard/movies/<movie_id>/rights/`: evidence and decision form.

All endpoints are protected by Django's staff-member check. Review decisions use POST and CSRF protection.

## Approval requirements

To approve Telegram channel distribution, a staff member must provide:

1. A legal basis (licence, written permission, public domain, or original/owned content).
2. A reference URL to the supporting evidence.
3. A distribution scope recording the permission's territory, language, format, or other restrictions. The scope does not need to contain the literal word “Telegram”; explicit exclusions such as “website only” still block the Telegram handoff.
4. An optional permission expiry date. Expired permission automatically disables the handoff.
5. Reviewer notes describing what was checked.

The reviewer must independently confirm that the evidence is authentic and grants the relevant distribution rights to MoviesHub. A Telegram post, file ID, or channel membership is not evidence of redistribution rights. The application cannot authenticate documents or rights holders automatically.

A rejection requires an internal reason. Pending, rejected, expired, or incomplete approvals do not expose Telegram post links. The staff account and review timestamp are recorded, and every decision is saved as an immutable `DownloadRightsReviewAudit` snapshot.

Bulk review is an administrative workflow only. It applies the supplied decision in one database transaction, writes audit snapshots, and reports selected, successful, skipped, and failed records. Cross-page **Select all matching** respects the active search/category/rights filters and supports excluding visible records. Approval evidence and scope must genuinely cover every selected title; the application does not infer rights from the presence of content in Telegram.

## Deployment and testing

Migration `0020_telegram_distribution_scope_help_text` updates the rights-field help text; it does not change movie records. The earlier rights and audit migrations also need to be applied if they have not already been deployed:

```bash
python manage.py migrate --noinput
python manage.py check
python manage.py test coremovieshub.tests.test_download_rights_review
python manage.py test coremovieshub.tests.test_download_access
python manage.py test coremovieshub.tests.test_site_reliability
```

The user-facing **Download on Telegram** button opens the original Telegram post. MoviesHub does not retrieve the media, proxy it, or store a second copy. Telegram handles its own access, size, and transfer restrictions.

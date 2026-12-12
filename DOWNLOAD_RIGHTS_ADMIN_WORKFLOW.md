# MoviesHub: Website Download Rights Review

The rights-review workflow is part of the existing staff dashboard and Manage Movies page. Staff do not need to use Django Admin for normal approval work.

## Admin pages

- `/dashboard/`: shows counts for awaiting review, currently approved, rejected, and expired titles, plus a short review queue.
- `/dashboard/movies/`: adds a download-rights status column, a rights-status filter, and a per-title **Review rights** action. Bulk selection can target the current page or every title matching the active filters across all pages.
- `/dashboard/movies/<movie_id>/rights/`: evidence and decision form opened from the queue or Manage Movies table.

All endpoints are protected by Django's staff-member check. The decision form uses POST and CSRF protection.

## Approval requirements

To approve website distribution, a staff member must provide:

1. A legal basis (licence, written permission, public domain, or original/owned content).
2. A reference URL to the supporting evidence. Keep private evidence in a storage location with suitable access controls; this field is not displayed on the public movie page.
3. The exact distribution scope (for example territory, downloadable delivery, language or other restrictions).
4. An optional permission expiry date. If one is provided and has passed, download authorization automatically fails.

The staff member should independently check that the evidence is authentic and grants the relevant rights to MoviesHub. The app cannot authenticate documents, rights holders, or legal scope automatically. Telegram availability is not proof of redistribution rights.

A rejection requires an internal reason. A pending decision disables direct downloads. The staff account and review timestamp are recorded with the latest decision. Each review decision is also recorded as an immutable `DownloadRightsReviewAudit` snapshot, including reviewer, timestamp, decision, evidence reference, distribution scope, expiry, and notes.

Bulk review has no fixed 100-title cap. It applies matching records in a single database transaction, skips malformed records with a missing title, and reports selected, succeeded, skipped, and failed totals. Cross-page **Select all matching** uses the active search/category/rights filters and supports excluding unchecked rows from the current page. Database failures roll back both movie changes and corresponding audit snapshots.

## Migration and existing titles

Apply the new schema with:

```bash
python manage.py migrate
python manage.py check
```

Migration `0018_download_rights_review_workflow` intentionally disables any legacy direct-download approvals and sets existing titles to `not_reviewed`. Migration `0019_download_rights_review_audit` adds the immutable review-history table. Administrators must review titles again in MoviesHub before website download access is enabled. These migrations do not delete movie records or Telegram source references.

## Testing

```bash
python manage.py test coremovieshub.tests.test_download_rights_review
python manage.py test coremovieshub.tests.test_download_access
python manage.py test coremovieshub.tests.test_site_reliability
python manage.py test coremovieshub.tests.test_telegram_movie_parts
```

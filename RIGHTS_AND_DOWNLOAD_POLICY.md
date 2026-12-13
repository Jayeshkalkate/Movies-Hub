# MoviesHub rights and Telegram distribution policy

## Default behavior

- Movie discovery, metadata, search, watchlists, and legal watch options remain available independently of Telegram distribution approval.
- Every newly created movie starts with `download_authorized=False` and `download_rights_status=not_reviewed`.
- Telegram channel presence, an upload by an administrator, or possession of a Telegram file ID is not evidence of redistribution permission.
- Existing titles migrated to the review workflow are disabled for Telegram channel handoff until reviewed.

## Approving a title

Use **Dashboard → Manage Movies → Review rights**. Approve only when MoviesHub has a documented legal basis for the exact distribution being offered. Record:

1. Legal basis (licence, written permission, public domain, or owned/original content).
2. Internal evidence reference.
3. The distribution scope, including relevant territory, format, and any exclusions. The scope does not need to contain the literal word “Telegram”, but an explicit restriction such as “website only” blocks Telegram handoff.
4. Expiry date when the permission is time-limited.
5. Reviewer notes describing what was checked.

The application records the staff account and review timestamp. Expired permissions do not authorize downloads. Reject or leave pending when evidence or scope is unclear. An approved record remains the minimum permission gate; Telegram channel presence alone never approves a title.

## New and existing titles

Do not bulk-approve all existing or future titles based solely on their presence in a Telegram channel. Bulk review is an administrative efficiency feature, not an automatic rights determination: only approve records when the evidence and exact distribution scope genuinely cover every selected title. New titles remain discoverable, but Telegram channel distribution stays disabled until rights are reviewed. This default is intentional and is covered by a regression test.

## Operational checks

After deployment:

```bash
python manage.py migrate
python manage.py check
python manage.py test coremovieshub.tests.test_download_rights_review
python manage.py test coremovieshub.tests.test_download_access
```

A reviewer must assess the authenticity and legal scope of the underlying evidence. The software records the decision; it does not independently establish copyright ownership or validate a licence.

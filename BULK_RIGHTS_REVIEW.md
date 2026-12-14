# Bulk rights review in Manage Movies

The Manage Movies page supports applying one shared staff rights-review decision to selected titles, including every record matching the current filters across pagination.

1. Open **Dashboard → Manage Movies**.
2. Apply search, category, or rights-status filters to define the target set.
3. Tick individual rows or use **Select all on this page**. To include every matching title across all pages, choose **Select all matching titles across all pages**.
4. Uncheck any visible rows that should be excluded. The selection counter reports the cross-page selection and exclusions.
5. Choose **Approve selected**, **Keep pending**, or **Reject selected**.
6. For approval, provide a legal basis and evidence/licence URL when the selected records do not already contain them; blank fields preserve each title’s existing values. Enter territory or format limits only when you need to replace existing scope details. The reviewer must explicitly check the Telegram-distribution confirmation checkbox before applying an approval. The final approval dialog is an additional safeguard, not a substitute for the checkbox. The evidence and confirmation must genuinely apply to every selected title. Add an expiry date when the permission has one.
7. For approval, explicitly tick the Telegram-distribution confirmation checkbox, then click **Apply** and confirm the final approval dialog. Review the success, skipped, and failed counts and any row-level validation messages. The app records `Telegram channel distribution` in the scope automatically when the confirmation is accepted.

Bulk processing does not bypass evidence requirements, manufacture permissions, or approve content merely because it exists in the database or Telegram channel. Titles with pending, rejected, expired, or incomplete approval remain unavailable through the website's Telegram handoff. An active approval does not need the literal word “Telegram” in its scope, but explicit limitations such as “website only” still block handoff. Newly imported Telegram titles remain unreviewed by default.

### Expiry-date input compatibility

The shared rights-review form explicitly accepts ISO dates (`YYYY-MM-DD`) and day-first dates (`DD-MM-YYYY`, `DD/MM/YYYY`, `DD.MM.YYYY`). The bulk form still treats the expiry as optional and rejects dates earlier than the current local date.

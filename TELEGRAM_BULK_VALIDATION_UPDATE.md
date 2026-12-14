# MoviesHub Telegram bulk confirmation and link audit update

## What changed

- Bulk approval can reuse each title's existing legal basis and evidence reference. Leave those fields blank to preserve the stored values.
- A single explicit confirmation records that the permission covers distribution through the MoviesHub Telegram channel for every selected title. The approval form now requires the reviewer to check the explicit Telegram-distribution confirmation checkbox before submission; the final approval dialog is an additional safeguard. The app adds `Telegram channel distribution` to the stored scope and audit snapshot.
- Existing territory / format limits are preserved when the bulk scope field is left blank.
- Bulk approval skips records that still lack a valid legal basis, evidence reference, Telegram-distribution confirmation, or have expired permission. It does not auto-approve those records.
- Movie detail pages now distinguish an existing Telegram post link with unconfirmed permission from a genuinely missing Telegram post link.
- Migration `0021_telegram_channel_public_links` introspects the real schema and adds `public_username` or `invite_link` only when the column is missing. This addresses the duplicate-column migration error on databases where one or both columns already exist.
- New command: `python manage.py validate_telegram_links`. It audits all stored Telegram link references for local structure and reports whether the references are public or private.

## Important validation limitation

`validate_telegram_links` verifies the locally stored message/channel data and the generated `https://t.me/...` URL format. It does **not** query Telegram to prove that each post still exists or that every visitor can access it. Private-channel links require the visitor to be a channel member. A successful link audit is not a rights approval.

## Apply the update

1. Back up the current project folder and database before replacing files.
2. Extract this project ZIP over the existing project folder, preserving your `.env` and other deployment secrets. Do not overwrite your environment file with a sample file.
3. From the project directory, run:

   ```bash
   python manage.py migrate
   python manage.py makemigrations --check
   python manage.py check
   ```

4. Audit all Telegram post references:

   ```bash
   python manage.py validate_telegram_links --show-invalid
   ```

## Bulk workflow

1. Open **Dashboard → Manage Movies**.
2. Filter to `Approved` to select titles whose legal basis and evidence are already recorded and not expired.
3. Choose **Select all matching titles across all pages**.
4. Choose **Approve selected** and check the Telegram-distribution confirmation.
5. Leave legal basis, evidence URL, and territory / format limits blank to preserve each title's existing values. Only do this when the existing evidence and recorded permission really cover Telegram channel distribution for every selected title.
6. Apply the bulk action and review the success / skipped counts.
7. Review `Not reviewed` titles separately. They can be bulk-approved only when an applicable legal basis and evidence reference are supplied for those records. Incomplete or expired records are skipped.

The bulk confirmation is an auditable staff attestation; it is not independent legal verification by the application. Do not approve a title unless you have the rights or permission to distribute it through the Telegram channel.

## Test status

The Python files were syntax-compiled and parsed during packaging. Django is not installed in the packaging environment, so the Django test suite and database migrations could not be executed here. Run the commands above against a backed-up copy of your Neon database and review the output before deployment.

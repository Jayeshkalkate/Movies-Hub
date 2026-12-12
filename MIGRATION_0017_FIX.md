# Migration 0017 fix

Fixed Django migration loading error: `AddIndex` now specifies the explicit index name `pl_user_status_upd_idx`. The matching `Meta.indexes` declaration in `coremovieshub/models.py` uses the same name, so Django should not generate a follow-up rename migration.

After replacing your project files, run:

```bash
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py check
```

If `makemigrations --check --dry-run` reports unrelated model changes, review those separately rather than deleting existing migrations.

"""Repair discovery tables if a production DB has migration/schema drift."""

from django.db import migrations


def ensure_discovery_tables(apps, schema_editor):
    connection = schema_editor.connection
    existing_tables = set(connection.introspection.table_names())
    for model_name in ("MovieRating", "TelegramDigestSubscription"):
        model = apps.get_model("coremovieshub", model_name)
        table_name = model._meta.db_table
        if table_name not in existing_tables:
            schema_editor.create_model(model)
            existing_tables.add(table_name)


def noop_reverse(apps, schema_editor):
    # Never drop potentially user-owned data during a reverse migration.
    pass


class Migration(migrations.Migration):
    dependencies = [("coremovieshub", "0010_rating_and_digest_subscription")]
    operations = [migrations.RunPython(ensure_discovery_tables, noop_reverse)]

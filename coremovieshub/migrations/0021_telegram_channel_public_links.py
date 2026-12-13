from django.db import migrations, models


def ensure_telegram_channel_link_columns(apps, schema_editor):
    """Add link columns only when they are absent from the actual database.

    Some deployments received these columns from an earlier manual/schema update
    while Django's migration recorder still considered 0021 unapplied. Introspect
    first so applying this migration does not fail with DuplicateColumn.
    """
    TelegramChannel = apps.get_model("coremovieshub", "TelegramChannel")
    table_name = TelegramChannel._meta.db_table
    connection = schema_editor.connection
    quote = connection.ops.quote_name

    with connection.cursor() as cursor:
        existing_columns = {
            column.name
            for column in connection.introspection.get_table_description(cursor, table_name)
        }

    columns_to_add = (
        ("public_username", models.CharField(max_length=64, blank=True, default="")),
        ("invite_link", models.URLField(blank=True, default="")),
    )

    for column_name, field in columns_to_add:
        if column_name in existing_columns:
            continue
        db_type = field.db_type(connection)
        if not db_type:
            raise RuntimeError(f"Cannot determine database type for TelegramChannel.{column_name}")
        schema_editor.execute(
            f"ALTER TABLE {quote(table_name)} "
            f"ADD COLUMN {quote(column_name)} {db_type} DEFAULT '' NOT NULL"
        )
        existing_columns.add(column_name)


class Migration(migrations.Migration):
    dependencies = [("coremovieshub", "0020_telegram_distribution_scope_help_text")]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    ensure_telegram_channel_link_columns,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="telegramchannel",
                    name="public_username",
                    field=models.CharField(
                        blank=True,
                        default="",
                        help_text="Public Telegram channel username without @. Synced from Telegram when the bot receives channel updates.",
                        max_length=64,
                    ),
                ),
                migrations.AddField(
                    model_name="telegramchannel",
                    name="invite_link",
                    field=models.URLField(
                        blank=True,
                        default="",
                        help_text="Optional current Telegram invite link for private channels. Keep it updated if Telegram revokes it.",
                    ),
                ),
            ],
        ),
    ]

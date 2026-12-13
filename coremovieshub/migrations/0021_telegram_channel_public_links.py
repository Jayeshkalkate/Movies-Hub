from django.db import migrations, models


def add_missing_telegram_channel_columns(apps, schema_editor):
    """Add TelegramChannel link columns only when they are absent.

    Some deployed databases already contain public_username even though
    migration 0021 is not recorded as applied. Inspect the live table first
    so applying this migration does not fail with DuplicateColumn.
    """
    TelegramChannel = apps.get_model("coremovieshub", "TelegramChannel")
    table_name = TelegramChannel._meta.db_table

    with schema_editor.connection.cursor() as cursor:
        existing_columns = {
            column.name
            for column in schema_editor.connection.introspection.get_table_description(
                cursor, table_name
            )
        }

    fields_to_ensure = (
        (
            "public_username",
            models.CharField(
                blank=True,
                default="",
                help_text=(
                    "Public Telegram channel username without @. Synced from Telegram "
                    "when the bot receives channel updates."
                ),
                max_length=64,
            ),
        ),
        (
            "invite_link",
            models.URLField(
                blank=True,
                default="",
                help_text=(
                    "Optional current Telegram invite link for private channels. "
                    "Keep it updated if Telegram revokes it."
                ),
            ),
        ),
    )

    for field_name, field in fields_to_ensure:
        if field_name in existing_columns:
            continue

        # Bind the field to the historical model so the backend schema editor
        # can generate the correct database column definition.
        field.set_attributes_from_name(field_name)
        field.model = TelegramChannel
        schema_editor.add_field(TelegramChannel, field)


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0020_telegram_distribution_scope_help_text"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                # Deliberately has no reverse operation: a column may have
                # existed before this migration, so deleting it on rollback
                # could destroy pre-existing data.
                migrations.RunPython(add_missing_telegram_channel_columns),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="telegramchannel",
                    name="public_username",
                    field=models.CharField(
                        blank=True,
                        default="",
                        help_text=(
                            "Public Telegram channel username without @. Synced from Telegram "
                            "when the bot receives channel updates."
                        ),
                        max_length=64,
                    ),
                ),
                migrations.AddField(
                    model_name="telegramchannel",
                    name="invite_link",
                    field=models.URLField(
                        blank=True,
                        default="",
                        help_text=(
                            "Optional current Telegram invite link for private channels. "
                            "Keep it updated if Telegram revokes it."
                        ),
                    ),
                ),
            ],
        ),
    ]

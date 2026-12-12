from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0020_telegram_distribution_scope_help_text"),
    ]

    operations = [
        migrations.AddField(
            model_name="telegramchannel",
            name="public_username",
            field=models.CharField(
                blank=True,
                db_index=True,
                default="",
                help_text=(
                    "Public Telegram channel username without @. It is populated automatically "
                    "from channel posts or by the sync_telegram_channel_links command."
                ),
                max_length=32,
            ),
        ),
    ]

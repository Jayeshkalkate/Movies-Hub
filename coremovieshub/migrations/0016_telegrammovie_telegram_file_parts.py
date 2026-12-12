from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0015_content_requests"),
    ]

    operations = [
        migrations.AddField(
            model_name="telegrammovie",
            name="telegram_file_parts",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text=(
                    "Ordered Telegram Bot API file IDs for this title. Use every part ID "
                    "in binary-split order to reassemble a large source file. Empty means "
                    "use telegram_file_id only."
                ),
            ),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="download_filename",
            field=models.CharField(
                blank=True, default="", max_length=255,
                help_text="Optional output filename including its extension, e.g. Film.mkv.",
            ),
        ),
    ]

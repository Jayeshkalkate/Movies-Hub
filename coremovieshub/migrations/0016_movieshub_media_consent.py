from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0015_content_requests"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="customuser",
            name="content_access_consent",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="customuser",
            name="content_access_consent_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="customuser",
            name="content_access_consent_version",
            field=models.CharField(blank=True, default="", max_length=32),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="content_file",
            field=models.FileField(
                blank=True,
                help_text="A media file MoviesHub is authorized to host and deliver directly to users.",
                null=True,
                upload_to="licensed_content/%Y/%m/",
            ),
        ),
        migrations.AlterField(
            model_name="telegrammovie",
            name="channel",
            field=models.ForeignKey(
                blank=True,
                help_text="Optional Telegram source. MoviesHub-hosted files do not need a Telegram channel.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="movies",
                to="coremovieshub.telegramchannel",
            ),
        ),
    ]

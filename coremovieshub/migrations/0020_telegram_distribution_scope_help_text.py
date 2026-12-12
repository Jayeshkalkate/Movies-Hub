from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0019_download_rights_review_audit"),
    ]

    operations = [
        migrations.AlterField(
            model_name="telegrammovie",
            name="download_authorized",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "Enable Telegram channel handoff only after verifying that MoviesHub "
                    "has the legal right to distribute this file. Telegram availability is not proof of rights."
                ),
            ),
        ),
        migrations.AlterField(
            model_name="telegrammovie",
            name="download_rights_basis",
            field=models.CharField(
                blank=True,
                choices=[
                    ("licensed", "Licensed distribution rights"),
                    ("permission", "Written permission granted"),
                    ("public_domain", "Public-domain content"),
                    ("original", "Owned or produced by MoviesHub"),
                ],
                default="",
                help_text="Document the legal basis for Telegram channel distribution. Required before the Telegram handoff is enabled.",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="telegrammovie",
            name="download_rights_scope",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Exact permission scope, including whether Telegram channel distribution is allowed and any territory or format restrictions.",
                max_length=300,
            ),
        ),
    ]

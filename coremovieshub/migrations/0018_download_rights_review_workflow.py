from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def disable_legacy_download_approvals(apps, schema_editor):
    """Require each existing title to pass the new, evidence-backed review."""
    TelegramMovie = apps.get_model("coremovieshub", "TelegramMovie")
    TelegramMovie.objects.all().update(download_authorized=False, download_rights_status="not_reviewed")


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0017_download_rights_and_personal_library"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="telegrammovie",
            name="download_rights_status",
            field=models.CharField(
                choices=[
                    ("not_reviewed", "Not reviewed"),
                    ("pending", "Pending evidence / review"),
                    ("approved", "Approved"),
                    ("rejected", "Rejected"),
                ],
                db_index=True,
                default="not_reviewed",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="download_rights_scope",
            field=models.CharField(blank=True, default="", help_text="Exact permission scope, for example worldwide website downloads or India-only downloads.", max_length=300),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="download_rights_valid_until",
            field=models.DateField(blank=True, help_text="Leave blank only when the permission has no stated expiry.", null=True),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="download_rights_review_notes",
            field=models.TextField(blank=True, default="", help_text="Internal reviewer notes. Do not place confidential contract text here unless storage access is restricted."),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="download_rights_reviewed_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="movie_rights_reviews", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="download_rights_reviewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="telegrammovie",
            name="download_rights_reference",
            field=models.URLField(
                blank=True,
                default="",
                help_text="Internal reference to the licence, permission record or public-domain evidence. Keep private evidence behind appropriate access controls.",
            ),
        ),
        migrations.RunPython(disable_legacy_download_approvals, migrations.RunPython.noop),
    ]

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0018_download_rights_review_workflow"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DownloadRightsReviewAudit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("movie_title", models.CharField(max_length=255)),
                ("decision", models.CharField(max_length=20)),
                ("rights_basis", models.CharField(blank=True, default="", max_length=20)),
                ("evidence_reference", models.URLField(blank=True, default="")),
                ("distribution_scope", models.CharField(blank=True, default="", max_length=300)),
                ("valid_until", models.DateField(blank=True, null=True)),
                ("reviewer_notes", models.TextField(blank=True, default="")),
                ("reviewed_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("movie", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="download_rights_audit_events", to="coremovieshub.telegrammovie")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="download_rights_audit_events", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-reviewed_at", "-pk"],
            },
        ),
        migrations.AddIndex(
            model_name="downloadrightsreviewaudit",
            index=models.Index(fields=["reviewed_at"], name="rights_audit_reviewed_idx"),
        ),
        migrations.AddIndex(
            model_name="downloadrightsreviewaudit",
            index=models.Index(fields=["movie", "reviewed_at"], name="rights_audit_movie_review_idx"),
        ),
    ]

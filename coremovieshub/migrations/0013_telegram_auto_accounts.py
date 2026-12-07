from django.db import migrations, models
from django.db.models import Count


def deduplicate_telegram_ids(apps, schema_editor):
    """Keep the oldest linked account if legacy data contains duplicate IDs."""
    Verification = apps.get_model("coremovieshub", "MembershipVerification")
    duplicate_ids = (
        Verification.objects.exclude(telegram_id__isnull=True)
        .exclude(telegram_id="")
        .values("telegram_id")
        .annotate(total=Count("pk"))
        .filter(total__gt=1)
    )
    for item in duplicate_ids.iterator():
        records = list(
            Verification.objects.filter(
                telegram_id=item["telegram_id"]
            ).order_by("created_at", "pk")
        )
        for duplicate in records[1:]:
            duplicate.telegram_id = None
            duplicate.telegram_username = None
            duplicate.telegram_language_code = ""
            duplicate.membership_status = False
            duplicate.verified_at = None
            duplicate.save(update_fields=[
                "telegram_id", "telegram_username", "telegram_language_code",
                "membership_status", "verified_at",
            ])


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0012_telegram_webhook_queue"),
    ]

    operations = [
        migrations.AddField(
            model_name="membershipverification",
            name="telegram_language_code",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Language code exposed by Telegram, when available.",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="membershipverification",
            name="account_created_from_telegram",
            field=models.BooleanField(
                default=False,
                help_text="True when this MoviesHub account was created from a channel join event.",
            ),
        ),
        migrations.RunPython(deduplicate_telegram_ids, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="membershipverification",
            constraint=models.UniqueConstraint(
                condition=models.Q(telegram_id__isnull=False) & ~models.Q(telegram_id=""),
                fields=("telegram_id",),
                name="unique_telegram_membership_id",
            ),
        ),
    ]

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0013_telegram_auto_accounts"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="membershipverification",
            name="account_created_from_telegram",
            field=models.BooleanField(
                default=False,
                help_text="True when this MoviesHub account was created after Telegram channel membership was confirmed.",
            ),
        ),
        migrations.AddField(
            model_name="membershipverification",
            name="admin_paused",
            field=models.BooleanField(
                default=False,
                help_text="Staff can pause MoviesHub access without changing Telegram membership.",
            ),
        ),
        migrations.AddField(
            model_name="membershipverification",
            name="admin_note",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="membershipverification",
            name="admin_paused_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="membershipverification",
            name="admin_paused_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="paused_telegram_accounts",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="membershipverification",
            name="was_active_before_admin_pause",
            field=models.BooleanField(default=True),
        ),
        migrations.CreateModel(
            name="UserActivityEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[
                    ("account_created", "Account created"),
                    ("channel_joined", "Joined Telegram channel"),
                    ("channel_left", "Left Telegram channel"),
                    ("channel_removed", "Removed from Telegram channel"),
                    ("telegram_login", "Signed in with Telegram"),
                    ("login", "Signed in"),
                    ("logout", "Signed out"),
                    ("profile_updated", "Profile updated"),
                    ("movie_viewed", "Viewed movie"),
                    ("trailer_played", "Played trailer"),
                    ("movie_download", "Requested movie download"),
                    ("watchlist_added", "Added to watchlist"),
                    ("watchlist_removed", "Removed from watchlist"),
                    ("movie_rated", "Rated movie"),
                    ("searched", "Searched movie library"),
                    ("admin_added", "Added by staff"),
                    ("admin_paused", "Access paused by staff"),
                    ("admin_resumed", "Access resumed by staff"),
                    ("admin_note_updated", "Staff note updated"),
                    ("admin_deleted", "Account deleted by staff"),
                ], db_index=True, max_length=32)),
                ("summary", models.CharField(max_length=255)),
                ("target_username", models.CharField(blank=True, default="", max_length=150)),
                ("target_telegram_id", models.CharField(blank=True, default="", max_length=50)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="user_management_actions", to=settings.AUTH_USER_MODEL)),
                ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="activity_events", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["user", "-created_at"], name="user_activity_user_date_idx"),
                    models.Index(fields=["event_type", "-created_at"], name="user_activity_type_date_idx"),
                ],
            },
        ),
    ]

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import coremovieshub.models


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0014_user_management_and_activity"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="useractivityevent",
            name="event_type",
            field=models.CharField(choices=[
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
                ("content_requested", "Requested content"),
                ("content_request_updated", "Content request updated"),
                ("content_request_published", "Requested content published"),
                ("admin_added", "Added by staff"),
                ("admin_paused", "Access paused by staff"),
                ("admin_resumed", "Access resumed by staff"),
                ("admin_note_updated", "Staff note updated"),
                ("admin_deleted", "Account deleted by staff"),
            ], db_index=True, max_length=32),
        ),
        migrations.CreateModel(
            name="ContentRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("content_type", models.CharField(choices=[("movie", "Movie"), ("series", "Series / TV show"), ("anime", "Anime"), ("documentary", "Documentary"), ("other", "Other")], default="movie", max_length=20)),
                ("release_year", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("language", models.CharField(blank=True, default="", max_length=60)),
                ("preferred_quality", models.CharField(blank=True, default="", max_length=30)),
                ("reference_url", models.URLField(blank=True, default="", max_length=500)),
                ("details", models.TextField(blank=True, default="", max_length=1500)),
                ("status", models.CharField(choices=[("new", "New"), ("reviewing", "Reviewing"), ("searching", "Finding the content"), ("published", "Published on MoviesHub"), ("unavailable", "Not available"), ("closed", "Closed")], db_index=True, default="new", max_length=20)),
                ("staff_note", models.TextField(blank=True, default="")),
                ("submitted_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("due_at", models.DateTimeField(db_index=True, default=coremovieshub.models.content_request_due_at)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("requester_notified_at", models.DateTimeField(blank=True, null=True)),
                ("notification_channels", models.JSONField(blank=True, default=list)),
                ("notification_error", models.TextField(blank=True, default="")),
                ("published_movie", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="fulfilled_content_requests", to="coremovieshub.telegrammovie")),
                ("requester", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="content_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-submitted_at", "-id"]},
        ),
        migrations.AddIndex(
            model_name="contentrequest",
            index=models.Index(fields=["status", "due_at"], name="cr_status_due_idx"),
        ),
        migrations.AddIndex(
            model_name="contentrequest",
            index=models.Index(fields=["requester", "-submitted_at"], name="cr_user_date_idx"),
        ),
    ]

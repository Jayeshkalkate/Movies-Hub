from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0016_telegrammovie_telegram_file_parts"),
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
                ("library_status_updated", "Updated personal library status"),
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
        migrations.AddField(
            model_name="telegrammovie",
            name="download_authorized",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "Enable direct website downloads only after verifying that MoviesHub "
                    "has the legal right to distribute this file. Telegram availability is not proof of rights."
                ),
            ),
        ),
        migrations.AddField(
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
                help_text="Document the legal basis for direct distribution. Required for website downloads.",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="telegrammovie",
            name="download_rights_reference",
            field=models.URLField(
                blank=True,
                default="",
                help_text="Optional URL to the licence, permission record or public-domain source.",
            ),
        ),
        migrations.CreateModel(
            name="PersonalLibraryEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[
                    ("watching", "Currently Watching"),
                    ("watched", "Watched"),
                    ("favorite", "Favorites"),
                    ("not_interested", "Not Interested"),
                ], max_length=20)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("movie", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="library_entries", to="coremovieshub.telegrammovie")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="library_entries", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-updated_at", "-id"],
            },
        ),
        migrations.AddConstraint(
            model_name="personallibraryentry",
            constraint=models.UniqueConstraint(fields=("user", "movie"), name="unique_personal_library_entry"),
        ),
        migrations.AddIndex(
            model_name="personallibraryentry",
            index=models.Index(fields=["user", "status", "updated_at"], name="pl_user_status_upd_idx"),
        ),
    ]

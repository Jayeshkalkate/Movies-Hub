import django.core.validators
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("coremovieshub", "0009_telegrammovie_trailer_url_tmdbmovie_trailer_key_and_more"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.CreateModel(
            name="MovieRating",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="movie_ratings", to="coremovieshub.customuser")),
                ("movie", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="user_ratings", to="coremovieshub.telegrammovie")),
                ("score", models.PositiveSmallIntegerField(validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(10),
                ])),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "indexes": [models.Index(fields=["movie", "score"], name="coremoviesh_movie__0a6c7e_idx")],
                "constraints": [
                    models.UniqueConstraint(fields=("user", "movie"), name="unique_user_movie_rating"),
                    models.CheckConstraint(condition=models.Q(("score__gte", 1), ("score__lte", 10)), name="movie_rating_score_1_10"),
                ],
            },
        ),
        migrations.CreateModel(
            name="TelegramDigestSubscription",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("chat_id", models.BigIntegerField(unique=True)),
                ("username", models.CharField(blank=True, default="", max_length=255)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "indexes": [models.Index(fields=["is_active", "updated_at"], name="coremoviesh_is_acti_0e771d_idx")],
            },
        ),
    ]

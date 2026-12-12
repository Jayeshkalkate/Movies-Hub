from django.test import TestCase

from coremovieshub.models import Category, TelegramChannel, TelegramMovie
from coremovieshub.services.featured import (
    get_homepage_featured_movies,
    update_featured_movies,
)


class AutomaticFeaturedMoviesTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Featured test")
        self.channel = TelegramChannel.objects.create(
            name="Featured test channel",
            chat_id="-1009876543210",
            category=category,
        )

    def create_movie(self, title, *, views=0, rating=None, status="completed", featured=False):
        return TelegramMovie.objects.create(
            title=title,
            channel=self.channel,
            views=views,
            rating=rating,
            status=status,
            is_featured=featured,
        )

    def test_homepage_picks_titles_without_manual_feature_flags(self):
        low = self.create_movie("Low engagement", views=2, rating=6.0)
        high = self.create_movie("High engagement", views=500, rating=8.5)
        upcoming = self.create_movie("Upcoming", views=9999, rating=9.9, status="upcoming")

        featured = get_homepage_featured_movies(limit=2)

        self.assertEqual([movie.pk for movie in featured], [high.pk, low.pk])
        self.assertNotIn(upcoming, featured)

    def test_feature_flags_are_refreshed_automatically_by_service(self):
        first = self.create_movie("Most popular", views=100)
        second = self.create_movie("Second most popular", views=50)
        stale = self.create_movie("Stale manual pick", views=1, featured=True)

        selected = update_featured_movies(limit=2)

        first.refresh_from_db()
        second.refresh_from_db()
        stale.refresh_from_db()
        self.assertEqual([movie.pk for movie in selected], [first.pk, second.pk])
        self.assertTrue(first.is_featured)
        self.assertTrue(second.is_featured)
        self.assertFalse(stale.is_featured)

    def test_new_movie_save_schedules_automatic_feature_refresh(self):
        with self.captureOnCommitCallbacks(execute=True):
            movie = self.create_movie("New arrival", views=10)

        movie.refresh_from_db()
        self.assertTrue(movie.is_featured)

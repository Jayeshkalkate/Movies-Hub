from unittest.mock import patch

from django.db import ProgrammingError, connection
from django.test import SimpleTestCase, TestCase

from coremovieshub.models import MovieRating, TelegramDigestSubscription
from coremovieshub.views.movies import _load_movie_rating_context


class MovieRatingFallbackTests(SimpleTestCase):
    @patch("coremovieshub.views.movies.MovieRating.objects.filter")
    def test_missing_rating_table_does_not_break_movie_detail_context(self, filter_mock):
        filter_mock.return_value.aggregate.side_effect = ProgrammingError(
            'relation "coremovieshub_movierating" does not exist'
        )
        summary, user_rating = _load_movie_rating_context(object(), None)
        self.assertIsNone(summary["average"])
        self.assertEqual(summary["count"], 0)
        self.assertIsNone(user_rating)


class DiscoverySchemaMigrationTests(TestCase):
    def test_rating_and_digest_tables_exist_after_migrations(self):
        tables = set(connection.introspection.table_names())
        self.assertIn(MovieRating._meta.db_table, tables)
        self.assertIn(TelegramDigestSubscription._meta.db_table, tables)

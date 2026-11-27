from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from coremovieshub.services.where_to_watch import get_watch_options


class WhereToWatchTests(SimpleTestCase):
    @override_settings(WATCH_PROVIDER_REGION="IN", TMDB_API_KEY="", TMDB_BASE_URL="https://api.themoviedb.org/3")
    def test_missing_tmdb_id_or_key_returns_justwatch_search_without_claiming_providers(self):
        movie = SimpleNamespace(title="Sample Film", tmdb_id=None, content_type="movie")
        result = get_watch_options(movie)

        self.assertFalse(result["has_provider_data"])
        self.assertEqual(result["offers"], [])
        self.assertEqual(
            result["justwatch_url"],
            "https://www.justwatch.com/in/search?q=Sample%20Film",
        )

    @override_settings(WATCH_PROVIDER_REGION="IN", TMDB_API_KEY="test-key", TMDB_BASE_URL="https://api.themoviedb.org/3")
    @patch("coremovieshub.services.where_to_watch.cache.get", return_value=None)
    @patch("coremovieshub.services.where_to_watch.cache.set")
    @patch("coremovieshub.services.where_to_watch.requests.get")
    def test_tmdb_provider_data_is_grouped_by_offer_type(self, request_get, _cache_set, _cache_get):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "results": {
                "IN": {
                    "flatrate": [
                        {"provider_name": "Example Stream"},
                        {"provider_name": "Example Stream"},
                    ],
                    "rent": [{"provider_name": "Example Rental"}],
                    "link": "https://www.justwatch.com/in/movie/sample-film",
                }
            }
        }
        request_get.return_value = response
        movie = SimpleNamespace(title="Sample Film", tmdb_id=42, content_type="movie")

        result = get_watch_options(movie)

        self.assertTrue(result["has_provider_data"])
        self.assertEqual(
            result["offers"],
            [
                {"label": "Stream", "providers": ["Example Stream"]},
                {"label": "Rent", "providers": ["Example Rental"]},
            ],
        )
        self.assertEqual(
            result["justwatch_url"],
            "https://www.justwatch.com/in/movie/sample-film",
        )
        request_get.assert_called_once()

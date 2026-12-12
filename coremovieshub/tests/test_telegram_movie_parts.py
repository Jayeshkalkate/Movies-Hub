from django.test import SimpleTestCase, override_settings

from coremovieshub.models import TelegramMovie


class TelegramMovieDownloadPartsTests(SimpleTestCase):
    def test_legacy_primary_file_id_is_used_when_parts_are_empty(self):
        movie = TelegramMovie(telegram_file_id="primary-file-id", telegram_file_parts=[])
        self.assertEqual(movie.get_telegram_download_file_ids(), ["primary-file-id"])

    def test_ordered_parts_are_returned_without_reordering(self):
        movie = TelegramMovie(
            telegram_file_id="part-01",
            telegram_file_parts=["part-01", "part-02", "part-03"],
        )
        self.assertEqual(
            movie.get_telegram_download_file_ids(),
            ["part-01", "part-02", "part-03"],
        )

    def test_duplicate_parts_are_deduplicated_preserving_first_occurrence(self):
        movie = TelegramMovie(
            telegram_file_id="part-01",
            telegram_file_parts=["part-01", "part-02", "part-01"],
        )
        self.assertEqual(
            movie.get_telegram_download_file_ids(),
            ["part-01", "part-02"],
        )

    @override_settings(TELEGRAM_LOCAL_API_ENABLED=True, TELEGRAM_DOWNLOAD_GATEWAY_ENABLED=True)
    def test_local_gateway_allows_multipart_download_without_a_size_limit(self):
        movie = TelegramMovie(
            telegram_file_id="part-01",
            telegram_file_parts=["part-01", "part-02", "part-03"],
            download_authorized=True,
            download_rights_basis="permission",
        )
        self.assertTrue(movie.can_download_from_website)

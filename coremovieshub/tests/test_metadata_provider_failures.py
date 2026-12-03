from django.test import SimpleTestCase

from metadata import manager as manager_module
from metadata.manager import Manager, MetadataProvidersUnavailable


class _Fake:
    """Provider client stand-in that either answers or raises."""

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = 0

    def _answer(self):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result

    # TMDb
    def get_best_movie(self, **kwargs):
        return self._answer()

    def get_best_tv(self, **kwargs):
        return self._answer()

    # TVMaze
    def search_show(self, title):
        return self._answer()

    # AniList / Jikan
    def search_anime(self, *args, **kwargs):
        return self._answer()


class _ConnectionDown(Exception):
    pass


def _build_manager(tmdb=None, tvmaze=None, anilist=None, jikan=None):
    return Manager(
        tmdb_client=tmdb or _Fake(),
        tvmaze_client=tvmaze or _Fake(),
        anilist_client=anilist or _Fake(result={"data": {"Page": {"media": []}}}),
        jikan_client=jikan or _Fake(result={"data": []}),
        find_by_title_fn=lambda **kwargs: None,
        find_by_external_id_fn=None,
        save_metadata_fn=lambda *a, **k: None,
    )


class ProviderFailureSemanticsTests(SimpleTestCase):
    CAPTION = "Panchayat S05E08 1080p WEB-DL Hindi DDP 5.1 File Name: Panchayat Audio: Hindi"

    def setUp(self):
        manager_module._provider_down_until.clear()

    def test_jikan_outage_after_primary_no_match_is_not_retried(self):
        """TMDb answered "no match"; a dead anime fallback must not fail the update."""
        jikan = _Fake(error=_ConnectionDown("network unreachable"))
        manager = _build_manager(jikan=jikan)
        self.assertIsNone(manager._sync_process(self.CAPTION))
        self.assertEqual(jikan.calls, 1)

    def test_primary_provider_outage_still_requests_a_retry(self):
        tmdb = _Fake(error=_ConnectionDown("tmdb down"))
        manager = _build_manager(tmdb=tmdb)
        with self.assertRaises(MetadataProvidersUnavailable):
            manager._sync_process(self.CAPTION)

    def test_all_providers_down_requests_a_retry(self):
        down = _ConnectionDown("down")
        manager = _build_manager(
            tmdb=_Fake(error=down),
            tvmaze=_Fake(error=down),
            anilist=_Fake(error=down),
            jikan=_Fake(error=down),
        )
        with self.assertRaises(MetadataProvidersUnavailable):
            manager._sync_process(self.CAPTION)

    def test_failed_provider_is_skipped_during_cooldown(self):
        jikan = _Fake(error=_ConnectionDown("network unreachable"))
        manager = _build_manager(jikan=jikan)
        manager._sync_process(self.CAPTION)
        manager._sync_process(self.CAPTION)
        self.assertEqual(jikan.calls, 1)

    def test_cooldown_expires(self):
        jikan = _Fake(error=_ConnectionDown("network unreachable"))
        manager = _build_manager(jikan=jikan)
        manager._sync_process(self.CAPTION)
        manager_module._provider_down_until["jikan"] = 0.0
        manager._sync_process(self.CAPTION)
        self.assertEqual(jikan.calls, 2)

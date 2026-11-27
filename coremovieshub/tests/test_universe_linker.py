from django.test import TestCase

from coremovieshub.models import (
    Category, CinematicUniverse, TelegramChannel, TelegramMovie,
    UniverseMembership,
)
from coremovieshub.services.universe_linker import (
    auto_link_movie, find_best_match,
)


class UniverseLinkerTests(TestCase):
    def test_finds_year_confirmed_kgf_match(self):
        match = find_best_match("K.G.F Chapter 1 Hindi 1080p", 2018)
        self.assertIsNotNone(match)
        self.assertEqual(match.title, "KGF: Chapter 1")
        self.assertTrue(match.year_ok)
        self.assertEqual(match.year, 2018)

    def test_rejects_wrong_release_year_for_year_sensitive_match(self):
        match = find_best_match("War", 2013)
        self.assertIsNone(match)

    def test_auto_link_creates_universe_membership(self):
        category = Category.objects.create(name="Action")
        channel = TelegramChannel.objects.create(
            name="Action Channel",
            chat_id="-100123450001",
            category=category,
        )
        movie = TelegramMovie.objects.create(
            title="KGF Chapter 1",
            year=2018,
            channel=channel,
        )

        first_membership = auto_link_movie(movie)

        self.assertIsNotNone(first_membership)
        self.assertTrue(
            UniverseMembership.objects.filter(
                movie=movie,
                title="KGF: Chapter 1",
                year=2018,
            ).exists()
        )
        self.assertTrue(
            CinematicUniverse.objects.filter(
                memberships__movie=movie
            ).exists()
        )

    def test_unrelated_title_does_not_create_a_link(self):
        category = Category.objects.create(name="Drama")
        channel = TelegramChannel.objects.create(
            name="Drama Channel",
            chat_id="-100123450002",
            category=category,
        )
        movie = TelegramMovie.objects.create(
            title="A completely unrelated film",
            year=2024,
            channel=channel,
        )

        self.assertIsNone(auto_link_movie(movie))
        self.assertFalse(UniverseMembership.objects.filter(movie=movie).exists())

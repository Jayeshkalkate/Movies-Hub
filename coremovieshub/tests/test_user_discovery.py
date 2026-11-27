from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from coremovieshub.models import Category, MovieRating, TelegramChannel, TelegramMovie, WatchList
from coremovieshub.services.personalized_recommendations import get_personalized_recommendations


class UserDiscoveryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="discovery-user", password="test-password-123"
        )
        self.category = Category.objects.create(name="Action")
        self.channel = TelegramChannel.objects.create(
            name="Discovery Channel",
            chat_id="-100123450099",
            category=self.category,
        )
        self.seed = TelegramMovie.objects.create(
            title="Favourite Action Film",
            year=2020,
            genres="Action, Sci-Fi",
            language="Hindi",
            channel=self.channel,
        )
        self.similar = TelegramMovie.objects.create(
            title="Similar Action Film",
            year=2022,
            genres="Action, Sci-Fi",
            language="Hindi",
            channel=self.channel,
        )
        self.different = TelegramMovie.objects.create(
            title="Different Drama",
            year=2021,
            genres="Drama, Romance",
            language="Spanish",
            channel=self.channel,
        )

    def test_user_can_rate_and_update_a_movie(self):
        self.client.force_login(self.user)
        url = reverse("rate_movie", args=[self.seed.pk])

        response = self.client.post(url, {"score": "9"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            MovieRating.objects.get(user=self.user, movie=self.seed).score, 9
        )

        self.client.post(url, {"score": "7"})
        self.assertEqual(
            MovieRating.objects.get(user=self.user, movie=self.seed).score, 7
        )
        self.assertEqual(
            MovieRating.objects.filter(user=self.user, movie=self.seed).count(), 1
        )

    def test_recommendations_use_genres_from_watchlist_and_ratings(self):
        WatchList.objects.create(user=self.user, movie=self.seed)
        MovieRating.objects.create(user=self.user, movie=self.seed, score=9)
        recs = get_personalized_recommendations(self.user, limit=5)
        self.assertGreater(len(recs), 0)
        self.assertEqual(recs[0].pk, self.similar.pk)
        self.assertNotIn(self.seed.pk, [movie.pk for movie in recs])

    def test_search_is_public_for_sceneseek_referrals(self):
        response = self.client.get(reverse("search_movies"))
        self.assertEqual(response.status_code, 200)

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import CinematicUniverse, TelegramMovie


class StaticViewSitemap(Sitemap):
    priority = 0.6
    changefreq = "weekly"

    def items(self):
        return ["home", "about", "contact", "multiverse_list"]

    def location(self, item):
        return reverse(item)


class MovieSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return TelegramMovie.objects.all().order_by("-updated_at")

    def location(self, item):
        return reverse("movie_detail", args=[item.pk])

    def lastmod(self, item):
        return item.updated_at


class UniverseSitemap(Sitemap):
    changefreq = "monthly"
    priority = 0.7

    def items(self):
        return CinematicUniverse.objects.all()

    def location(self, item):
        return reverse("multiverse_detail", kwargs={"slug": item.slug})

    def lastmod(self, item):
        return item.created_at

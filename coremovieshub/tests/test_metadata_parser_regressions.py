from django.test import SimpleTestCase

from coremovieshub.utils.movie_parser import parse_movie
from metadata.detector import ContentType, detect
from metadata.extractor import extract


class MetadataParserRegressionTests(SimpleTestCase):
    def test_repeated_title_and_promotional_tail_are_removed(self):
        caption = (
            "Mushoku Tensei: Jobless Reincarnation Jap "
            "Mushoku Tensei Jobless Reincarnation Jap Uncensored "
            "Shiv Tw4all Files by"
        )
        parsed = parse_movie(caption)
        self.assertEqual(parsed["title"], "Mushoku Tensei: Jobless Reincarnation")

    def test_year_and_season_after_year_are_preserved(self):
        parsed = parse_movie(
            "Mushoku Tensei: Jobless Reincarnation (2021) Season 2 | Hindi | 1080p"
        )
        self.assertEqual(parsed["year"], 2021)
        self.assertEqual(parsed["season"], 2)
        self.assertEqual(parsed["quality"], "1080p")
        self.assertIn("hindi", parsed["languages"])

    def test_known_anime_phrase_detected_with_subtitle(self):
        content = extract("Mushoku Tensei: Jobless Reincarnation")
        self.assertEqual(detect(content), ContentType.ANIME)

    def test_ordinary_movie_is_not_misclassified_as_korean_drama(self):
        parsed = parse_movie("Guardians of the Galaxy 2014 720p BluRay x264 AAC")
        self.assertEqual(parsed["title"], "Guardians of the Galaxy")
        self.assertFalse(parsed["is_korean_drama"])

    def test_ordinary_tv_series_is_not_misclassified_as_anime(self):
        content = extract("Breaking Bad 2008 Season 2 1080p WEB-DL")
        self.assertEqual(detect(content), ContentType.TV)

    def test_bracketed_quality_and_language_abbreviations_are_preserved(self):
        parsed = parse_movie("Inception (2010) [1080p] [ENG,FRE]")
        self.assertEqual(parsed["title"], "Inception")
        self.assertEqual(parsed["year"], 2010)
        self.assertEqual(parsed["quality"], "1080p")
        self.assertIn("english", parsed["languages"])
        self.assertIn("french", parsed["languages"])
    def test_long_caption_with_many_release_tags_is_bounded_and_clean(self):
        caption = (
            "Mushoku Tensei: Jobless Reincarnation "
            "Mushoku Tensei Jobless Reincarnation "
            + "1080p WEB-DL x265 Hindi AAC " * 120
            + "Files by ChannelName"
        )
        parsed = parse_movie(caption)
        self.assertEqual(parsed["title"], "Mushoku Tensei: Jobless Reincarnation")


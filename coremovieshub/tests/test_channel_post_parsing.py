from django.test import SimpleTestCase

from coremovieshub.bot.handlers import clean_post_text, fallback_metadata
from metadata.extractor import extract


class ChannelPostParsingTests(SimpleTestCase):
    def test_promo_lines_and_markdown_removed(self):
        text = (
            "**Singh Is Kinng 2008 NF WebRip Hindi 1080p x264**\n\n"
            "**JOIN 💎 @OTSeries**\n\n**POWERED BY ❤️ @M2LINKS**\n\n"
            "**Files By : @Ipapkornbot1bot**"
        )
        self.assertEqual(clean_post_text(text), "Singh Is Kinng 2008 NF WebRip Hindi 1080p x264")

    def test_title_stops_at_year(self):
        cases = {
            "Tom Dick and Harry 2006 Hindi 720p DvDRip x264 AC3 5 1 ESub LKF mkv": "Tom Dick and Harry",
            "Boyz 2 2018 720p 10bit AMZN WEBRip x265 HEVC Marathi AAC 5 1 ESub": "Boyz 2",
            "Blind Game 2026 1080p WEB DL DS4K HINDI x264 AAC 5 1 ESub": "Blind Game",
            "40 Days and 40 Nights 2002 1080p BluRay HIN ENG x264 AAC 5 1 ESub": "40 Days and 40 Nights",
        }
        for text, title in cases.items():
            parsed = extract(text)
            self.assertEqual(parsed.title, title)
            self.assertIsNone(parsed.season)

    def test_series_keeps_season(self):
        parsed = extract("Breaking Bad 2008 Season 2 1080p WEB-DL")
        self.assertEqual(parsed.season, 2)

    def test_fallback_metadata_without_catalogue_match(self):
        meta = fallback_metadata("Pratap 2026 1080p HDTC Hindi Clean x264 Ag", "", None)
        self.assertEqual(meta["title"], "Pratap")
        self.assertEqual(meta["year"], 2026)

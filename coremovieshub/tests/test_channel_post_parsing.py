from django.test import SimpleTestCase

from coremovieshub.bot.handlers import clean_post_text, fallback_metadata
from metadata.extractor import extract
from metadata.detector import ContentType, detect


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

    def test_year_before_season_marker_does_not_erase_season(self):
        parsed = extract("Panchayat 2020 S01 COMBINED 720p AMZN WEB-DL Hindi")
        self.assertEqual(parsed.title, "Panchayat")
        self.assertEqual(parsed.season, 1)
        self.assertEqual(detect(parsed), ContentType.TV)

    def test_filename_label_is_not_part_of_catalogue_title(self):
        parsed = extract(
            "File name:- Mr and Mrs Khiladi 1997 720p x264 HDRip Hindi mkv\n"
            "Audio: Hindi"
        )
        self.assertEqual(parsed.title, "Mr and Mrs Khiladi")
        self.assertEqual(parsed.year, 1997)

    def test_mynoghra_is_detected_as_anime(self):
        parsed = extract(
            "Apocalypse Bringer Mynoghra World Conquest Starts with the "
            "Civilization of Ruin S01 E01 E07 COMBINED 1080p Japanese"
        )
        self.assertEqual(parsed.season, 1)
        self.assertEqual(parsed.episode, 1)
        self.assertEqual(detect(parsed), ContentType.ANIME)

    def test_fallback_metadata_without_catalogue_match(self):
        meta = fallback_metadata("Pratap 2026 1080p HDTC Hindi Clean x264 Ag", "", None)
        self.assertEqual(meta["title"], "Pratap")
        self.assertEqual(meta["year"], 2026)

    def test_fallback_keeps_tv_season_and_type(self):
        meta = fallback_metadata(
            "Panchayat 2020 S01 COMBINED 720p AMZN WEB-DL Hindi", "", None
        )
        self.assertEqual(meta["title"], "Panchayat")
        self.assertEqual(meta["content_type"], "series")
        self.assertEqual(meta["season"], 1)

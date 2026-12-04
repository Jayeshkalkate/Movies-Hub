# extractor.py
"""
Compatibility layer for movie metadata extraction.

This module provides a simple interface to the robust `movie_parser`
from `coremovieshub.utils`. It handles parsing of raw text (captions,
filenames) and returns structured metadata.

Public API:
    - ExtractedContent: dataclass holding title, year, season, episode,
                        quality, languages.
    - extract(text: str) -> ExtractedContent: main entry point.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

# Import the actual parser
try:
    from coremovieshub.utils.movie_parser import parse_movie
except ImportError:
    # Fallback: define a dummy parser that returns empty data
    def parse_movie(text: str) -> Dict[str, Any]:
        return {}

# ---------- Logging ----------
logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())


@dataclass
class ExtractedContent:
    """
    Structured metadata extracted from a text string.

    Attributes:
        title: The cleaned movie/show title.
        year: Release year (if found).
        season: Season number (if TV series).
        episode: Episode number (if TV series).
        quality: Video quality (e.g., "1080p").
        languages: List of detected language codes.
    """
    title: Optional[str] = None
    year: Optional[int] = None
    season: Optional[int] = None
    episode: Optional[int] = None
    quality: Optional[str] = None
    languages: List[str] = field(default_factory=list)



# ---------- Release-name helpers ----------
_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_QUALITY_RE = re.compile(r"(?i)\b(?:4k|2160p|1440p|1080p|720p|576p|480p|360p)\b")
_EXPLICIT_TV_RE = re.compile(
    # A season-only marker (S01) is just as important as S01E02.  Without it,
    # the "title before year" fallback below treated releases such as
    # "Panchayat 2020 S01 ..." as movies and discarded the season number.
    r"(?i)\bs\d{1,2}(?:\s*e\d{1,3})?\b|\bseason[\s\-_]*\d+|\bepisode[\s\-_]*\d+|\bep[\s\-_]*\d+\b"
)
_URL_RE = re.compile(r"(?i)https?://\S+|t\.me/\S+")
_MENTION_RE = re.compile(r"@\w+")
_NON_TITLE_RE = re.compile(r"[^\w\s&:'!?,\-]", re.UNICODE)


def _title_before_year(text: str) -> Optional[str]:
    """Return the title that precedes the release year, or None.

    Release names put the title first and the year right after it:
    ``Tom Dick and Harry 2006 Hindi 720p DvDRip x264 AC3 5 1 ESub``.
    Everything after the year is release noise (audio layout "5 1", groups,
    codecs...) which the generic parser sometimes leaves in the title and
    which then makes the TMDB search fail.
    """
    if not text:
        return None
    # Uploader bots commonly prepend a field label and put audio details on a
    # second line, e.g. "File name:- Mr and Mrs Khiladi 1997 ...\nAudio: Hindi".
    # Only the first meaningful line is release-name material.  Strip the
    # filename label before searching for the year so it cannot leak into the
    # catalogue query title.
    lines = [line.strip() for line in text.replace("\r", "\n").split("\n") if line.strip()]
    if not lines:
        return None
    cleaned = lines[0].replace("*", " ")
    cleaned = re.sub(
        r"(?i)^\s*(?:file\s*name|filename)\s*[:=\-]+\s*", "", cleaned
    )
    # Stop at inline uploader metadata appended after the actual title.
    field_label = re.search(
        r"(?i)\b(?:audio|subtitles?|size|quality|format|source|runtime|duration)\s*[:=]",
        cleaned,
    )
    if field_label:
        cleaned = cleaned[:field_label.start()]
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[._]+", " ", cleaned)
    cleaned = _MENTION_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned or _EXPLICIT_TV_RE.search(cleaned):
        return None

    quality = _QUALITY_RE.search(cleaned)
    limit = quality.start() if quality else len(cleaned)
    candidates = [m for m in _YEAR_RE.finditer(cleaned) if m.start() < limit]
    for match in reversed(candidates):
        prefix = cleaned[: match.start()]
        prefix = _NON_TITLE_RE.sub(" ", prefix)
        prefix = re.sub(r"\s+", " ", prefix).strip(" -:,")
        if re.search(r"[^\W_]", prefix):
            return prefix[:200]
    return None

# ---------- Public API ----------
def extract(text: str) -> ExtractedContent:
    """
    Parse movie metadata from raw text.

    This function wraps the `parse_movie` utility and converts its
    dictionary output into an `ExtractedContent` dataclass.

    Args:
        text: Raw caption or filename string.

    Returns:
        ExtractedContent: Structured metadata. If parsing fails,
                          an empty object with all None/empty fields is returned.
    """
    if not text:
        return ExtractedContent()

    try:
        data = parse_movie(text)
        # Ensure data is a dict (it should be)
        if not isinstance(data, dict):
            logger.warning(f"parse_movie returned non-dict: {data}")
            data = {}
    except Exception as e:
        # Captions can contain private invite links or account handles.
        logger.error("Metadata text parsing failed (%s)", type(e).__name__)
        data = {}

    title = data.get("title")
    season = data.get("season")
    episode = data.get("episode")

    # Movie-style release name (title + year, no explicit SxxEyy / "Season N"):
    # trust the text before the year and drop spurious season/episode values
    # that come from tokens such as "5 1" (audio), "10bit" or "DS4K".
    prefix = _title_before_year(text) if data.get("year") else None
    if prefix:
        title = prefix

    return ExtractedContent(
        title=title,
        year=data.get("year"),
        season=season,
        episode=episode,
        quality=data.get("quality"),
        languages=data.get("languages") or [],
    )


# ---------- Simple self-test (run with python extractor.py) ----------
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    test_cases = [
        ("The.Matrix.1999.1080p.BluRay.x264-AAA", "Movie with year and quality"),
        ("Breaking.Bad.S01E02.1080p.WEB-DL", "TV episode"),
        ("Inception (2010) [1080p] [ENG,FRE]", "Movie with languages"),
        ("Stranger.Things.S02E03.4k.HDR", "TV with 4k"),
        ("Avatar (2009)", "Movie only"),
        ("Some.Show.Without.Year.S03E04", "TV without year"),
        ("RandomFile.mkv", "Fallback: just title"),
        ("File name:- Guardians of the Galaxy 2014 720p BluRay x264 AAC", "New test"),
        ("Audio: Hindi, English | Movie 2020 1080p", "Audio prefix test"),
    ]

    for text, desc in test_cases:
        result = extract(text)
        print(f"\n{desc}:")
        print(f"  Input: {text}")
        print(f"  Output: {result}")
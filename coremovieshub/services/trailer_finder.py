# coremovieshub/services/trailer_finder.py
"""
Auto YouTube trailer finder + cache.

When a movie has no trailer yet, this service tries (fast → slow):

    1. Linked TMDBMovie.trailer_url (already stored)
    2. TMDb /movie/{id}/videos endpoint       (if TMDB_API_KEY set)
    3. YouTube Data API v3 search             (if YOUTUBE_API_KEY set)
    4. YouTube search-page scrape             (no key required)

On the first successful hit it writes the URL into
``TelegramMovie.trailer_url`` so every later click is instant.
A miss is remembered for 24h to avoid hammering YouTube on titles
that genuinely have no trailer.

Never raises — safe to call from a view.
"""

from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import quote_plus

import requests
from django.conf import settings
from django.core.cache import cache

from coremovieshub.models import TelegramMovie, TMDBMovie

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tuning
# ---------------------------------------------------------------------------
_HTTP_TIMEOUT = 6                # seconds — keep movie page snappy
_MISS_TTL = 60 * 60 * 24         # remember failures for a day
_SEARCH_WINDOW = 2000            # chars around each videoRenderer to scan

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)

# Anything containing one of these is not the trailer we want.
_BAD_TERMS = (
    "reaction", "review", "breakdown", "explained",
    "behind the scenes", "behind-the-scenes", "interview",
    "commentary", "fan made", "fanmade", "parody", "spoof",
    "shorts", "video essay", "analysis", "song", "music video",
)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _miss_key(movie_id: int) -> str:
    return f"trailer_finder:miss:{movie_id}"


def _remember_miss(movie_id: int) -> None:
    cache.set(_miss_key(movie_id), True, _MISS_TTL)


def _previously_missed(movie_id: int) -> bool:
    return bool(cache.get(_miss_key(movie_id)))


def _score(title: str, query: str) -> int:
    """Higher = more likely to be the official trailer."""
    t = (title or "").lower()
    s = 0
    if "official trailer" in t:   s += 100
    elif "trailer" in t:          s += 60
    if "official" in t:           s += 15
    if "teaser" in t:             s -= 20
    if "clip" in t or "scene" in t: s -= 30
    if "reaction" in t:           s -= 100
    if "review" in t:             s -= 80
    if "behind the scenes" in t:  s -= 60

    q_words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2}
    t_words = set(re.findall(r"\w+", t))
    if q_words:
        s += 10 * len(q_words & t_words)
    return s


def _is_plausible(title: str) -> bool:
    t = (title or "").lower()
    return not any(term in t for term in _BAD_TERMS)


def _build_query(movie: TelegramMovie) -> str:
    parts = [(movie.title or "").strip()]
    if movie.year:
        parts.append(str(movie.year))
    parts.append("official trailer")
    return " ".join(p for p in parts if p).strip()


# ---------------------------------------------------------------------------
# Backend 1 — TMDb videos endpoint
# ---------------------------------------------------------------------------

def _try_tmdb(movie: TelegramMovie) -> Optional[str]:
    api_key = getattr(settings, "TMDB_API_KEY", None)
    if not api_key or not movie.tmdb_id:
        return None
    try:
        r = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie.tmdb_id}/videos",
            params={"api_key": api_key, "language": "en-US"},
            timeout=_HTTP_TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as exc:   # noqa: BLE001
        logger.debug("TMDb videos fetch failed (movie %s): %s", movie.pk, exc)
        return None

    results = data.get("results") or []

    def rank(v: dict) -> int:
        site = (v.get("site") or "").lower()
        typ = (v.get("type") or "").lower()
        s = 0
        if site == "youtube": s += 50
        if typ == "trailer":  s += 40
        if typ == "teaser":   s += 20
        if v.get("official"): s += 15
        return s

    best = max(results, key=rank, default=None)
    if not best:
        return None
    key = best.get("key")
    if not key or (best.get("site") or "").lower() != "youtube":
        return None
    return f"https://www.youtube.com/watch?v={key}"


# ---------------------------------------------------------------------------
# Backend 2 — YouTube Data API v3 (needs YOUTUBE_API_KEY)
# ---------------------------------------------------------------------------

def _try_youtube_api(movie: TelegramMovie) -> Optional[str]:
    api_key = getattr(settings, "YOUTUBE_API_KEY", None)
    if not api_key:
        return None

    query = _build_query(movie)
    try:
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": query,
                "type": "video",
                "maxResults": 10,
                "videoEmbeddable": "true",
                "safeSearch": "moderate",
                "key": api_key,
            },
            timeout=_HTTP_TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as exc:   # noqa: BLE001
        logger.debug("YouTube API search failed (movie %s): %s", movie.pk, exc)
        return None

    best_id, best_score = None, -1
    for it in data.get("items") or []:
        vid = (it.get("id") or {}).get("videoId")
        if not vid:
            continue
        title = (it.get("snippet") or {}).get("title") or ""
        if not _is_plausible(title):
            continue
        sc = _score(title, query)
        if sc > best_score:
            best_score, best_id = sc, vid

    return f"https://www.youtube.com/watch?v={best_id}" if best_id else None


# ---------------------------------------------------------------------------
# Backend 3 — YouTube search-page scrape (no key needed)
# ---------------------------------------------------------------------------

_VIDEO_RENDERER = '"videoRenderer":{"videoId":"'
_TITLE_RUN = '"title":{"runs":[{"text":"'
_TITLE_RE = re.compile(
    r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.){1,300})"'
)


def _try_youtube_scrape(movie: TelegramMovie) -> Optional[str]:
    query = _build_query(movie)
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"

    try:
        r = requests.get(
            url,
            headers={
                "User-Agent": _USER_AGENT,
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=_HTTP_TIMEOUT,
        )
        r.raise_for_status()
    except Exception as exc:   # noqa: BLE001
        logger.debug("YouTube scrape failed (movie %s): %s", movie.pk, exc)
        return None

    html = r.text
    candidates: list[tuple[str, str]] = []

    # Each `videoRenderer` block starts with a videoId; grab the id and
    # then look a bounded window ahead for the title text.
    for chunk in html.split(_VIDEO_RENDERER)[1:]:
        m = re.match(r"([a-zA-Z0-9_-]{11})", chunk)
        if not m:
            continue
        vid = m.group(1)
        window = chunk[:_SEARCH_WINDOW]
        tm = _TITLE_RE.search(window)
        title = tm.group(1) if tm else ""
        # unescape simple JSON escapes
        title = title.replace('\\"', '"').replace("\\/", "/")
        candidates.append((vid, title))
        if len(candidates) >= 20:
            break

    if not candidates:
        return None

    best_id, best_score = None, -1
    for vid, title in candidates:
        if title and not _is_plausible(title):
            continue
        sc = _score(title, query) if title else 0
        if sc > best_score:
            best_score, best_id = sc, vid

    # Fallback — first result if nothing scored
    if best_id is None:
        best_id = candidates[0][0]

    return f"https://www.youtube.com/watch?v={best_id}"


# ---------------------------------------------------------------------------
# Persist + public API
# ---------------------------------------------------------------------------

def _save(movie: TelegramMovie, url: str) -> None:
    try:
        movie.trailer_url = url
        movie.save(update_fields=["trailer_url"])
        logger.info("Auto-trailer cached for movie %s → %s", movie.pk, url)
    except Exception as exc:   # noqa: BLE001
        logger.warning("Could not persist trailer on movie %s: %s", movie.pk, exc)


def find_and_cache_trailer(movie: TelegramMovie) -> str:
    """
    Return the best YouTube trailer URL for *movie*, or ``""``.

    The first call does the network work and writes the result onto
    ``movie.trailer_url``. Every later call short-circuits.
    """
    if not movie or not movie.pk:
        return ""

    # 1. Already on the movie row.
    if movie.trailer_url:
        return movie.trailer_url

    # 2. Linked TMDBMovie already has a key.
    if movie.tmdb_id:
        tmdb = (
            TMDBMovie.objects
            .filter(tmdb_id=movie.tmdb_id)
            .only("trailer_key", "trailer_site")
            .first()
        )
        if tmdb and tmdb.trailer_key:
            url = tmdb.trailer_url or ""
            if url:
                _save(movie, url)
                return url

    # 3. Negative cache — we already looked, don't retry.
    if _previously_missed(movie.pk):
        return ""

    # 4. Try the three backends in order of quality.
    for backend in (_try_tmdb, _try_youtube_api, _try_youtube_scrape):
        try:
            url = backend(movie)
        except Exception:   # noqa: BLE001
            logger.exception("Trailer backend %s crashed", backend.__name__)
            url = None
        if url:
            _save(movie, url)
            return url

    _remember_miss(movie.pk)
    return ""
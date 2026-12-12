"""Fill missing TelegramMovie catalogue fields without overwriting admin data.

The catalogue manager supplies verified title metadata where a match exists;
release-name parsing supplies technical facts visible in the caption/filename.
Fields that cannot be established remain blank rather than being guessed.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any

from django.utils.dateparse import parse_date

from coremovieshub.models import TelegramMovie
from metadata.extractor import extract

logger = logging.getLogger(__name__)

_LANGUAGE_NAMES = {
    "en": "English", "hi": "Hindi", "ta": "Tamil", "te": "Telugu",
    "ml": "Malayalam", "kn": "Kannada", "bn": "Bengali", "mr": "Marathi",
    "gu": "Gujarati", "pa": "Punjabi", "ur": "Urdu", "ja": "Japanese",
    "ko": "Korean", "zh": "Chinese", "fr": "French", "de": "German",
    "es": "Spanish", "it": "Italian", "pt": "Portuguese", "ru": "Russian",
    "ar": "Arabic", "id": "Indonesian", "th": "Thai", "vi": "Vietnamese",
}


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == []


def _as_list(value: Any) -> list[str]:
    if not value:
        return []
    values = value if isinstance(value, (list, tuple, set)) else [value]
    result = []
    for item in values:
        text = str(item).strip()
        if text and text not in result:
            result.append(text)
    return result


def _language_text(parsed_languages: Any, provider_language: Any) -> str:
    names = _as_list(parsed_languages)
    if names:
        return ", ".join(name.title() for name in names)[:50]
    code = str(provider_language or "").strip().lower()
    if not code:
        return ""
    return _LANGUAGE_NAMES.get(code, code.upper() if len(code) == 2 else code)[:50]


def _status_from_catalogue(value: Any, release_date: Any) -> str:
    """Map only known provider statuses to the site's controlled choices."""
    raw = str(value or "").strip().casefold()
    if raw in {"returning series", "in production", "airing", "currently airing"}:
        return "ongoing"
    if raw in {"ended", "canceled", "cancelled", "released", "finished airing", "finished"}:
        return "completed"
    if raw in {"planned", "in development", "post production", "upcoming"}:
        return "upcoming"
    if release_date:
        try:
            parsed_date = parse_date(str(release_date))
        except (TypeError, ValueError):
            parsed_date = None
        if parsed_date and parsed_date > date.today():
            return "upcoming"
    return ""


def build_lookup_text(movie: TelegramMovie) -> str:
    """Prefer the Telegram caption/release string, then filename, then title."""
    description = (movie.description or "").strip()
    filename = (movie.download_filename or "").strip()
    title = (movie.title or "").strip()
    if description and len(description) >= 8:
        return description
    if filename and filename.lower() not in {"film.mkv", "movie.mkv", "video.mkv"}:
        return filename
    return title or description or filename


def enrich_movie_record(
    movie: TelegramMovie,
    manager: Any,
    *,
    dry_run: bool = False,
    fetch_trailer: bool = True,
) -> list[str]:
    """Enrich one movie and return the names of fields that would be filled.

    Only genuinely empty fields are written. Existing values (including
    manually curated metadata) are preserved.
    """
    source_text = build_lookup_text(movie)
    parsed = extract(source_text) if source_text else extract(movie.title)
    try:
        metadata = manager._sync_process(
            source_text or movie.title,
            filename=None,
            telegram_file_id=movie.telegram_file_id or None,
        )
    except Exception as exc:  # a single provider failure must not stop the batch
        logger.warning("Metadata lookup failed for movie id=%s (%s)", movie.pk, type(exc).__name__)
        metadata = None

    metadata = metadata if isinstance(metadata, dict) else {}
    updates: dict[str, Any] = {}

    def put(field: str, value: Any) -> None:
        if _empty(getattr(movie, field)) and not _empty(value):
            updates[field] = value

    # Catalogue facts.
    put("title", metadata.get("title"))
    release_value = metadata.get("release_date")
    release_parsed = None
    if release_value:
        try:
            release_parsed = parse_date(str(release_value))
        except (TypeError, ValueError):
            release_parsed = None
    if release_parsed:
        put("release_date", release_parsed)
    mapped_status = _status_from_catalogue(metadata.get("status"), release_value)
    if mapped_status:
        put("status", mapped_status)
    year_value = metadata.get("year")
    if not year_value and release_value:
        year_match = str(release_value)[:4]
        year_value = int(year_match) if year_match.isdigit() and len(year_match) == 4 else None
    if not year_value:
        year_value = getattr(parsed, "year", None)
    try:
        year_value = int(year_value) if year_value else None
    except (TypeError, ValueError):
        year_value = None
    if year_value and 1880 <= year_value <= date.today().year + 10:
        put("year", year_value)

    put("poster", metadata.get("poster"))
    put("banner", metadata.get("backdrop") or metadata.get("banner"))

    overview = str(metadata.get("overview") or "").strip()
    # The manager has a compatibility fallback that can return only the title.
    # Do not mistake that fallback for a real synopsis.
    title_norm = " ".join((movie.title or "").casefold().split())
    overview_norm = " ".join(overview.casefold().split())
    if len(overview) >= 35 and overview_norm != title_norm:
        put("overview", overview)
        put("description", overview)

    runtime = metadata.get("runtime")
    try:
        runtime = int(runtime) if runtime else None
    except (TypeError, ValueError):
        runtime = None
    if runtime and runtime > 0:
        put("duration", runtime)

    rating = metadata.get("rating")
    if rating in (None, ""):
        rating = metadata.get("vote_average")
    try:
        rating = float(rating) if rating not in (None, "") else None
    except (TypeError, ValueError):
        rating = None
    if rating is not None and 0 < rating <= 10:
        put("rating", round(rating, 1))

    genres = _as_list(metadata.get("genres"))
    if genres:
        put("genres", ", ".join(genres)[:500])

    quality = getattr(parsed, "quality", None)
    if quality:
        quality = str(quality).strip().upper()
        if quality.lower().endswith("p"):
            quality = quality[:-1] + "p"
        put("quality", quality[:20])

    language = _language_text(getattr(parsed, "languages", None), metadata.get("language"))
    if language:
        put("language", language)

    season = getattr(parsed, "season", None) or metadata.get("season")
    episode = getattr(parsed, "episode", None) or metadata.get("episode")
    for field, value in (("season", season), ("episode", episode)):
        try:
            value = int(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            value = None
        if value and value > 0:
            put(field, value)

    content_type = str(metadata.get("content_type") or "").casefold()
    type_map = {"tv": "series", "tvshow": "tvshow", "series": "series", "anime": "anime", "documentary": "documentary", "movie": "movie"}
    detected_type = type_map.get(content_type)
    # Only override the model's default value when the catalogue identifies a non-movie type.
    if movie.content_type == "movie" and detected_type and detected_type != "movie":
        updates["content_type"] = detected_type

    # TMDB IDs are only stored for TMDB results; TVMaze/AniList IDs are not TMDB IDs.
    provider = str(metadata.get("source") or metadata.get("_provider") or "").casefold()
    external_id = metadata.get("external_id")
    if "tmdb" in provider and external_id:
        try:
            put("tmdb_id", int(external_id))
        except (TypeError, ValueError):
            pass

    # The channel's configured category is the authoritative category for this upload.
    if movie.category_id is None:
        try:
            channel_category_id = movie.channel.category_id
        except Exception:
            channel_category_id = None
        if channel_category_id:
            updates["category_id"] = channel_category_id

    # Tags are useful discovery labels, but only derive them from actual metadata/caption facts.
    if _empty(movie.tags):
        tag_values = list(genres)
        if quality:
            tag_values.append(quality)
        if language:
            tag_values.extend(_as_list(language))
        if year_value:
            tag_values.append(str(year_value))
        deduped = list(dict.fromkeys(tag_values))
        if deduped:
            updates["tags"] = ", ".join(deduped)[:500]

    # File size is sourced from Telegram's already-known file size, not catalogue guesses.
    if _empty(movie.file_size) and movie.file_size_bytes:
        size = int(movie.file_size_bytes)
        if size >= 1024 ** 3:
            updates["file_size"] = f"{size / (1024 ** 3):.2f} GB"
        else:
            updates["file_size"] = f"{size / (1024 ** 2):.2f} MB"

    changed = list(updates.keys())
    if changed and not dry_run:
        for field, value in updates.items():
            setattr(movie, field, value)
        movie.save(update_fields=list(dict.fromkeys(changed + ["updated_at"])))

    # Trailer lookup is a separate public search. Do it only in write mode so
    # --dry-run has no hidden database/cache side effects.
    if fetch_trailer and not dry_run and not movie.trailer_url:
        try:
            from coremovieshub.services.trailer_finder import find_and_cache_trailer
            if find_and_cache_trailer(movie):
                changed.append("trailer_url")
        except Exception as exc:  # noqa: BLE001
            logger.info("Trailer lookup skipped for movie id=%s (%s)", movie.pk, type(exc).__name__)

    return changed


def has_missing_metadata(movie: TelegramMovie) -> bool:
    """True when at least one enrichable catalogue/source field is missing."""
    return any((
        movie.year is None,
        movie.release_date is None,
        not movie.quality,
        not movie.language,
        movie.duration is None,
        not movie.poster,
        not movie.banner,
        not movie.overview,
        not movie.description,
        movie.rating is None,
        not movie.status,
        not movie.genres,
        not movie.tags,
        movie.tmdb_id is None,
        (movie.content_type in {"series", "anime", "tvshow"} and movie.season is None),
        (movie.content_type in {"series", "anime", "tvshow"} and movie.episode is None),
        movie.category_id is None,
        not movie.trailer_url,
        not movie.file_size and bool(movie.file_size_bytes),
    ))

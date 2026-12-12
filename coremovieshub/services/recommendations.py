# coremovieshub/services/recommendations.py
"""
Recommendation engine for MoviesHub.

Two layers:
  * Rule-based candidate pool (same category / genre / language / content_type).
  * Gemini re-rank by conceptual similarity (multiverse, time travel, etc.).

Results are cached per movie for 1 hour. Cache is invalidated automatically
when a TelegramMovie is saved or deleted (see the post_save / post_delete
signal at the bottom of this module).
"""

from __future__ import annotations

import logging
from typing import Iterable, List

from django.core.cache import cache
from django.db.models import Q
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from coremovieshub.models import TelegramMovie
from coremovieshub.services.gemini_search import rank_titles_with_gemini

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

_RECS_TTL = 60 * 60          # 1 hour
_POOL_SIZE = 60              # how many candidates to feed into Gemini
_EMPTY_TTL = 60 * 5          # shorter TTL for "no results" to avoid stale emptiness


# ---------------------------------------------------------------------------
# Cache helpers
# ---------------------------------------------------------------------------

def _cache_key(movie_id: int, limit: int, use_ai: bool = True) -> str:
    # Keep rule-only detail-page results separate from AI-ranked results.
    ranking_mode = "ai" if use_ai else "fast"
    return f"recs:v2:{ranking_mode}:{movie_id}:{limit}"


def _first_term(value: str | None) -> str | None:
    """Return the first comma-separated token of `value`, or None."""
    if not value:
        return None
    first = value.split(",", 1)[0].strip()
    return first or None


def invalidate_recommendations(movie_id: int | None = None) -> None:
    """
    Clear cached recommendations.

    If `movie_id` is None, we cannot enumerate all keys with the locmem
    backend, so we simply log a warning. For production, switch to Redis
    or use `cache.delete_pattern('recs:*')` if your backend supports it.
    """
    if movie_id is None:
        try:
            # django-redis / memcached support this
            cache.delete_pattern("recs:*")   # type: ignore[attr-defined]
        except AttributeError:
            logger.debug(
                "Cache backend does not support delete_pattern; "
                "individual keys will expire naturally."
            )
        return

    # We don't know which `limit` was used – clear the common ones.
    for limit in (6, 8, 10, 12):
        cache.delete(_cache_key(movie_id, limit, use_ai=True))
        cache.delete(_cache_key(movie_id, limit, use_ai=False))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_recommendations(
    movie: TelegramMovie,
    limit: int = 8,
    *,
    use_ai: bool = True,
) -> List[TelegramMovie]:
    """
    Return up to `limit` TelegramMovie objects related to `movie`.

    Never raises – any internal failure degrades to the highest-rated
    movies in the same category.
    """
    if not movie or not movie.pk:
        return []

    # ---- Cache lookup ----
    key = _cache_key(movie.pk, limit, use_ai=use_ai)
    cached_ids = cache.get(key)
    if cached_ids is not None:
        try:
            bulk = TelegramMovie.objects.in_bulk(cached_ids)
            return [bulk[i] for i in cached_ids if i in bulk]
        except Exception as exc:   # noqa: BLE001
            logger.warning("Recommendation cache read failed: %s", exc)
            # fall through and recompute

    # ---- 1. Rule-based candidate pool ----
    genre_term = _first_term(movie.genres)
    lang_term = _first_term(movie.language)

    base = TelegramMovie.objects.exclude(pk=movie.pk).select_related("category")

    pool_q = Q()
    if movie.category_id:
        pool_q |= Q(category_id=movie.category_id)
    if movie.content_type:
        pool_q |= Q(content_type=movie.content_type)
    if genre_term:
        pool_q |= Q(genres__icontains=genre_term)
    if lang_term:
        pool_q |= Q(language__icontains=lang_term)

    if not pool_q:
        pool_q = Q(pk__gt=0)   # fallback: everything

    try:
        candidates = list(
            base.filter(pool_q)
            .order_by("-rating", "-views", "-created_at")
            .distinct()[:_POOL_SIZE]
        )
    except Exception as exc:   # noqa: BLE001
        logger.exception("Candidate pool query failed: %s", exc)
        candidates = []

    # ---- 2. Optional Gemini re-rank ----
    # Movie detail pages pass use_ai=False so an external AI API timeout can
    # never hold up a normal page request. Search can still opt into AI ranking.
    if use_ai and len(candidates) > 1:
        try:
            query = (
                f"Movies similar in theme, mood, and genre to "
                f"'{movie.title}' ({movie.year or 'N/A'}). "
                f"Overview: {(movie.overview or '')[:400]}"
            )
            ordered_ids = rank_titles_with_gemini(query, [
                {"id": m.id, "title": m.title,
                 "year": m.year, "overview": m.overview}
                for m in candidates
            ])
        except Exception as exc:   # noqa: BLE001
            logger.warning("Gemini re-rank failed: %s", exc)
            ordered_ids = None

        if ordered_ids:
            pos = {mid: i for i, mid in enumerate(ordered_ids)}
            # Items that Gemini didn't mention keep their DB order at the end.
            candidates.sort(key=lambda m: pos.get(m.id, len(ordered_ids)))

    # ---- 3. Top up with same-category best-rated ----
    if len(candidates) < limit:
        seen = {m.id for m in candidates} | {movie.pk}
        try:
            extra = list(
                TelegramMovie.objects
                .filter(category_id=movie.category_id)
                .exclude(id__in=seen)
                .order_by("-rating", "-views", "-created_at")[: limit - len(candidates)]
            )
        except Exception as exc:   # noqa: BLE001
            logger.warning("Recommendation top-up failed: %s", exc)
            extra = []
        candidates.extend(extra)

    # ---- 4. Dedupe (preserve order) & truncate ----
    result: List[TelegramMovie] = []
    seen_ids: set[int] = set()
    for m in candidates:
        if m.id in seen_ids:
            continue
        seen_ids.add(m.id)
        result.append(m)
        if len(result) >= limit:
            break

    # ---- 5. Cache (shorter TTL when empty) ----
    try:
        if result:
            cache.set(key, [m.id for m in result], _RECS_TTL)
        else:
            cache.set(key, [], _EMPTY_TTL)
    except Exception as exc:   # noqa: BLE001
        logger.warning("Recommendation cache write failed: %s", exc)

    return result


def get_recommendations_for_ids(
    movie_ids: Iterable[int],
    limit: int = 8,
) -> dict[int, List[TelegramMovie]]:
    """
    Bulk helper – returns {movie_id: [recommendations]}.

    Useful if you ever want to render recommendations for many movies
    at once (e.g. a "recommended for you" grid on the home page).
    """
    out: dict[int, List[TelegramMovie]] = {}
    for mid in movie_ids:
        try:
            movie = TelegramMovie.objects.filter(pk=mid).first()
        except Exception:
            movie = None
        if movie:
            out[mid] = get_recommendations(movie, limit=limit)
    return out


# ---------------------------------------------------------------------------
# Cache invalidation signals
# ---------------------------------------------------------------------------

@receiver(post_save, sender=TelegramMovie)
def _invalidate_recs_on_save(sender, instance, **kwargs):
    """A movie changed → its recs and the recs of others may have changed."""
    # Clear the movie's own cache (cheap, bounded set of limits).
    invalidate_recommendations(instance.pk)
    # Best-effort: clear the whole recs namespace if the backend supports it.
    try:
        cache.delete_pattern("recs:*")   # type: ignore[attr-defined]
    except AttributeError:
        pass


@receiver(post_delete, sender=TelegramMovie)
def _invalidate_recs_on_delete(sender, instance, **kwargs):
    invalidate_recommendations(instance.pk)
    try:
        cache.delete_pattern("recs:*")   # type: ignore[attr-defined]
    except AttributeError:
        pass

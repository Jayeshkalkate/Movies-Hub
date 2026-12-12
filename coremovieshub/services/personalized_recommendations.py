"""User-specific recommendation ranking using watchlists and ratings."""

from __future__ import annotations

from collections import Counter

from django.db.models import Q

from coremovieshub.models import MovieRating, PersonalLibraryEntry, TelegramMovie, WatchList


def _tokens(value):
    return {part.strip().casefold() for part in (value or "").split(",") if part.strip()}


def get_personalized_recommendations(user, limit=24):
    """Rank unseen titles against genres, categories and content types the user likes.

    A user's rated titles (7+/10) carry more weight than watchlist-only
    titles. Users without history receive a trending fallback.
    """
    if not getattr(user, "is_authenticated", False):
        return []

    watched_ids = set(
        WatchList.objects.filter(user=user).values_list("movie_id", flat=True)
    )
    not_interested_ids = set(
        PersonalLibraryEntry.objects.filter(
            user=user, status="not_interested"
        ).values_list("movie_id", flat=True)
    )
    excluded_ids = watched_ids | not_interested_ids
    ratings = list(
        MovieRating.objects.filter(user=user).select_related("movie")
    )
    positive_seeds = []
    for rating in ratings:
        # Never recommend a title the user has already explicitly rated.
        watched_ids.add(rating.movie_id)
        if rating.score >= 7:
            positive_seeds.append((rating.movie, 1.0 + (rating.score - 7) * 0.25))

    watchlist_seeds = list(
        TelegramMovie.objects.filter(id__in=watched_ids).select_related("category")
    )
    seed_weights = positive_seeds + [(movie, 0.8) for movie in watchlist_seeds]
    watched_ids.update(movie.pk for movie, _ in seed_weights)

    candidates = list(
        TelegramMovie.objects.exclude(pk__in=excluded_ids)
        .select_related("category")
        .order_by("-views", "-rating", "-created_at")[:500]
    )
    if not candidates:
        return []

    if not seed_weights:
        return candidates[:limit]

    genre_weights = Counter()
    category_weights = Counter()
    content_weights = Counter()
    language_weights = Counter()
    for movie, weight in seed_weights:
        for genre in _tokens(movie.genres):
            genre_weights[genre] += weight
        if movie.category_id:
            category_weights[movie.category_id] += weight
        if movie.content_type:
            content_weights[movie.content_type] += weight
        for language in _tokens(movie.language):
            language_weights[language] += weight

    def score(movie):
        genres = _tokens(movie.genres)
        languages = _tokens(movie.language)
        value = sum(genre_weights[g] * 2.0 for g in genres)
        value += category_weights[movie.category_id] * 1.6 if movie.category_id else 0
        value += content_weights[movie.content_type] * 0.7 if movie.content_type else 0
        value += sum(language_weights[l] * 0.35 for l in languages)
        value += min(max(movie.rating or 0, 0), 10) * 0.08
        value += min(max(movie.views or 0, 0), 10000) / 10000 * 0.15
        return value

    return sorted(candidates, key=score, reverse=True)[:limit]

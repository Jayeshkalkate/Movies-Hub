# coremovieshub/views.py
"""
MoviesHub views.

Sections:
    1. Telegram singleton
    2. Telegram webhook
    3. Playback / download
    4. Movie browsing (detail, category, search, list)
    5. Watchlist
    6. Account / profile
    7. Account access
    8. Admin (staff-only) views
    9. Static pages (home / about / contact)
   10. Utilities
   11. Multiverse (cinematic universes)
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from time import monotonic

from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import DatabaseError, OperationalError
from django.db.models import F, Q, Prefetch, Avg, Count
from django.http import (
    HttpResponseRedirect,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from telegram import Bot, Update

from ..forms import (
    CategoryForm,
    CustomUserChangeForm,
    CustomUserCreationForm,
    TelegramMovieEditForm,
    TelegramMovieUploadForm,
)
from ..services.user_activity import record_user_activity
from ..models import (
    Category,
    CinematicUniverse,
    MovieRating,
    TelegramDigestSubscription,
    TelegramChannel,
    TelegramMovie,
    TMDBMovie,
    UniverseMembership,
    WatchList,
    PersonalLibraryEntry,
)
from ..services.gemini_search import (
    parse_query_to_filters,
    rank_titles_with_gemini,
)
from ..services.recommendations import get_recommendations
from ..services.account_access import can_access_telegram_content
from ..services.personalized_recommendations import get_personalized_recommendations
from ..services.where_to_watch import get_watch_options
from ..services.telegram_upload import upload_video_to_channel
from ..services.universe_linker import auto_link_movie
from ..utils.log_sanitizer import sanitize_external_error

logger = logging.getLogger(__name__)





def _load_movie_rating_context(movie, user):
    """Load optional rating data without taking down movie detail pages.

    A deployment with unapplied migrations or a restored database with schema
    drift may not have the MovieRating table. The repair migration and startup
    migrate command fix the schema; this fallback keeps browsing available.
    """
    try:
        summary = MovieRating.objects.filter(movie=movie).aggregate(
            average=Avg("score"), count=Count("id")
        )
        user_rating = None
        if getattr(user, "is_authenticated", False):
            user_rating = MovieRating.objects.filter(
                user=user, movie=movie
            ).values_list("score", flat=True).first()
        return summary, user_rating
    except DatabaseError:
        logger.exception(
            "MovieRating table is unavailable. Run `python manage.py migrate --noinput`."
        )
        return {"average": None, "count": 0}, None


def video_list(request):
    """Public movie library with search and structured catalogue filters."""

    movies = TelegramMovie.objects.select_related("category", "channel")
    query = (request.GET.get("q") or "").strip()
    category_id = (request.GET.get("category") or "").strip()
    content_type = (request.GET.get("content_type") or "").strip()
    genre = (request.GET.get("genre") or "").strip()
    language = (request.GET.get("language") or "").strip()
    quality = (request.GET.get("quality") or "").strip()
    year = (request.GET.get("year") or "").strip()
    sort = (request.GET.get("sort") or "newest").strip().lower()

    if query:
        movies = movies.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(overview__icontains=query)
            | Q(tags__icontains=query)
            | Q(genres__icontains=query)
            | Q(language__icontains=query)
        )
    if category_id.isdigit():
        movies = movies.filter(category_id=int(category_id))
    if content_type in dict(TelegramMovie.CONTENT_TYPES):
        movies = movies.filter(content_type=content_type)
    if genre:
        movies = movies.filter(Q(genres__icontains=genre) | Q(tags__icontains=genre))
    if language:
        movies = movies.filter(language__icontains=language)
    if quality:
        movies = movies.filter(quality__iexact=quality)
    if year.isdigit() and 1880 <= int(year) <= 2200:
        movies = movies.filter(year=int(year))

    ordering = {
        "newest": ("-created_at",),
        "oldest": ("created_at",),
        "rating": ("-rating", "-views", "-created_at"),
        "popular": ("-views", "-created_at"),
        "title": ("title",),
    }
    movies = movies.order_by(*ordering.get(sort, ordering["newest"]))

    paginator = Paginator(movies, 24)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "videos/video_list.html",
        {
            "movies": page_obj,
            "page_obj": page_obj,
            "categories": Category.objects.all().order_by("name"),
            "content_type_choices": TelegramMovie.CONTENT_TYPES,
            "current_query": query,
            "current_category": category_id,
            "current_content_type": content_type,
            "current_genre": genre,
            "current_language": language,
            "current_quality": quality,
            "current_year": year,
            "current_sort": sort,
        },
    )

def movie_detail(request, movie_id):
    """
    Movie detail page.

    Layout flow is defined in the template, but this view supplies
    everything the two main buttons need:

        * `trailer_url`       — used by 'Watch Trailer'
        * `download_available` — used by 'Download on Telegram'

    It also passes the movie's universe memberships so the template
    can render "Part of <Universe>" badges that link back to the
    multiverse pages.
    """
    started_at = monotonic()
    movie = get_object_or_404(
        TelegramMovie.objects.select_related("category", "channel"),
        id=movie_id,
    )

    if request.user.is_authenticated:
        try:
            record_user_activity(
                request.user, "movie_viewed", f"Viewed movie: {movie.title}",
                metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
            )
        except Exception:  # noqa: BLE001 - optional analytics must not break pages
            logger.exception("Could not record movie view activity for movie %s", movie.pk)

    # Increment view counter (atomic)
    TelegramMovie.objects.filter(id=movie.id).update(views=F("views") + 1)
    movie.refresh_from_db(fields=["views"])

    # Recommendations are best-effort — never block the page
    try:
        recommendations = get_recommendations(movie, limit=8, use_ai=False)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Recommendations failed for movie %s: %s", movie.id, exc)
        recommendations = []

    # Optional legal availability and user-specific rating data.
    try:
        watch_options = get_watch_options(movie, allow_network=False)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Watch-provider lookup failed for movie %s: %s", movie.id, exc)
        watch_options = {
            "region": getattr(settings, "WATCH_PROVIDER_REGION", "IN"),
            "offers": [],
            "justwatch_url": "",
            "has_provider_data": False,
        }

    rating_summary, user_rating = _load_movie_rating_context(movie, request.user)

    # Movie detail must not make live TMDB/YouTube requests. Use data already
    # stored in the database; trailer discovery remains available on the
    # explicit Watch Trailer action so it cannot delay normal page rendering.
    trailer_url = _resolve_trailer_url(movie, auto_fetch=False)

    # Show the handoff button only when this title is rights-reviewed and has a
    # trusted Telegram post destination. MoviesHub does not transfer media bytes.
    download_available = bool(movie.can_open_on_telegram)

    # Which cinematic universe(s) is this movie part of? Used to show
    # "Part of <Universe>" chips that link back to the multiverse page.
    try:
        universes = list(
            CinematicUniverse.objects
            .filter(memberships__movie=movie)
            .distinct()
        )
    except Exception:  # noqa: BLE001
        universes = []

    response = render(
        request,
        "movies/movie_detail.html",
        {
            "movie": movie,
            "download_access_allowed": can_access_telegram_content(request.user),
            "download_available": download_available,
            "recommendations": recommendations,
            "watch_options": watch_options,
            "rating_average": rating_summary["average"],
            "rating_count": rating_summary["count"],
            "user_rating": user_rating,
            "sceneseek_url": settings.SCENESEEK_BASE_URL,
            "trailer_url": trailer_url,
            "universes": universes,
        },
    )
    logger.info(
        "movie_detail served movie_id=%s duration_ms=%.1f",
        movie.pk,
        (monotonic() - started_at) * 1000,
    )
    return response


@login_required
def remove_from_watchlist(request, movie_id):
    movie = get_object_or_404(TelegramMovie, pk=movie_id)
    WatchList.objects.filter(user=request.user, movie_id=movie_id).delete()
    record_user_activity(
        request.user, "watchlist_removed", f"Removed from watchlist: {movie.title}",
        metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
    )
    messages.success(request, "Removed from your watchlist.")
    return redirect("my_watchlist")


@login_required
def my_watchlist(request):
    watchlist = (
        WatchList.objects
        .filter(user=request.user)
        .select_related("movie", "movie__category")
        .order_by("-added_at")
    )
    return render(
        request,
        "movies/watchlist.html",
        {"watchlist": watchlist},
    )


@login_required
def my_library(request):
    """Show the signed-in user's Watching, Watched and Favorites collections."""
    entries = (
        PersonalLibraryEntry.objects.filter(user=request.user)
        .select_related("movie", "movie__category")
        .exclude(status="not_interested")
    )
    watchlist = (
        WatchList.objects.filter(user=request.user)
        .select_related("movie", "movie__category")
        .order_by("-added_at")
    )
    return render(
        request,
        "movies/my_library.html",
        {
            "watchlist": watchlist,
            "watching": entries.filter(status="watching"),
            "watched": entries.filter(status="watched"),
            "favorites": entries.filter(status="favorite"),
        },
    )


@login_required
@require_http_methods(["POST"])
def update_library_status(request, movie_id):
    """Update a user's library state without changing another user's data."""
    movie = get_object_or_404(TelegramMovie, pk=movie_id)
    status = (request.POST.get("status") or "").strip()
    valid_statuses = {choice[0] for choice in PersonalLibraryEntry.STATUS_CHOICES}

    if status == "want_to_watch":
        PersonalLibraryEntry.objects.filter(user=request.user, movie=movie).delete()
        _, created = WatchList.objects.get_or_create(user=request.user, movie=movie)
        if created:
            record_user_activity(
                request.user, "watchlist_added", f"Added to watchlist: {movie.title}",
                metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
            )
        messages.success(request, f"{movie.title} was added to Want to Watch.")
    elif status in valid_statuses:
        PersonalLibraryEntry.objects.update_or_create(
            user=request.user, movie=movie, defaults={"status": status}
        )
        WatchList.objects.filter(user=request.user, movie=movie).delete()
        record_user_activity(
            request.user, "library_status_updated", f"Updated library status for {movie.title}",
            metadata={"movie_id": movie.pk, "movie_title": movie.title[:200], "status": status},
        )
        messages.success(request, f"{movie.title} was moved to {dict(PersonalLibraryEntry.STATUS_CHOICES)[status]}.")
    elif status == "remove":
        PersonalLibraryEntry.objects.filter(user=request.user, movie=movie).delete()
        WatchList.objects.filter(user=request.user, movie=movie).delete()
        messages.success(request, f"{movie.title} was removed from your library.")
    else:
        messages.error(request, "Choose a valid library status.")

    next_url = (request.POST.get("next") or "").strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("my_library")


def _redirect_to_telegram_post(request, movie):
    """Redirect to the original Telegram post; MoviesHub never proxies media bytes."""
    # Guests may open public catalogue download links. Signed-in accounts that were
    # explicitly paused by staff remain blocked.
    if request.user.is_authenticated and not can_access_telegram_content(request.user):
        messages.warning(
            request,
            "Your MoviesHub account access is paused. Contact the MoviesHub team for assistance.",
        )
        return redirect("home")

    if not movie.download_rights_verified:
        messages.warning(
            request,
            "This title is unavailable because its distribution permission has not been verified.",
        )
        return redirect("movie_detail", movie_id=movie.id)

    if not movie.telegram_distribution_verified:
        messages.warning(
            request,
            "The recorded distribution permission explicitly excludes Telegram for this title.",
        )
        return redirect("movie_detail", movie_id=movie.id)

    telegram_url = movie.get_telegram_message_url()
    if not telegram_url:
        messages.warning(
            request,
            "The Telegram post link is not available for this title yet. Please contact the MoviesHub team.",
        )
        return redirect("movie_detail", movie_id=movie.id)

    if request.user.is_authenticated:
        try:
            record_user_activity(
                request.user,
                "movie_download",
                f"Opened Telegram download post: {movie.title}",
                metadata={
                    "movie_id": movie.pk,
                    "movie_title": movie.title[:200],
                    "delivery": "telegram_redirect",
                },
            )
        except Exception:  # noqa: BLE001 - analytics must not block delivery.
            logger.exception("Could not record Telegram handoff for movie %s", movie.pk)

    # This metric records a click-through to Telegram, not a confirmed completed download.
    try:
        TelegramMovie.objects.filter(pk=movie.pk).update(downloads=F("downloads") + 1)
    except DatabaseError:
        logger.warning("Could not increment Telegram handoff counter for movie %s", movie.pk)

    return HttpResponseRedirect(telegram_url)


@require_http_methods(["GET"])
def website_download(request, movie_id):
    """Public catalogue handoff URL; redirects to the approved Telegram post."""
    movie = get_object_or_404(TelegramMovie.objects.select_related("channel"), pk=movie_id)
    return _redirect_to_telegram_post(request, movie)


@login_required
@require_http_methods(["POST"])
def download_movie(request, movie_id):
    """Redirect an approved content request to its original Telegram channel post."""
    movie = get_object_or_404(TelegramMovie.objects.select_related("channel"), pk=movie_id)
    return _redirect_to_telegram_post(request, movie)


@login_required
def download_job_progress(request, movie_id, job_id):
    """Legacy progress URL; send users to the Telegram post instead of a proxy job."""
    movie = get_object_or_404(TelegramMovie.objects.select_related("channel"), pk=movie_id)
    return _redirect_to_telegram_post(request, movie)


@login_required
def download_job_status(request, job_id):
    """Retired website-download status endpoint; no transfer job is created anymore."""
    return JsonResponse(
        {
            "error": "website_downloads_disabled",
            "detail": "MoviesHub redirects approved content requests to Telegram.",
        },
        status=410,
    )


@login_required
def download_job_file(request, movie_id, job_id):
    """Legacy file URL; never streams media through the MoviesHub web service."""
    movie = get_object_or_404(TelegramMovie.objects.select_related("channel"), pk=movie_id)
    return _redirect_to_telegram_post(request, movie)


@login_required
def add_to_watchlist(request, movie_id):
    movie = get_object_or_404(TelegramMovie, id=movie_id)
    _, created = WatchList.objects.get_or_create(user=request.user, movie=movie)

    if created:
        record_user_activity(
            request.user, "watchlist_added", f"Added to watchlist: {movie.title}",
            metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
        )
        messages.success(request, f"Added “{movie.title}” to your watchlist.")
    else:
        messages.info(request, f"“{movie.title}” is already in your watchlist.")

    return redirect("movie_detail", movie_id=movie.id)


def search_movies(request):
    """
    Hybrid search:
      * Gemini parses the query into structured filters.
      * ORM applies those filters.
      * Gemini re-ranks the top 40 matches by conceptual similarity.
    Falls back to plain text search if Gemini is unavailable or returns
    an empty filter set.
    """
    query = (request.GET.get("q") or "").strip()
    if query and request.user.is_authenticated:
        record_user_activity(
            request.user, "searched", "Searched the MoviesHub library",
            metadata={"query_length": min(len(query), 200)},
        )
    use_ai = request.GET.get("ai", "1") == "1"
    movies_qs = TelegramMovie.objects.select_related("category", "channel")

    if query:
        ai_filters = parse_query_to_filters(query) if use_ai else None

        # Only trust Gemini if it returned something usable
        has_signal = bool(
            ai_filters and any([
                ai_filters.get("keywords"),
                ai_filters.get("themes"),
                ai_filters.get("content_type"),
                ai_filters.get("genre"),
                ai_filters.get("language"),
                ai_filters.get("year_from"),
                ai_filters.get("year_to"),
                ai_filters.get("rating_min"),
            ])
        )

        if has_signal:
            filters = Q()
            for term in (
                (ai_filters.get("keywords") or [])
                + (ai_filters.get("themes") or [])
            ):
                term = str(term).strip()
                if not term:
                    continue
                filters |= (
                    Q(title__icontains=term)
                    | Q(overview__icontains=term)
                    | Q(description__icontains=term)
                    | Q(tags__icontains=term)
                    | Q(genres__icontains=term)
                )

            if ai_filters.get("content_type"):
                filters &= Q(content_type=ai_filters["content_type"])
            if ai_filters.get("language"):
                filters &= Q(language__icontains=ai_filters["language"])
            if ai_filters.get("genre"):
                filters &= (
                    Q(genres__icontains=ai_filters["genre"])
                    | Q(tags__icontains=ai_filters["genre"])
                )
            if ai_filters.get("year_from"):
                filters &= Q(year__gte=ai_filters["year_from"])
            if ai_filters.get("year_to"):
                filters &= Q(year__lte=ai_filters["year_to"])
            if ai_filters.get("rating_min"):
                filters &= Q(rating__gte=ai_filters["rating_min"])

            if filters:
                movies_qs = movies_qs.filter(filters).distinct()

            sort = (ai_filters.get("sort") or "").lower()
            if sort == "rating":
                movies_qs = movies_qs.order_by("-rating", "-views", "-created_at")
            elif sort == "views":
                movies_qs = movies_qs.order_by("-views", "-created_at")
            elif sort == "newest":
                movies_qs = movies_qs.order_by("-created_at")
            else:
                movies_qs = movies_qs.order_by("-views", "-created_at", "-rating")

        else:
            # Plain text fallback
            movies_qs = (
                movies_qs
                .filter(
                    Q(title__icontains=query)
                    | Q(description__icontains=query)
                    | Q(overview__icontains=query)
                    | Q(language__icontains=query)
                    | Q(quality__icontains=query)
                    | Q(tags__icontains=query)
                    | Q(genres__icontains=query)
                    | Q(category__name__icontains=query)
                )
                .distinct()
                .order_by("-created_at")
            )

    # Explicit filters are deterministic and remain available when Gemini is off.
    content_type = (request.GET.get("content_type") or "").strip()
    genre = (request.GET.get("genre") or "").strip()
    language = (request.GET.get("language") or "").strip()
    quality = (request.GET.get("quality") or "").strip()
    year_from = (request.GET.get("year_from") or "").strip()
    year_to = (request.GET.get("year_to") or "").strip()
    rating_min = (request.GET.get("rating_min") or "").strip()
    sort_mode = (request.GET.get("sort") or "relevance").strip().lower()

    if content_type in dict(TelegramMovie.CONTENT_TYPES):
        movies_qs = movies_qs.filter(content_type=content_type)
    if genre:
        movies_qs = movies_qs.filter(Q(genres__icontains=genre) | Q(tags__icontains=genre))
    if language:
        movies_qs = movies_qs.filter(language__icontains=language)
    if quality:
        movies_qs = movies_qs.filter(quality__iexact=quality)
    if year_from.isdigit() and 1880 <= int(year_from) <= 2200:
        movies_qs = movies_qs.filter(year__gte=int(year_from))
    if year_to.isdigit() and 1880 <= int(year_to) <= 2200:
        movies_qs = movies_qs.filter(year__lte=int(year_to))
    if rating_min:
        try:
            rating_value = float(rating_min)
            if 0 <= rating_value <= 10:
                movies_qs = movies_qs.filter(rating__gte=rating_value)
        except ValueError:
            pass

    search_ordering = {
        "newest": ("-created_at",),
        "oldest": ("created_at",),
        "rating": ("-rating", "-views", "-created_at"),
        "popular": ("-views", "-created_at"),
        "title": ("title",),
    }
    if sort_mode in search_ordering:
        movies_qs = movies_qs.order_by(*search_ordering[sort_mode])
    elif not query:
        movies_qs = movies_qs.order_by("-created_at")
    elif not movies_qs.ordered:
        movies_qs = movies_qs.order_by("-views", "-created_at", "-rating")

    # Apply every explicit ORM filter before semantic ranking so the ranked
    # candidate list cannot bypass catalogue filters. Ranking is used only
    # for the default relevance order; explicit user sorting always wins.
    if query and use_ai and sort_mode == "relevance":
        candidates = list(movies_qs[:40])
        if len(candidates) > 1:
            try:
                ordered_ids = rank_titles_with_gemini(
                    query,
                    [
                        {
                            "id": movie.id,
                            "title": movie.title,
                            "year": movie.year,
                            "overview": movie.overview,
                        }
                        for movie in candidates
                    ],
                )
                if ordered_ids:
                    positions = {movie_id: index for index, movie_id in enumerate(ordered_ids)}
                    candidates.sort(key=lambda movie: positions.get(movie.id, len(positions)))
                    movies_qs = candidates
            except Exception as exc:  # noqa: BLE001 - semantic ranking is optional
                logger.warning("Gemini search re-ranking failed: %s", type(exc).__name__)

    paginator = Paginator(movies_qs, 24)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "movies/search_results.html",
        {
            "query": query,
            "movies": page_obj,
            "page_obj": page_obj,
            "ai_used": bool(query and use_ai),
            "content_type_choices": TelegramMovie.CONTENT_TYPES,
            "current_content_type": content_type,
            "current_genre": genre,
            "current_language": language,
            "current_quality": quality,
            "current_year_from": year_from,
            "current_year_to": year_to,
            "current_rating_min": rating_min,
            "current_sort": sort_mode,
        },
    )


def _resolve_trailer_url(movie: TelegramMovie, *, auto_fetch: bool = True) -> str:
    """
    Return the best trailer URL for a movie.

    Order:
      1. ``movie.trailer_url``         — already stored on the row.
      2. Linked ``TMDBMovie.trailer_url`` — comes from TMDB trailer_key.
      3. Auto-fetch (TMDb → YouTube API → YouTube scrape) and cache it
         back onto ``movie.trailer_url`` so every subsequent click is
         instant.
    """
    # 1. Stored on the movie itself.
    if movie.trailer_url:
        return movie.trailer_url

    # 2. Stored on the linked TMDB record.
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
                return url

    # 3. Auto-fetch + cache (only on an explicit action, never on page load).
    if not auto_fetch:
        return ""
    try:
        from coremovieshub.services.trailer_finder import find_and_cache_trailer
        return find_and_cache_trailer(movie)
    except Exception:  # noqa: BLE001
        logger.exception("Auto trailer lookup failed for movie %s", movie.pk)
        return ""



@login_required
@require_http_methods(["POST"])
def rate_movie(request, movie_id):
    """Create or update the current user's 1–10 rating for a movie."""
    movie = get_object_or_404(TelegramMovie, pk=movie_id)
    try:
        score = int(request.POST.get("score", ""))
    except (TypeError, ValueError):
        messages.error(request, "Choose a rating from 1 to 10.")
        return redirect("movie_detail", movie_id=movie.pk)
    if not 1 <= score <= 10:
        messages.error(request, "Ratings must be between 1 and 10.")
        return redirect("movie_detail", movie_id=movie.pk)

    try:
        MovieRating.objects.update_or_create(
            user=request.user, movie=movie, defaults={"score": score}
        )
    except DatabaseError:
        logger.exception("Could not save movie rating because the rating table is unavailable.")
        messages.warning(
            request,
            "Ratings are temporarily unavailable while the database is being updated. Please try again shortly.",
        )
        return redirect("movie_detail", movie_id=movie.pk)
    record_user_activity(
        request.user, "movie_rated", f"Rated {movie.title}: {score}/10",
        metadata={"movie_id": movie.pk, "movie_title": movie.title[:200], "score": score},
    )
    messages.success(request, "Your rating has been saved.")
    return redirect("movie_detail", movie_id=movie.pk)


@login_required
def personalized_recommendations(request):
    """A personal discovery feed based on watchlist and movie ratings."""
    try:
        recommendations = get_personalized_recommendations(request.user, limit=24)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Personalized recommendations failed: %s", exc)
        recommendations = []
    return render(
        request,
        "movies/recommendations.html",
        {"recommendations": recommendations},
    )


def category_movies(request, slug):
    """Paginated list of movies in a category."""
    category = get_object_or_404(Category, slug=slug)

    movies = (
        TelegramMovie.objects
        .filter(category=category)
        .select_related("category", "channel")
        .order_by("-created_at")
    )

    paginator = Paginator(movies, 24)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "movies/category_movies.html",
        {
            "category": category,
            "movies": page_obj,
            "page_obj": page_obj,
        },
    )


@login_required
def watch_movie(request, movie_id):
    """
    'Watch Trailer' button handler.

    Strictly plays the *trailer* for the selected movie. It NEVER opens
    or streams the full movie — `download_movie` redirects users to the source post.
    """
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    trailer_url = _resolve_trailer_url(movie)

    if not trailer_url:
        messages.error(
            request,
            "Trailer is not available for this title yet.",
        )
        return redirect("movie_detail", movie_id=movie.id)

    if request.user.is_authenticated:
        record_user_activity(
            request.user, "trailer_played", f"Played trailer: {movie.title}",
            metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
        )
    return HttpResponseRedirect(trailer_url)

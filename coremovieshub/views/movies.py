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
    7. Verification flow
    8. Admin (staff-only) views
    9. Static pages (home / about / contact)
   10. Utilities
   11. Multiverse (cinematic universes)
"""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import re
from datetime import timedelta

import requests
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
    HttpResponse,
    HttpResponseRedirect,
    JsonResponse,
    StreamingHttpResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_GET
from django.utils import timezone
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
    MembershipVerification,
    MovieRating,
    TelegramDigestSubscription,
    TelegramChannel,
    TelegramMovie,
    TMDBMovie,
    UniverseMembership,
    WatchList,
)
from ..services.gemini_search import (
    parse_query_to_filters,
    rank_titles_with_gemini,
)
from ..services.recommendations import get_recommendations
from ..decorators import content_access_required
from ..services.personalized_recommendations import get_personalized_recommendations
from ..services.where_to_watch import get_watch_options
from ..services.telegram_upload import upload_video_to_channel
from ..services.universe_linker import auto_link_movie
from ..utils.log_sanitizer import sanitize_external_error
from ..telegram_utils import (
    check_telegram_membership,
    generate_verification_code,
)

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


def movie_detail(request, movie_id):
    """
    Movie detail page.

    Layout flow is defined in the template, but this view supplies
    everything the two main buttons need:

        * `trailer_url`       — used by 'Watch Trailer'
        * `download_available` — used by 'Download Movie'

    It also passes the movie's universe memberships so the template
    can render "Part of <Universe>" badges that link back to the
    multiverse pages.
    """
    movie = get_object_or_404(
        TelegramMovie.objects.select_related("category", "channel"),
        id=movie_id,
    )

    if request.user.is_authenticated:
        record_user_activity(
            request.user, "movie_viewed", f"Viewed movie: {movie.title}",
            metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
        )

    # Increment view counter (atomic)
    TelegramMovie.objects.filter(id=movie.id).update(views=F("views") + 1)
    movie.refresh_from_db(fields=["views"])

    # Recommendations are best-effort — never block the page
    try:
        recommendations = get_recommendations(movie, limit=8)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Recommendations failed for movie %s: %s", movie.id, exc)
        recommendations = []

    # Optional legal availability and user-specific rating data.
    try:
        watch_options = get_watch_options(movie)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Watch-provider lookup failed for movie %s: %s", movie.id, exc)
        watch_options = {
            "region": getattr(settings, "WATCH_PROVIDER_REGION", "IN"),
            "offers": [],
            "justwatch_url": "",
            "has_provider_data": False,
        }

    rating_summary, user_rating = _load_movie_rating_context(movie, request.user)

    # Trailer — movie's own field wins, TMDB is fallback.
    trailer_url = _resolve_trailer_url(movie)

    # Only show platform playback/download when MoviesHub has a direct media
    # file or a small legacy Telegram Bot API file that can be proxied here.
    download_available = movie.has_platform_media
    required_consent_version = getattr(settings, "CONTENT_ACCESS_CONSENT_VERSION", "1")
    content_access_granted = bool(
        request.user.is_authenticated
        and getattr(request.user, "content_access_consent", False)
        and getattr(request.user, "content_access_consent_version", "") == required_consent_version
    )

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

    return render(
        request,
        "movies/movie_detail.html",
        {
            "movie": movie,
            "is_verified": content_access_granted,  # Legacy template context alias.
            "content_access_granted": content_access_granted,
            "has_platform_media": download_available,
            "recommendations": recommendations,
            "watch_options": watch_options,
            "rating_average": rating_summary["average"],
            "rating_count": rating_summary["count"],
            "user_rating": user_rating,
            "sceneseek_url": settings.SCENESEEK_BASE_URL,
            "trailer_url": trailer_url,
            "download_available": download_available,
            "universes": universes,
        },
    )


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


def _safe_content_filename(movie, original_name=""):
    """Create a browser-safe filename while retaining the media extension."""
    extension = os.path.splitext(original_name or "")[1]
    safe_title = "".join(
        char if char.isalnum() or char in " ._-" else "_"
        for char in (movie.title or "movie")
    ).strip(" .") or "movie"
    return f"{safe_title}{extension[:12]}"


def _media_response_headers(response, filename, content_type, file_size, as_attachment):
    response["Content-Type"] = content_type
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=as_attachment,
        filename=filename,
    )
    response["Accept-Ranges"] = "bytes"
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["Pragma"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    if file_size is not None:
        response["Content-Length"] = str(file_size)
    return response


def _stored_media_response(request, movie, *, as_attachment=False):
    """Stream a FileField with HTTP byte-range support for HTML5 video seeking."""
    media = movie.content_file
    original_name = getattr(media, "name", "") or ""
    filename = _safe_content_filename(movie, original_name)
    content_type = mimetypes.guess_type(original_name)[0] or "application/octet-stream"

    try:
        # Ask the configured storage for the actual object size so stale
        # Telegram metadata cannot truncate an uploaded MoviesHub file.
        file_size = media.size
        if file_size is None:
            file_size = movie.file_size_bytes or 0
        file_handle = media.open("rb")
    except Exception as exc:  # storage-specific errors must not expose internals
        logger.exception("Could not open hosted media for movie %s (%s)", movie.pk, type(exc).__name__)
        return None

    range_header = request.headers.get("Range", "").strip()
    start = 0
    end = max(file_size - 1, 0)
    status_code = 200

    if range_header:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
        if not match or file_size <= 0:
            file_handle.close()
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{file_size}"
            response["Accept-Ranges"] = "bytes"
            return response

        range_start, range_end = match.groups()
        if range_start:
            start = int(range_start)
            end = int(range_end) if range_end else file_size - 1
        else:
            suffix_length = int(range_end or 0)
            if suffix_length <= 0:
                file_handle.close()
                response = HttpResponse(status=416)
                response["Content-Range"] = f"bytes */{file_size}"
                response["Accept-Ranges"] = "bytes"
                return response
            start = max(file_size - suffix_length, 0)
            end = file_size - 1

        if start >= file_size or end < start:
            file_handle.close()
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{file_size}"
            response["Accept-Ranges"] = "bytes"
            return response

        end = min(end, file_size - 1)
        status_code = 206

    try:
        file_handle.seek(start)
    except Exception as exc:
        file_handle.close()
        logger.warning("Storage backend does not support seeking movie %s (%s)", movie.pk, type(exc).__name__)
        return None

    remaining = end - start + 1

    def file_iterator():
        nonlocal remaining
        try:
            while remaining > 0:
                chunk = file_handle.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk
        finally:
            file_handle.close()

    response = StreamingHttpResponse(
        file_iterator(),
        status=status_code,
        content_type=content_type,
    )
    response["Content-Length"] = str(end - start + 1)
    if status_code == 206:
        response["Content-Range"] = f"bytes {start}-{end}/{file_size}"
    return _media_response_headers(
        response, filename, content_type, end - start + 1, as_attachment
    )


def _telegram_media_response(movie, *, as_attachment=False):
    """Legacy fallback for small Telegram Bot API files; never redirects users to Telegram."""
    token = str(getattr(settings, "TELEGRAM_BOT_TOKEN", "") or "").strip()
    if not token or not movie.telegram_file_id or not movie.can_download_from_website:
        return None

    try:
        meta = requests.get(
            f"https://api.telegram.org/bot{token}/getFile",
            params={"file_id": movie.telegram_file_id},
            timeout=15,
        )
        meta.raise_for_status()
        meta_json = meta.json() if meta.content else {}
        file_path = (meta_json.get("result") or {}).get("file_path")
        if not meta_json.get("ok") or not file_path:
            logger.warning("Telegram file unavailable for movie %s: %s", movie.pk, meta_json.get("description", "no file_path"))
            return None

        upstream = requests.get(
            f"https://api.telegram.org/file/bot{token}/{file_path}",
            stream=True,
            timeout=(10, 60),
        )
        upstream.raise_for_status()
    except requests.exceptions.RequestException as exc:
        logger.warning("Legacy Telegram media fetch failed for movie %s (%s): %s", movie.pk, type(exc).__name__, sanitize_external_error(exc, limit=300))
        return None

    filename = _safe_content_filename(movie, file_path)
    content_type = mimetypes.guess_type(file_path)[0] or upstream.headers.get("Content-Type", "application/octet-stream")

    def upstream_iterator():
        try:
            for chunk in upstream.iter_content(chunk_size=256 * 1024):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    response = StreamingHttpResponse(upstream_iterator(), content_type=content_type)
    content_length = upstream.headers.get("Content-Length")
    if content_length:
        response["Content-Length"] = content_length
    return _media_response_headers(
        response,
        filename,
        content_type,
        content_length,
        as_attachment,
    )


def _movie_media_response(request, movie, *, as_attachment=False):
    if movie.content_file:
        response = _stored_media_response(request, movie, as_attachment=as_attachment)
        if response is not None:
            return response

    # Legacy Telegram integration can still serve small files directly through
    # MoviesHub. Larger Telegram-only files must be uploaded to media storage.
    return _telegram_media_response(movie, as_attachment=as_attachment)


@login_required
@content_access_required
@require_GET
def stream_movie(request, movie_id):
    """Play a licensed MoviesHub media asset in the browser."""
    movie = get_object_or_404(TelegramMovie, pk=movie_id)
    response = _movie_media_response(request, movie, as_attachment=False)
    if response is None:
        messages.error(
            request,
            "This title does not have a MoviesHub-hosted media file yet. The team must attach the authorized video file in the admin panel.",
        )
        return redirect("movie_detail", movie_id=movie.pk)
    return response


@login_required
@content_access_required
@require_GET
def download_movie(request, movie_id):
    """Download a media asset through MoviesHub without a Telegram hand-off."""
    movie = get_object_or_404(TelegramMovie, pk=movie_id)
    response = _movie_media_response(request, movie, as_attachment=True)
    if response is None:
        messages.error(
            request,
            "This title does not have a MoviesHub-hosted media file yet. The team must attach the authorized video file in the admin panel.",
        )
        return redirect("movie_detail", movie_id=movie.pk)

    record_user_activity(
        request.user,
        "movie_download",
        f"Downloaded from MoviesHub: {movie.title}",
        metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
    )
    try:
        TelegramMovie.objects.filter(pk=movie.pk).update(downloads=F("downloads") + 1)
    except DatabaseError:
        logger.warning("Could not increment download counter for movie %s", movie.pk)
    return response


def website_download(request, movie_id):
    """Compatibility alias for the former website-download URL."""
    return download_movie(request, movie_id)


@login_required
def video_list(request):
    """Public movie library (paginated, filterable)."""
    movies = (
        TelegramMovie.objects
        .select_related("category", "channel")
        .order_by("-created_at")
    )

    query = request.GET.get("q", "").strip()
    if query:
        movies = movies.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(overview__icontains=query)
        )

    category_id = request.GET.get("category")
    if category_id:
        movies = movies.filter(category_id=category_id)

    paginator = Paginator(movies, 24)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "videos/video_list.html",
        {
            "movies": page_obj,
            "page_obj": page_obj,
            "categories": Category.objects.all().order_by("name"),
            "current_query": query,
            "current_category": category_id,
        },
    )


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

            # Semantic re-rank of the first 40 candidates
            if use_ai:
                candidates = list(movies_qs[:40])
                if len(candidates) > 1:
                    ordered_ids = rank_titles_with_gemini(
                        query,
                        [
                            {
                                "id": m.id,
                                "title": m.title,
                                "year": m.year,
                                "overview": m.overview,
                            }
                            for m in candidates
                        ],
                    )
                    if ordered_ids:
                        pos = {mid: i for i, mid in enumerate(ordered_ids)}
                        candidates.sort(key=lambda m: pos.get(m.id, 9999))
                        movies_qs = candidates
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
        },
    )


def _resolve_trailer_url(movie: TelegramMovie) -> str:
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

    # 3. Auto-fetch + cache.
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


@login_required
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
    or streams the full movie — that's `download_movie`'s job.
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

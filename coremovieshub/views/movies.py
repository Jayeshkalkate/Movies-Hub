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
import os
from urllib.parse import urlsplit
from datetime import timedelta
from time import monotonic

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
from django.urls import reverse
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
from ..services.telegram_accounts import can_access_telegram_content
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

    # Downloads stay inside MoviesHub. Larger files require a configured
    # self-hosted Telegram Bot API server; we never silently redirect users
    # to a Telegram channel post.
    # Keep the Download action visible to signed-in users even when the source
    # file is missing or exceeds the hosted Bot API limit. The endpoint reports
    # the precise reason instead of silently hiding the action.
    download_available = bool(movie.telegram_message_link)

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
def website_download(request, movie_id):
    """Stream an authorized Telegram file through MoviesHub in bounded chunks.

    In Local Bot API mode the file path exists on the Bot API service, not on
    the Django container. A private download gateway on that same filesystem
    opens the file and streams it to Django. Neither service loads the whole
    multi-gigabyte file into memory or stages a second copy on the web service.
    """
    if not can_access_telegram_content(request.user):
        messages.warning(request, "Your MoviesHub account access is paused. Contact the MoviesHub team for assistance.")
        return redirect("home")

    movie = get_object_or_404(TelegramMovie, id=movie_id)
    file_ids = movie.get_telegram_download_file_ids()
    if not file_ids:
        messages.error(request, "This title has no downloadable Telegram file attached yet.")
        return redirect("movie_detail", movie_id=movie.id)
    if len(file_ids) > 1:
        if not settings.TELEGRAM_LOCAL_API_ENABLED:
            messages.warning(
                request,
                "This title contains multiple Telegram parts. Enable MoviesHub's Local Bot API service to assemble and download them.",
            )
            return redirect("movie_detail", movie_id=movie.id)
        # Multi-part titles must use the background queue so the gateway can
        # prepare every ordered part before the browser starts the stream.
        return redirect("download_movie", movie_id=movie.id)

    token = settings.TELEGRAM_BOT_TOKEN
    range_header = request.headers.get("Range")
    request_headers = {"Accept-Encoding": "identity"}
    if range_header:
        request_headers["Range"] = range_header
    if request.headers.get("If-Range"):
        request_headers["If-Range"] = request.headers["If-Range"]

    try:
        if settings.TELEGRAM_LOCAL_API_ENABLED:
            if not settings.TELEGRAM_DOWNLOAD_GATEWAY_ENABLED:
                messages.error(
                    request,
                    "Large-file downloads are not configured yet. MoviesHub's private Telegram download gateway is unavailable.",
                )
                return redirect("movie_detail", movie_id=movie.id)

            upstream = requests.post(
                f"{settings.TELEGRAM_DOWNLOAD_GATEWAY_URL}/v1/download",
                json={"file_ids": file_ids},
                headers={
                    **request_headers,
                    "Authorization": f"Bearer {settings.TELEGRAM_DOWNLOAD_GATEWAY_TOKEN}",
                },
                stream=True,
                timeout=(15, 5700),
            )
        else:
            # Telegram's hosted Bot API is limited to 20 MB for getFile.
            if (
                movie.file_size_bytes is not None
                and movie.file_size_bytes > TelegramMovie.WEBSITE_DOWNLOAD_MAX_BYTES
            ):
                messages.warning(
                    request,
                    "This file is larger than the hosted Telegram Bot API limit. Configure MoviesHub's Local Bot API download service to download it here.",
                )
                return redirect("movie_detail", movie_id=movie.id)

            meta = requests.get(
                f"{settings.TELEGRAM_API_BASE_URL}/bot{token}/getFile",
                params={"file_id": movie.telegram_file_id},
                timeout=(15, 60),
            )
            meta.raise_for_status()
            meta_json = meta.json() if meta.content else {}
            file_path = (meta_json.get("result") or {}).get("file_path")
            if not meta_json.get("ok") or not file_path:
                logger.warning(
                    "Telegram getFile unavailable for movie %s: %s",
                    movie.id, meta_json.get("description", "no file_path"),
                )
                messages.error(request, "The Telegram file is currently unavailable for website download.")
                return redirect("movie_detail", movie_id=movie.id)

            upstream = requests.get(
                f"{settings.TELEGRAM_API_BASE_URL}/file/bot{token}/{file_path}",
                headers=request_headers,
                stream=True,
                timeout=(15, 300),
            )

        if upstream.status_code >= 400:
            status = upstream.status_code
            safe_description = "Telegram download gateway rejected the file request."
            try:
                payload = upstream.json()
                safe_description = payload.get("error") or payload.get("description") or safe_description
            except ValueError:
                pass
            upstream.close()
            logger.warning(
                "Telegram download upstream returned HTTP %s for movie %s: %s",
                status, movie.id, sanitize_external_error(safe_description, limit=300),
            )
            if status == 416:
                response = HttpResponse(status=416)
                content_range = upstream.headers.get("Content-Range")
                if content_range:
                    response["Content-Range"] = content_range
                return response
            messages.error(request, "The Telegram file is unavailable right now. Please retry the download later.")
            return redirect("movie_detail", movie_id=movie.id)

        safe_title = "".join(
            c if c.isalnum() or c in " ._-" else "_" for c in movie.title
        ).strip() or "movie"
        source_name = upstream.headers.get("X-Source-File-Name", "")
        extension = os.path.splitext(source_name)[1]
        if not extension or not extension[1:].isalnum() or len(extension) > 12:
            extension = ".mp4"
        filename = f"{safe_title}{extension}"

        def _stream():
            try:
                for chunk in upstream.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        yield chunk
            except requests.RequestException as exc:
                logger.warning(
                    "Telegram file stream interrupted for movie %s (%s)",
                    movie.id, type(exc).__name__,
                )
            finally:
                upstream.close()

        response = StreamingHttpResponse(
            _stream(),
            status=upstream.status_code,
            content_type=upstream.headers.get("Content-Type", "application/octet-stream"),
        )
        # Preserve byte-range metadata so browsers/download managers can resume
        # interrupted multi-GB transfers without restarting from byte zero.
        for header in ("Content-Length", "Content-Range", "Accept-Ranges", "ETag", "Last-Modified"):
            if upstream.headers.get(header):
                response[header] = upstream.headers[header]
        from urllib.parse import quote
        response["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
        response["Cache-Control"] = "private, no-store"
        response["X-Accel-Buffering"] = "no"

        try:
            TelegramMovie.objects.filter(id=movie.id).update(downloads=F("downloads") + 1)
        except DatabaseError:
            logger.warning("Could not increment download counter for movie %s", movie.id)
        return response

    except requests.exceptions.RequestException as exc:
        logger.warning(
            "Telegram download request failed (%s): %s",
            type(exc).__name__, sanitize_external_error(exc, limit=500),
        )
        messages.error(request, "Download failed because the Telegram download service could not be reached. Please retry later.")
        return redirect("movie_detail", movie_id=movie.id)
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "Website download failed (%s): %s",
            type(exc).__name__, sanitize_external_error(exc, limit=500),
        )
        messages.error(request, "Download failed. Please try again later.")
        return redirect("movie_detail", movie_id=movie.id)


@login_required
def video_list(request):
    """Public movie library (paginated, filterable)."""
    if not can_access_telegram_content(request.user):
        messages.warning(request, "Your MoviesHub account access is paused. Contact the MoviesHub team for assistance.")
        return redirect("home")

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
def download_movie(request, movie_id):
    """Open the exact Telegram source post; Telegram handles media delivery.

    This free-tier flow does not proxy or stage the media on Render. The
    configured post URL must be a Telegram link entered by an administrator.
    """
    if not can_access_telegram_content(request.user):
        messages.warning(request, "Your MoviesHub account access is paused. Contact the MoviesHub team for assistance.")
        return redirect("home")

    movie = get_object_or_404(TelegramMovie, id=movie_id)
    post_url = (movie.telegram_message_link or "").strip()
    parsed = urlsplit(post_url)
    allowed_hosts = {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}
    if parsed.scheme != "https" or parsed.hostname not in allowed_hosts or not parsed.path.strip("/"):
        messages.error(request, "A valid public Telegram post link has not been configured for this title yet.")
        return redirect("movie_detail", movie_id=movie.id)

    try:
        record_user_activity(
            request.user, "movie_download", f"Opened Telegram download: {movie.title}",
            metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
        )
        TelegramMovie.objects.filter(pk=movie.pk).update(downloads=F("downloads") + 1)
    except Exception:  # noqa: BLE001 - analytics must not block redirect
        logger.warning("Could not record Telegram post open for movie %s", movie.pk)

    return HttpResponseRedirect(post_url)


    """Start the browser download directly; the source transfer stays server-side."""
    if not can_access_telegram_content(request.user):
        messages.warning(request, "Your MoviesHub account access is paused. Contact the MoviesHub team for assistance.")
        return redirect("home")

    movie = get_object_or_404(TelegramMovie, id=movie_id)
    file_ids = movie.get_telegram_download_file_ids()
    if not file_ids:
        messages.error(request, "A downloadable Telegram file is not attached to this title yet.")
        return redirect("movie_detail", movie_id=movie.id)

    # In local mode, queue Telegram's file preparation in a private service.
    # This continues even if the progress tab is closed. Once the file is ready,
    # the browser starts a separate, resumable MoviesHub attachment download.
    if settings.TELEGRAM_LOCAL_API_ENABLED:
        if not settings.TELEGRAM_DOWNLOAD_GATEWAY_ENABLED:
            messages.error(
                request,
                "MoviesHub's private Telegram download service is not configured. Ask the administrator to finish the Local Bot API setup.",
            )
            return redirect("movie_detail", movie_id=movie.id)

        try:
            queued = requests.post(
                f"{settings.TELEGRAM_DOWNLOAD_GATEWAY_URL}/v1/download/jobs",
                json={"file_ids": file_ids},
                headers={"Authorization": f"Bearer {settings.TELEGRAM_DOWNLOAD_GATEWAY_TOKEN}"},
                timeout=(10, 30),
            )
            payload = queued.json() if queued.content else {}
            if queued.status_code != 202 or not payload.get("job_id"):
                error_code = payload.get("error", "download_service_rejected_request")
                logger.warning(
                    "Could not queue movie download %s: gateway status=%s error=%s",
                    movie.id, queued.status_code, error_code,
                )
                messages.error(
                    request,
                    "MoviesHub could not start this download right now. Please retry in a moment.",
                )
                return redirect("movie_detail", movie_id=movie.id)

            job_id = str(payload["job_id"])
            session_jobs = request.session.get("movieshub_download_jobs", {})
            if not isinstance(session_jobs, dict):
                session_jobs = {}
            session_jobs[job_id] = {
                "movie_id": movie.id,
                "user_id": request.user.pk,
            }
            # Keep the session bounded if the user starts many downloads.
            if len(session_jobs) > 25:
                session_jobs = dict(list(session_jobs.items())[-25:])
            request.session["movieshub_download_jobs"] = session_jobs

            record_user_activity(
                request.user, "movie_download", f"Queued download: {movie.title}",
                metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
            )
            return redirect(
                "download_job_progress",
                movie_id=movie.id,
                job_id=job_id,
            )
        except (requests.RequestException, ValueError) as exc:
            logger.warning(
                "Download queue request failed for movie %s (%s)",
                movie.id, type(exc).__name__,
            )
            messages.error(
                request,
                "MoviesHub's background download service could not be reached. Please retry later.",
            )
            return redirect("movie_detail", movie_id=movie.id)

    # Multi-part reassembly requires the Local Bot API background service.
    if len(file_ids) > 1 and not settings.TELEGRAM_LOCAL_API_ENABLED:
        messages.warning(
            request,
            "This title contains multiple Telegram parts. Enable MoviesHub's Local Bot API service to assemble and download them.",
        )
        return redirect("movie_detail", movie_id=movie.id)

    # The hosted API supports only small downloads. Large media requires the
    # explicitly enabled Local Bot API service and its private file gateway.
    if (
        movie.file_size_bytes is not None
        and movie.file_size_bytes > TelegramMovie.WEBSITE_DOWNLOAD_MAX_BYTES
    ):
        messages.warning(
            request,
            "This file is larger than 20 MB. MoviesHub's Local Bot API download service must be enabled for this file.",
        )
        return redirect("movie_detail", movie_id=movie.id)

    record_user_activity(
        request.user, "movie_download", f"Requested download: {movie.title}",
        metadata={"movie_id": movie.pk, "movie_title": movie.title[:200]},
    )
    return website_download(request, movie_id)


@login_required
def download_job_progress(request, movie_id, job_id):
    """Render a refreshable, session-protected page for a queued download."""
    if not can_access_telegram_content(request.user):
        messages.warning(request, "Your MoviesHub account access is paused. Contact the MoviesHub team for assistance.")
        return redirect("home")
    session_jobs = request.session.get("movieshub_download_jobs", {})
    job = session_jobs.get(str(job_id)) if isinstance(session_jobs, dict) else None
    if not job or job.get("user_id") != request.user.pk or job.get("movie_id") != movie_id:
        return redirect("movie_detail", movie_id=movie_id)

    movie = get_object_or_404(TelegramMovie, id=movie_id)
    return render(
        request,
        "movies/download_progress.html",
        {
            "movie": movie,
            "job_id": str(job_id),
            "status_url": reverse("download_job_status", kwargs={"job_id": job_id}),
            "file_url": reverse(
                "download_job_file",
                kwargs={"movie_id": movie.id, "job_id": job_id},
            ),
        },
    )


@login_required
def download_job_status(request, job_id):
    """Return progress for a background Telegram file-preparation job."""
    if not can_access_telegram_content(request.user):
        return JsonResponse({"error": "movieshub_access_paused"}, status=403)
    session_jobs = request.session.get("movieshub_download_jobs", {})
    job = session_jobs.get(str(job_id)) if isinstance(session_jobs, dict) else None
    if not job or job.get("user_id") != request.user.pk:
        return JsonResponse({"error": "download_job_not_found"}, status=404)

    try:
        response = requests.get(
            f"{settings.TELEGRAM_DOWNLOAD_GATEWAY_URL}/v1/download/jobs/{job_id}",
            headers={"Authorization": f"Bearer {settings.TELEGRAM_DOWNLOAD_GATEWAY_TOKEN}"},
            timeout=(5, 15),
        )
        payload = response.json() if response.content else {}
        return JsonResponse(payload, status=response.status_code)
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Download status lookup failed (%s)", type(exc).__name__)
        return JsonResponse({"error": "download_status_unavailable"}, status=503)


@login_required
def download_job_file(request, movie_id, job_id):
    """Stream a prepared file from the private gateway to the user's browser."""
    if not can_access_telegram_content(request.user):
        return HttpResponse("MoviesHub account access is paused.", status=403)
    session_jobs = request.session.get("movieshub_download_jobs", {})
    job = session_jobs.get(str(job_id)) if isinstance(session_jobs, dict) else None
    if not job or job.get("user_id") != request.user.pk or job.get("movie_id") != movie_id:
        return HttpResponse("Download job not found.", status=404)

    movie = get_object_or_404(TelegramMovie, id=movie_id)
    headers = {"Authorization": f"Bearer {settings.TELEGRAM_DOWNLOAD_GATEWAY_TOKEN}"}
    if request.headers.get("Range"):
        headers["Range"] = request.headers["Range"]
    if request.headers.get("If-Range"):
        headers["If-Range"] = request.headers["If-Range"]

    try:
        upstream = requests.get(
            f"{settings.TELEGRAM_DOWNLOAD_GATEWAY_URL}/v1/download/jobs/{job_id}/file",
            headers=headers,
            stream=True,
            timeout=(15, 5700),
        )
        if upstream.status_code >= 400:
            status = upstream.status_code
            upstream.close()
            error_response = HttpResponse(
                "The prepared file is not available. Return to the movie page and retry.",
                status=status if status in (404, 409, 416, 429) else 503,
            )
            if status == 416 and upstream.headers.get("Content-Range"):
                error_response["Content-Range"] = upstream.headers["Content-Range"]
            return error_response

        requested_name = os.path.basename((movie.download_filename or "").strip())
        if requested_name:
            safe_filename = "".join(
                char if char.isalnum() or char in " ._-" else "_" for char in requested_name
            ).strip()
            if not safe_filename or safe_filename in {".", ".."}:
                safe_filename = "movie.mp4"
            if not os.path.splitext(safe_filename)[1]:
                safe_filename += ".mp4"
        else:
            safe_title = "".join(
                char if char.isalnum() or char in " ._-" else "_" for char in movie.title
            ).strip() or "movie"
            source_name = upstream.headers.get("X-Source-File-Name", "")
            extension = os.path.splitext(source_name)[1]
            if not extension or not extension[1:].isalnum() or len(extension) > 12:
                extension = ".mp4"
            safe_filename = f"{safe_title}{extension}"
        from urllib.parse import quote
        def stream_prepared_file():
            try:
                for chunk in upstream.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        yield chunk
            except requests.RequestException as exc:
                logger.warning(
                    "Prepared download interrupted for movie %s (%s)",
                    movie.id, type(exc).__name__,
                )
            finally:
                upstream.close()

        response = StreamingHttpResponse(
            stream_prepared_file(),
            status=upstream.status_code,
            content_type=upstream.headers.get("Content-Type", "application/octet-stream"),
        )
        for header in ("Content-Length", "Content-Range", "Accept-Ranges", "ETag", "Last-Modified"):
            if upstream.headers.get(header):
                response[header] = upstream.headers[header]
        response["Content-Disposition"] = (
            f"attachment; filename*=UTF-8''{quote(safe_filename)}"
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Accel-Buffering"] = "no"
        try:
            TelegramMovie.objects.filter(id=movie.id).update(downloads=F("downloads") + 1)
        except DatabaseError:
            logger.warning("Could not increment download counter for movie %s", movie.id)
        return response
    except requests.RequestException as exc:
        logger.warning("Prepared download stream failed for movie %s (%s)", movie.id, type(exc).__name__)
        return HttpResponse("The download connection was interrupted. Retry the download.", status=503)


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

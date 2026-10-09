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
from django.db import OperationalError
from django.db.models import F, Q, Prefetch
from django.http import (
    HttpResponseRedirect,
    JsonResponse,
    StreamingHttpResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from telegram import Bot, Update

from .bot import get_application
from .forms import (
    CategoryForm,
    CustomUserChangeForm,
    CustomUserCreationForm,
    TelegramMovieEditForm,
    TelegramMovieUploadForm,
)
from .models import (
    Category,
    CinematicUniverse,
    MembershipVerification,
    TelegramChannel,
    TelegramMovie,
    TMDBMovie,
    UniverseMembership,
    WatchList,
)
from .services.gemini_search import (
    parse_query_to_filters,
    rank_titles_with_gemini,
)
from .services.recommendations import get_recommendations
from .services.telegram_upload import upload_video_to_channel
from .services.universe_linker import auto_link_movie
from .telegram_utils import (
    check_telegram_membership,
    generate_verification_code,
)

logger = logging.getLogger(__name__)


# ============================================================
# 1. TELEGRAM SINGLETON APPLICATION
# ============================================================
# The Telegram Application must be created once and reused across
# webhook requests. Creating it per-request breaks the underlying
# HTTP client and leaks memory.

_telegram_app = None


def get_telegram_app():
    """Return the singleton Telegram bot application."""
    global _telegram_app
    if _telegram_app is None:
        _telegram_app = get_application()
    return _telegram_app


# ============================================================
# 2. TELEGRAM WEBHOOK
# ============================================================

@csrf_exempt
@require_http_methods(["POST"])
def telegram_webhook(request):
    """
    Receive updates from Telegram.

    Telegram authenticates via the `X-Telegram-Bot-Api-Secret-Token`
    header set when the webhook was registered (set_webhook command).
    """
    secret_token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if secret_token != settings.TELEGRAM_SECRET:
        logger.warning("Webhook rejected: bad secret token")
        return JsonResponse({"error": "Unauthorized"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        logger.warning("Webhook received malformed JSON: %s", exc)
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    # One-line diagnostic — helpful but not spammy
    kind = next(iter(data.keys() - {"update_id"}), "unknown")
    logger.info("Webhook update: type=%s id=%s", kind, data.get("update_id"))

    try:
        app = get_telegram_app()
        update = Update.de_json(data, app.bot)
        async_to_sync(app.process_update)(update)
        return JsonResponse({"status": "ok"})
    except Exception as exc:  # noqa: BLE001
        logger.exception("Webhook processing failed: %s", exc)
        return JsonResponse(
            {"error": "Internal server error", "details": str(exc)},
            status=500,
        )


# ============================================================
# 3. PLAYBACK / DOWNLOAD
# ============================================================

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

    return HttpResponseRedirect(trailer_url)


@login_required
def download_movie(request, movie_id):
    """
    'Download Movie' button handler.

    Routes the user straight to the movie content that lives in our
    Telegram group, without ever asking them to open Telegram and search
    for it manually.

    Priority:
      1. Stream the real Telegram file through our server, when a bot
         `file_id` exists and the file is <= 2 GB.
      2. Otherwise hand off directly to the movie's Telegram message
         link — that link opens the *specific post*, not the group
         search page, so no browsing is required.
    """
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    # 1. Inline streaming, when we can (real Bot API file_id + small file)
    if movie.can_download_from_website and movie.telegram_file_id:
        return redirect("website_download", movie_id=movie.id)

    # 2. Deep-link straight to the specific Telegram post
    if movie.telegram_message_link:
        # Count the download intent (best-effort)
        TelegramMovie.objects.filter(id=movie.id).update(
            downloads=F("downloads") + 1
        )
        return HttpResponseRedirect(movie.telegram_message_link)

    messages.error(
        request,
        "Download source is not available for this title yet.",
    )
    return redirect("movie_detail", movie_id=movie.id)


@login_required
def website_download(request, movie_id):
    """
    Stream a file ≤ 2 GB from Telegram's servers through our server.

    Falls back gracefully:
      * no bot `file_id` (e.g. a backfilled title) → Telegram post
      * file > 2 GB                                → Telegram post
    """
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    # No bot file_id — backfilled or legacy movie. Use the post link.
    if not movie.telegram_file_id:
        if movie.telegram_message_link:
            return HttpResponseRedirect(movie.telegram_message_link)
        messages.error(request, "Download file is not available.")
        return redirect("movie_detail", movie_id=movie.id)

    # File too large to relay through the app. Use the post link.
    if not movie.can_download_from_website:
        if movie.telegram_message_link:
            return HttpResponseRedirect(movie.telegram_message_link)
        messages.warning(
            request,
            "This file is larger than 2 GB and can only be downloaded via Telegram.",
        )
        return redirect("movie_detail", movie_id=movie.id)

    try:
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        telegram_file = async_to_sync(bot.get_file)(movie.telegram_file_id)

        download_url = (
            f"https://api.telegram.org/file/bot"
            f"{settings.TELEGRAM_BOT_TOKEN}/"
            f"{telegram_file.file_path}"
        )

        upstream = requests.get(download_url, stream=True, timeout=30)
        upstream.raise_for_status()

        # Safe filename — strip anything the browser would choke on
        safe_title = "".join(
            c if c.isalnum() or c in " ._-" else "_" for c in movie.title
        ).strip() or "movie"

        response = StreamingHttpResponse(
            upstream.iter_content(chunk_size=64 * 1024),
            content_type="application/octet-stream",
        )
        response["Content-Disposition"] = f'attachment; filename="{safe_title}.mp4"'
        response["X-Accel-Buffering"] = "no"  # nginx-friendly

        # Count the download (best-effort; ignore failure)
        TelegramMovie.objects.filter(id=movie.id).update(
            downloads=F("downloads") + 1
        )

        return response

    except requests.exceptions.RequestException as exc:
        logger.warning("Telegram download request failed: %s", exc)
        messages.error(request, "Download failed. Please try again later.")
        return redirect("movie_detail", movie_id=movie.id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Website download failed: %s", exc)
        messages.error(request, "Download failed. Please try again later.")
        return redirect("movie_detail", movie_id=movie.id)


# ============================================================
# 4. MOVIE BROWSING
# ============================================================

@login_required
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

    verification, _ = MembershipVerification.objects.get_or_create(
        user=request.user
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

    # Trailer — movie's own field wins, TMDB is fallback.
    trailer_url = _resolve_trailer_url(movie)

    # Download is available if either the Telegram post link exists
    # or we have a bot file_id we can stream.
    download_available = bool(
        movie.telegram_message_link
        or (movie.telegram_file_id and movie.can_download_from_website)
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
            "is_verified": verification.membership_status,
            "recommendations": recommendations,
            "trailer_url": trailer_url,
            "download_available": download_available,
            "universes": universes,
        },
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


# ============================================================
# 5. WATCHLIST
# ============================================================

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
def add_to_watchlist(request, movie_id):
    movie = get_object_or_404(TelegramMovie, id=movie_id)
    _, created = WatchList.objects.get_or_create(user=request.user, movie=movie)

    if created:
        messages.success(request, f"Added “{movie.title}” to your watchlist.")
    else:
        messages.info(request, f"“{movie.title}” is already in your watchlist.")

    return redirect("movie_detail", movie_id=movie.id)


@login_required
def remove_from_watchlist(request, movie_id):
    WatchList.objects.filter(user=request.user, movie_id=movie_id).delete()
    messages.success(request, "Removed from your watchlist.")
    return redirect("my_watchlist")


# ============================================================
# 6. ACCOUNT / PROFILE
# ============================================================

def register(request):
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Registration successful!")
            return redirect("home")
    else:
        form = CustomUserCreationForm()

    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    verification, _ = MembershipVerification.objects.get_or_create(
        user=request.user
    )
    return render(
        request,
        "accounts/profile.html",
        {"verification": verification, "is_verified": verification.membership_status},
    )


@login_required
def edit_profile(request):
    if request.method == "POST":
        form = CustomUserChangeForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect("profile")
    else:
        form = CustomUserChangeForm(instance=request.user)

    return render(request, "accounts/edit_profile.html", {"form": form})


# ============================================================
# 7. TELEGRAM VERIFICATION
# ============================================================

@login_required
def verify_telegram(request):
    """
    Render the verification instructions page.

    The verification code is regenerated ONLY if it doesn't already
    exist — refreshing the page must not invalidate the bot link that
    the user has already opened.
    """
    verification, created = MembershipVerification.objects.get_or_create(
        user=request.user
    )

    if verification.membership_status:
        messages.info(request, "You are already verified!")
        return redirect("video_list")

    # Only generate a fresh code when one doesn't exist yet
    if not verification.verification_code:
        generate_verification_code(request.user)
        # Re-read — generate_verification_code saves it
        verification.refresh_from_db(fields=["verification_code"])
        code = verification.verification_code
    else:
        code = verification.verification_code

    bot_username = settings.TELEGRAM_BOT_USERNAME
    telegram_deep_link = f"https://t.me/{bot_username}?start=verify_{code}"

    return render(
        request,
        "telegram/verify.html",
        {
            "telegram_deep_link": telegram_deep_link,
            "channel_url": getattr(settings, "TELEGRAM_CHANNEL_URL", ""),
            "is_verified": verification.membership_status,
        },
    )


@login_required
def check_verification(request):
    """
    Verify endpoint.

    Behaviour:
      * AJAX request (X-Requested-With: XMLHttpRequest) → always JSON.
        This is the branch that `check_status.html` polls against.
      * Non-AJAX GET → friendly redirect.
    """
    verification, _ = MembershipVerification.objects.get_or_create(
        user=request.user
    )

    # ─── AJAX branch must come FIRST ───
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({
            "verified": verification.membership_status,
            "telegram_id": verification.telegram_id or None,
        })

    # ─── Regular browser visit ───
    if verification.membership_status:
        messages.success(request, "You are already verified! Enjoy the videos.")
        return redirect("video_list")

    messages.warning(
        request,
        "You are not verified yet. Please join the Telegram channel and verify.",
    )
    return redirect("verify_telegram")


@login_required
def join_channel(request, movie_id):
    """
    Require channel membership before allowing a specific download.

    NOTE: `check_telegram_membership` is an async function and must be
    called through `async_to_sync`, otherwise it returns a truthy
    coroutine object and every check silently passes.
    """
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    verification = (
        MembershipVerification.objects
        .filter(user=request.user, membership_status=True)
        .first()
    )
    if not verification or not verification.telegram_id:
        messages.warning(request, "Please verify your Telegram account first.")
        return redirect("verify_telegram")

    if request.method == "POST":
        try:
            is_member = async_to_sync(check_telegram_membership)(
                int(verification.telegram_id),
                movie.channel.chat_id,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "join_channel: check_telegram_membership failed: %s", exc
            )
            is_member = False

        if is_member:
            messages.success(request, "Verification successful.")
            return redirect("download_movie", movie_id=movie.id)

        messages.error(request, "Please join the channel first.")

    return render(
        request,
        "telegram/join_channel.html",
        {"movie": movie},
    )


# ============================================================
# 8. ADMIN (STAFF-ONLY) VIEWS
# ============================================================

@staff_member_required
def admin_dashboard(request):
    stats = {
        "total_movies": TelegramMovie.objects.count(),
        "total_categories": Category.objects.count(),
        "total_channels": TelegramChannel.objects.count(),
        "total_universes": CinematicUniverse.objects.count(),
        "verified_users": MembershipVerification.objects.filter(
            membership_status=True
        ).count(),
        "latest_movies": (
            TelegramMovie.objects
            .select_related("category")
            .order_by("-created_at")[:10]
        ),
        "top_movies": TelegramMovie.objects.order_by("-views")[:10],
        "unverified_users": MembershipVerification.objects.filter(
            membership_status=False
        ).count(),
    }
    return render(request, "dashboard/admin_dashboard.html", stats)


@staff_member_required
def movie_management(request):
    movies = (
        TelegramMovie.objects
        .select_related("category", "channel")
        .order_by("-created_at")
    )

    # Optional filters
    q = request.GET.get("q", "").strip()
    if q:
        movies = movies.filter(title__icontains=q)

    category_id = request.GET.get("category")
    if category_id:
        movies = movies.filter(category_id=category_id)

    paginator = Paginator(movies, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "admin/movie_management.html",
        {
            "movies": page_obj,
            "page_obj": page_obj,
            "categories": Category.objects.all().order_by("name"),
        },
    )


@staff_member_required
def edit_movie(request, movie_id):
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    if request.method == "POST":
        form = TelegramMovieEditForm(
            request.POST, request.FILES, instance=movie
        )
        if form.is_valid():
            saved = form.save()
            # Title/year may have changed → try to re-link it into the
            # correct multiverse. Safe to call any time.
            try:
                auto_link_movie(saved)
            except Exception:
                logger.exception("auto_link_movie failed on edit for %s", saved.pk)
            messages.success(request, "Movie updated successfully.")
            return redirect("movie_management")
    else:
        form = TelegramMovieEditForm(instance=movie)

    return render(
        request,
        "admin/edit_movie.html",
        {"form": form, "movie": movie},
    )


@staff_member_required
def delete_movie(request, movie_id):
    movie = get_object_or_404(TelegramMovie, id=movie_id)

    if request.method == "POST":
        movie.delete()
        messages.success(request, "Movie deleted successfully.")
        return redirect("movie_management")

    return render(
        request,
        "admin/delete_movie.html",
        {"movie": movie},
    )


@staff_member_required
def upload_movie(request):
    if request.method == "POST":
        form = TelegramMovieUploadForm(request.POST, request.FILES)

        if form.is_valid():
            category = form.cleaned_data["category"]

            try:
                channel = TelegramChannel.objects.get(category=category)
            except TelegramChannel.DoesNotExist:
                messages.error(
                    request,
                    f"No Telegram channel configured for "
                    f"category '{category.name}'.",
                )
                return redirect("upload_movie")

            caption = (
                f"{form.cleaned_data['title']}\n"
                f"Year: {form.cleaned_data.get('year', 'N/A')}\n"
                f"Quality: {form.cleaned_data.get('quality', 'N/A')}"
            )

            try:
                sent_message = async_to_sync(upload_video_to_channel)(
                    file_obj=request.FILES["movie_file"],
                    chat_id=channel.chat_id,
                    caption=caption,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Telegram upload failed")
                messages.error(request, f"Telegram upload failed: {exc}")
                return redirect("upload_movie")

            movie = form.save(commit=False)
            movie.channel = channel
            movie.telegram_message_id = sent_message.message_id

            # Capture file_id from either video or document
            if sent_message.video:
                movie.telegram_file_id = sent_message.video.file_id
                if sent_message.video.file_size:
                    movie.file_size = f"{round(sent_message.video.file_size / (1024 ** 3), 2)} GB"
                    movie.file_size_bytes = sent_message.video.file_size
            elif sent_message.document:
                movie.telegram_file_id = sent_message.document.file_id
                if sent_message.document.file_size:
                    movie.file_size = f"{round(sent_message.document.file_size / (1024 ** 3), 2)} GB"
                    movie.file_size_bytes = sent_message.document.file_size

            # Build the t.me/c/... link
            chat_link_part = str(channel.chat_id)
            if chat_link_part.startswith("-100"):
                chat_link_part = chat_link_part[4:]

            movie.telegram_message_link = (
                f"https://t.me/c/{chat_link_part}/{sent_message.message_id}"
            )
            movie.save()

            # Same auto-distribution the bot uses: no manual multiverse
            # linking step needed for titles already in the registry.
            try:
                auto_link_movie(movie)
            except Exception:
                logger.exception("auto_link_movie failed for upload %s", movie.pk)

            messages.success(
                request, f"Movie '{movie.title}' uploaded successfully!"
            )
            return redirect("admin_dashboard")

    else:
        form = TelegramMovieUploadForm()

    return render(request, "admin/upload_movie.html", {"form": form})


@staff_member_required
def add_category(request):
    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                f'Category "{form.cleaned_data["name"]}" added successfully!',
            )
            return redirect("add_category")
    else:
        form = CategoryForm()

    categories = Category.objects.all().order_by("name")
    return render(
        request,
        "categories/add_category.html",
        {"form": form, "categories": categories},
    )


# ============================================================
# 9. STATIC PAGES
# ============================================================

def home(request):
    """
    Home page. Resilient to DB outages so the marketing page still
    renders even if Postgres is temporarily unavailable.
    """
    latest_movies: list = []
    featured_movies: list = []
    categories: list = []
    featured_universes: list = []
    is_verified = False

    try:
        latest_movies = list(
            TelegramMovie.objects
            .select_related("category", "channel")
            .order_by("-created_at")[:12]
        )
        featured_movies = list(
            TelegramMovie.objects
            .select_related("category", "channel")
            .filter(is_featured=True)[:8]
        )
        categories = list(Category.objects.all().order_by("name"))
        featured_universes = list(
            CinematicUniverse.objects
            .filter(is_featured=True)
            .order_by("name")[:6]
        )

        if request.user.is_authenticated:
            verification, _ = MembershipVerification.objects.get_or_create(
                user=request.user
            )
            is_verified = verification.membership_status

    except OperationalError as exc:
        logger.exception("Home page DB error: %s", exc)
        # Fall through to empty defaults

    return render(
        request,
        "home/home.html",
        {
            "latest_movies": latest_movies,
            "featured_movies": featured_movies,
            "categories": categories,
            "featured_universes": featured_universes,
            "is_verified": is_verified,
        },
    )


def about(request):
    return render(request, "home/about.html")


def contact(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        email = request.POST.get("email", "").strip()
        subject = request.POST.get("subject", "").strip()
        message = request.POST.get("message", "").strip()

        if not (name and email and subject and message):
            messages.error(request, "Please fill in all fields.")
            return redirect("contact")

        full_message = (
            f"Name: {name}\n"
            f"Email: {email}\n\n"
            f"Message:\n{message}"
        )

        recipient = getattr(settings, "CONTACT_EMAIL", None) or settings.EMAIL_HOST_USER

        try:
            send_mail(
                subject=f"MoviesHub Contact: {subject}",
                message=full_message,
                from_email=settings.EMAIL_HOST_USER,
                recipient_list=[recipient],
                fail_silently=False,
            )
            messages.success(request, "Your message has been sent successfully!")
        except Exception as exc:  # noqa: BLE001
            logger.exception("Contact form email failed: %s", exc)
            messages.error(
                request,
                "Failed to send message. Please try again later.",
            )

        return redirect("contact")

    # Context for the GET branch (contact info panel)
    def _setting(name: str, default: str = "") -> str:
        return getattr(settings, name, default) or default

    return render(
        request,
        "home/contact.html",
        {
            "contact_email": _setting("CONTACT_EMAIL", "support@movieshub.com"),
            "contact_instagram": _setting("CONTACT_INSTAGRAM"),
            "contact_linkedin": _setting("CONTACT_LINKEDIN"),
            "contact_github": _setting("CONTACT_GITHUB"),
            "contact_portfolio": _setting("CONTACT_PORTFOLIO"),
            "contact_bot_url": _setting("CONTACT_BOT_URL"),
            "contact_group_url": _setting("CONTACT_GROUP_URL"),
            "contact_channel_url": _setting("CONTACT_CHANNEL_URL"),
        },
    )


# ============================================================
# 10. UTILITIES (kept for backwards compatibility)
# ============================================================

def verification_expired(verification: MembershipVerification) -> bool:
    """Return True if the verification is older than 7 days."""
    if not verification.verified_at:
        return True
    return (timezone.now() - verification.verified_at) > timedelta(days=7)


# ============================================================
# 11. MULTIVERSE
# ============================================================

@login_required
def multiverse_list(request):
    """
    Grid of every cinematic universe.

    Uses prefetch_related for both memberships *and* each membership's
    linked movie so the template can render mini-posters, watch counts
    and "available / total" badges without N+1 queries. Featured
    universes float to the top; the rest are alphabetical.

    Universes with no backdrop are given a fallback image from the
    first linked movie so the grid never renders empty cards.
    """
    universes = list(
        CinematicUniverse.objects
        .prefetch_related(
            Prefetch(
                "memberships",
                queryset=UniverseMembership.objects
                .select_related("movie")
                .order_by("watch_order", "year", "title"),
            ),
        )
        .order_by("name")
    )

    # Compute a per-universe hero image (backdrop → banner → poster)
    # so the template doesn't need to duplicate the fallback logic.
    universe_cards = []
    for u in universes:
        memberships = list(u.memberships.all())
        available = sum(1 for m in memberships if m.movie_id)
        total = len(memberships)

        hero = u.backdrop_url or ""
        if not hero:
            for m in memberships:
                if m.movie and (m.movie.banner or m.movie.poster):
                    hero = m.movie.banner or m.movie.poster
                    break

        universe_cards.append({
            "universe": u,
            "hero_image": hero,
            "available": available,
            "total": total,
        })

    featured = [c for c in universe_cards if c["universe"].is_featured]
    others = [c for c in universe_cards if not c["universe"].is_featured]

    return render(
        request,
        "multiverse/multiverse_list.html",
        {
            "featured_cards": featured,
            "other_cards": others,
            "total_universes": len(universe_cards),
        },
    )


@login_required
def multiverse_detail(request, slug):
    """
    One cinematic universe, with all titles in canonical watch order.

    Memberships include their `movie` FK (and that movie's category
    and channel) so the template can render inline 'View movie' links,
    posters and 'coming soon' placeholders for un-uploaded titles.

    A hero banner is drawn from `universe.backdrop_url` first; if that
    is blank (e.g. the universe is brand-new and no linked movie has
    artwork yet), we fall back to the first available membership's
    banner/poster so the page never renders an empty header.
    """
    universe = get_object_or_404(
        CinematicUniverse.objects.prefetch_related(
            Prefetch(
                "memberships",
                queryset=UniverseMembership.objects
                .select_related("movie", "movie__category", "movie__channel")
                .order_by("watch_order", "year", "title"),
            ),
        ),
        slug=slug,
    )

    memberships = list(universe.memberships.all())
    available_count = sum(1 for m in memberships if m.movie_id)
    total_count = len(memberships)

    # Fallback banner — never render an empty hero.
    hero_image = universe.backdrop_url or ""
    if not hero_image:
        for m in memberships:
            if m.movie:
                hero_image = m.movie.banner or m.movie.poster or ""
                if hero_image:
                    break

    # Next/last available membership for "continue watching" style nav.
    next_up = next((m for m in memberships if m.movie_id), None)

    return render(
        request,
        "multiverse/multiverse_detail.html",
        {
            "universe": universe,
            "memberships": memberships,
            "available_count": available_count,
            "total_count": total_count,
            "hero_image": hero_image,
            "next_up": next_up,
        },
    )


# ============================================================
# HEALTH CHECK (Render + wake-up loader page)
# ============================================================
def healthz(request):
    """DB-free health check.

    The CORS header lets the static loader page (another origin) read the answer;
    while the service is asleep Render replies without it, so the loader keeps waiting.
    """
    response = JsonResponse({"status": "ok"})
    response["Access-Control-Allow-Origin"] = "*"
    response["Cache-Control"] = "no-store"
    return response

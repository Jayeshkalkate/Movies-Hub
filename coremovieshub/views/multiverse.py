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
from django.db.models import F, Q, Prefetch, Avg, Count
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

from ..bot import get_application
from ..forms import (
    CategoryForm,
    CustomUserChangeForm,
    CustomUserCreationForm,
    TelegramMovieEditForm,
    TelegramMovieUploadForm,
)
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
from ..services.personalized_recommendations import get_personalized_recommendations
from ..services.where_to_watch import get_watch_options
from ..services.telegram_upload import upload_video_to_channel
from ..services.universe_linker import auto_link_movie
from ..telegram_utils import (
    check_telegram_membership,
    generate_verification_code,
)

logger = logging.getLogger(__name__)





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

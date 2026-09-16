# coremovieshub/services/universe_linker.py
"""
Automatic cinematic-universe linking.

This is the piece that makes the /multiverse/ pages self-maintaining:
whenever a TelegramMovie is created or updated — whether that's from a
Telegram channel forward, a manual web-CMS upload, or a historical
backfill import — `auto_link_movie()` checks it against the universe
registry (`coremovieshub.universe_data.UNIVERSES`) and, on a confident
match, automatically:

    1. creates the CinematicUniverse row if it doesn't exist yet
       (so you don't have to run `seed_universes` first), and
    2. creates/updates the UniverseMembership row that links the title
       to this movie, in its correct watch order.

So forwarding "Baahubali The Beginning (2015)", then "Baahubali The
Conclusion (2017)", then "Baahubali The Lost Legends (2017)" to your
Telegram channel — one at a time, in any order — is all it takes for
the "Baahubali Universe" card to appear on /multiverse/ with all three
titles slotted in, automatically.

Matching is fuzzy on purpose (real captions rarely match the canonical
title character-for-character — quality tags, language tags, missing
punctuation, etc.), but it's deliberately conservative: a title-only
match needs to be near-exact, while a looser fuzzy match is only
trusted when the release year also lines up. That combination is what
stops "Baahubali: The Beginning" from ever being confused with
"Baahubali: The Conclusion".

Call `auto_link_movie(movie)` right after any TelegramMovie is saved.
It never raises — failures are logged and swallowed so a bad match (or
a bug here) can never break an upload.
"""
from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher
from typing import NamedTuple, Optional

from django.db import transaction
from django.utils.text import slugify

from coremovieshub.models import CinematicUniverse, TelegramMovie, UniverseMembership
from coremovieshub.universe_data import UNIVERSES

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------
# Tuning knobs
# ---------------------------------------------------------------------
# How many years apart a movie's year and the registry's year can be and
# still count as "the same release" (release-date drift, wrong TMDB pick,
# region-specific release dates, etc.)
YEAR_TOLERANCE = 1

# Minimum title-similarity score (0-1) required to accept a match...
SCORE_WITH_YEAR = 0.60      # ...when the year also lines up
SCORE_WITHOUT_YEAR = 0.85   # ...when there's no year to cross-check


def _normalize(text: str) -> str:
    """Lowercase, strip punctuation/separators, collapse whitespace."""
    text = (text or "").lower()
    text = re.sub(r"[:\-–—'’.,!()\[\]{}]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _title_score(a: str, b: str) -> float:
    """Similarity score between two titles, 0.0 (no match) to 1.0 (identical)."""
    na, nb = _normalize(a), _normalize(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ratio = SequenceMatcher(None, na, nb).ratio()
    tokens_a, tokens_b = set(na.split()), set(nb.split())
    if tokens_a and tokens_b and (tokens_a.issubset(tokens_b) or tokens_b.issubset(tokens_a)):
        # One title's words are a full subset of the other's — e.g. a
        # caption with extra language/quality tags stripped out already.
        ratio = max(ratio, 0.9)
    return ratio


class UniverseMatch(NamedTuple):
    score: float
    year_ok: bool
    spec: dict
    title: str
    year: Optional[int]
    character: str
    notes: str
    watch_order: int


def find_best_match(title: str, year: Optional[int] = None) -> Optional[UniverseMatch]:
    """
    Search the universe registry for the best match for a (title, year)
    pair. Returns None if nothing clears the confidence bar.
    """
    if not title:
        return None

    best: Optional[UniverseMatch] = None

    for spec in UNIVERSES:
        for order, (spec_title, spec_year, character, notes) in enumerate(spec["titles"], start=1):
            score = _title_score(title, spec_title)
            if score <= 0:
                continue

            if year is not None and spec_year is not None:
                # Both years are known — if they disagree by more than the
                # tolerance, this is almost certainly a *different* title
                # that happens to share the same (often short/generic) name
                # — e.g. some other "War" from 2013 vs. the YRF "War"
                # (2019). Reject outright rather than falling back to a
                # title-only match.
                if abs(year - spec_year) > YEAR_TOLERANCE:
                    continue
                year_ok = True
                threshold = SCORE_WITH_YEAR
            else:
                # No year to cross-check on one or both sides — require a
                # near-exact title match instead.
                year_ok = False
                threshold = SCORE_WITHOUT_YEAR

            if score < threshold:
                continue

            candidate = UniverseMatch(score, year_ok, spec, spec_title, spec_year, character, notes, order)
            # Prefer a year-confirmed match over a title-only one; within
            # the same tier, prefer the higher title score.
            if best is None or (candidate.year_ok, candidate.score) > (best.year_ok, best.score):
                best = candidate

    return best


def get_or_create_universe(spec: dict) -> CinematicUniverse:
    """Create (or refresh) the CinematicUniverse row for a registry spec."""
    defaults = {
        "name": spec["name"],
        "studio": spec.get("studio", ""),
        "accent_color": spec.get("accent_color", "#e50914"),
        "is_featured": spec.get("is_featured", False),
        "description": spec.get("description", ""),
    }
    # Only touch logo_url/backdrop_url when the registry explicitly sets
    # one — otherwise leave whatever is already on the row alone. This
    # matters once `ensure_universe_backdrop()` (below) has derived a
    # banner from a linked movie's own artwork: a later re-run of this
    # function (e.g. the next movie in the same universe gets linked)
    # must not wipe that back out to null.
    if spec.get("logo_url"):
        defaults["logo_url"] = spec["logo_url"]
    if spec.get("backdrop_url"):
        defaults["backdrop_url"] = spec["backdrop_url"]

    universe, _ = CinematicUniverse.objects.update_or_create(
        slug=slugify(spec["name"]),
        defaults=defaults,
    )
    return universe


def ensure_universe_backdrop(universe: CinematicUniverse) -> None:
    """
    Give the universe a cinematic banner if it doesn't have one yet, by
    borrowing the banner (or poster, as a fallback) already stored on one
    of its own linked movies — the same TMDB-sourced artwork shown on
    that movie's own details page. Never overwrites a banner that's
    already set (manually or previously derived).
    """
    if universe.backdrop_url:
        return

    candidates = (
        universe.memberships
        .filter(movie__isnull=False)
        .order_by("watch_order")
        .select_related("movie")
    )

    image = None
    for membership in candidates:
        movie = membership.movie
        if getattr(movie, "banner", None):
            image = movie.banner
            break
    if not image:
        for membership in candidates:
            movie = membership.movie
            if getattr(movie, "poster", None):
                image = movie.poster
                break

    if image:
        universe.backdrop_url = image
        universe.save(update_fields=["backdrop_url"])


def auto_link_movie(movie: TelegramMovie) -> Optional[UniverseMembership]:
    """
    Try to match `movie` against the universe registry and, if confident,
    create/update the CinematicUniverse + UniverseMembership rows so it
    shows up automatically on the /multiverse/ pages.

    Safe to call after every save: idempotent, and never raises.
    """
    try:
        match = find_best_match(movie.title, movie.year)
        if not match:
            return None

        with transaction.atomic():
            universe = get_or_create_universe(match.spec)

            existing = UniverseMembership.objects.filter(
                universe=universe, title=match.title, year=match.year,
            ).first()

            # Don't let a fresh (possibly coincidental) match silently
            # steal a slot that's already correctly linked to a different
            # movie — e.g. a duplicate/reposted file. Log and leave it.
            if existing and existing.movie_id and existing.movie_id != movie.pk:
                logger.info(
                    "Universe slot '%s' #%s already linked to movie id=%s — "
                    "not overwriting with movie id=%s (%r).",
                    universe.name, match.watch_order, existing.movie_id,
                    movie.pk, movie.title,
                )
                return existing

            membership, created = UniverseMembership.objects.update_or_create(
                universe=universe,
                title=match.title,
                year=match.year,
                defaults={
                    "watch_order": match.watch_order,
                    "character_name": match.character,
                    "notes": match.notes,
                    "movie": movie,
                },
            )

            ensure_universe_backdrop(universe)

        logger.info(
            "Universe auto-link: %r (%s) -> %s #%s [%s] (score=%.2f, year_ok=%s)",
            movie.title, movie.year, universe.name, match.watch_order,
            "created" if created else "updated", match.score, match.year_ok,
        )
        return membership

    except Exception:
        logger.exception(
            "Universe auto-link failed for movie id=%s title=%r",
            getattr(movie, "pk", None), getattr(movie, "title", None),
        )
        return None


def relink_all() -> dict:
    """
    Re-scan every TelegramMovie in the database against the registry.

    Useful right after adding a new universe to `universe_data.py` (to
    pick up titles that were already uploaded before the universe
    existed), or after tweaking the matcher. Safe to run any time.
    """
    checked = 0
    linked = 0
    for movie in TelegramMovie.objects.all().only("id", "title", "year"):
        checked += 1
        if auto_link_movie(movie):
            linked += 1
    return {"checked": checked, "linked": linked}

# coremovieshub/services/universe_linker.py
"""
Automatic cinematic-universe linking.

This is the piece that makes the /multiverse/ pages self-maintaining:
whenever a TelegramMovie is created or updated — whether that's from a
Telegram channel forward, a manual web-CMS upload, or a historical
backfill import — `auto_link_movie()` checks it against the universe
registry (`coremovieshub.universe_data.UNIVERSES`) and, on every
confident match, automatically:

    1. creates the CinematicUniverse row if it doesn't exist yet
       (so you don't have to run `seed_universes` first), and
    2. creates/updates the UniverseMembership row that links the title
       to this movie, in its correct watch order.

A single movie may belong to more than one universe (for example, a
crossover title), so `find_all_matches()` returns *every* registry
entry a movie confidently matches, and `auto_link_movie()` links it
into all of them in one pass. This is what makes the /multiverse/
pages "just work" even when a film sits in multiple sagas.

KGF specifically
----------------
The registry's KGF Cinematic Universe lists:

    KGF: Chapter 1 (2018)
    KGF: Chapter 2 (2022)
    Salaar: Part 1 - Ceasefire (2023)

Real captions often arrive as "KGF Chapter 1", "KGF Chapter 2 Hindi
1080p", "K.G.F: Chapter 1", etc. The matcher normalises punctuation
and separators, and treats a title whose tokens are a subset of the
other's as a near-exact hit, so all of these land in the same slot.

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
from typing import List, NamedTuple, Optional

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


# ---------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------

def find_all_matches(
    title: str,
    year: Optional[int] = None,
) -> List[UniverseMatch]:
    """
    Return *every* registry entry that `title` (optionally with `year`)
    confidently matches, sorted best-first.

    A movie can legitimately belong to more than one universe (crossover
    titles, spin-offs, franchises that share characters). Unlike the old
    `find_best_match`, this returns the full list so `auto_link_movie()`
    can slot a movie into every universe it belongs to in one pass.
    """
    if not title:
        return []

    matches: List[UniverseMatch] = []

    for spec in UNIVERSES:
        # For each universe, keep the best-scoring title entry so a
        # caption like "KGF Chapter 1" doesn't accidentally match both
        # "KGF: Chapter 1" and "KGF: Chapter 2" via low-confidence noise.
        best_in_universe: Optional[UniverseMatch] = None

        for order, (spec_title, spec_year, character, notes) in enumerate(spec["titles"], start=1):
            score = _title_score(title, spec_title)
            if score <= 0:
                continue

            if year is not None and spec_year is not None:
                # Both years are known — reject outright if they disagree
                # beyond tolerance. This is what stops a stray "War"
                # (2013) from landing in the YRF Spy Universe's "War"
                # (2019) slot.
                if abs(year - spec_year) > YEAR_TOLERANCE:
                    continue
                year_ok = True
                threshold = SCORE_WITH_YEAR
            else:
                # No year to cross-check on one or both sides — require
                # a near-exact title match instead.
                year_ok = False
                threshold = SCORE_WITHOUT_YEAR

            if score < threshold:
                continue

            candidate = UniverseMatch(
                score=score,
                year_ok=year_ok,
                spec=spec,
                title=spec_title,
                year=spec_year,
                character=character,
                notes=notes,
                watch_order=order,
            )

            if best_in_universe is None or (
                candidate.year_ok, candidate.score
            ) > (
                best_in_universe.year_ok, best_in_universe.score
            ):
                best_in_universe = candidate

        if best_in_universe is not None:
            matches.append(best_in_universe)

    # Highest-confidence matches first (year-confirmed beats title-only,
    # then highest score).
    matches.sort(key=lambda m: (m.year_ok, m.score), reverse=True)
    return matches


def find_best_match(title: str, year: Optional[int] = None) -> Optional[UniverseMatch]:
    """
    Backwards-compatible wrapper. Returns the single highest-confidence
    match, or None. New code should prefer `find_all_matches()`.
    """
    matches = find_all_matches(title, year)
    return matches[0] if matches else None


# ---------------------------------------------------------------------
# Universe creation / backdrop
# ---------------------------------------------------------------------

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


# ---------------------------------------------------------------------
# Linking
# ---------------------------------------------------------------------

def _link_movie_to_match(
    movie: TelegramMovie,
    match: UniverseMatch,
) -> Optional[UniverseMembership]:
    """
    Create/update the (universe, title, year) → movie membership for a
    single match. Returns the membership on success, None if a slot is
    already taken by a different movie (in which case we log and skip
    rather than steal it).
    """
    universe = get_or_create_universe(match.spec)

    existing = UniverseMembership.objects.filter(
        universe=universe, title=match.title, year=match.year,
    ).first()

    # Don't let a fresh (possibly coincidental) match silently steal a
    # slot that's already correctly linked to a different movie — e.g.
    # a duplicate/reposted file. Log and leave it.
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

    logger.info(
        "Universe auto-link: %r (%s) -> %s #%s [%s] (score=%.2f, year_ok=%s)",
        movie.title, movie.year, universe.name, match.watch_order,
        "created" if created else "updated", match.score, match.year_ok,
    )
    return membership


def _link_orphan_memberships(movie: TelegramMovie) -> int:
    """
    Fill in any registry memberships that already exist for this
    title's universe(s) but are still waiting for a movie to be linked.

    This is what makes `seed_universes` (which creates the full registry
    upfront with `movie=NULL`) finally resolve once the matching movie
    is uploaded — even if the movie's title in the DB isn't byte-for-
    byte identical to the registry's, as long as it matches the same
    universe slot.
    """
    filled = 0
    matches = find_all_matches(movie.title, movie.year)
    for match in matches:
        universe = get_or_create_universe(match.spec)
        orphan = UniverseMembership.objects.filter(
            universe=universe,
            title=match.title,
            year=match.year,
            movie__isnull=True,
        ).first()
        if orphan:
            orphan.movie = movie
            orphan.save(update_fields=["movie"])
            filled += 1
            logger.info(
                "Universe orphan filled: '%s' #%s -> movie id=%s (%r)",
                universe.name, match.watch_order, movie.pk, movie.title,
            )
    return filled


def auto_link_movie(movie: TelegramMovie) -> Optional[UniverseMembership]:
    """
    Try to match `movie` against the universe registry and, on every
    confident match, create/update the CinematicUniverse +
    UniverseMembership rows so it shows up automatically on the
    /multiverse/ pages.

    A movie can match more than one universe (crossover titles, spin-
    offs). This links all of them. Also opportunistically fills any
    pre-existing orphan membership for the same slot.

    Returns the *first* (highest-confidence) membership for convenience,
    so callers that used the old single-return API keep working. Safe to
    call after every save: idempotent, and never raises.
    """
    try:
        matches = find_all_matches(movie.title, movie.year)
        if not matches:
            return None

        first_membership: Optional[UniverseMembership] = None

        with transaction.atomic():
            for match in matches:
                membership = _link_movie_to_match(movie, match)
                if first_membership is None:
                    first_membership = membership

            # Opportunistically resolve orphan memberships that were
            # seeded by `seed_universes` before this movie existed.
            _link_orphan_memberships(movie)

            # Refresh the backdrop for every universe we touched.
            for spec in {m.spec["name"]: m.spec for m in matches}.values():
                ensure_universe_backdrop(
                    CinematicUniverse.objects.filter(
                        slug=slugify(spec["name"])
                    ).first() or get_or_create_universe(spec)
                )

        return first_membership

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
    existed), after tweaking the matcher, or after changing a movie's
    title/year. Safe to run any time.

    Also fills orphan memberships (registry rows with `movie=NULL`)
    for movies that are already in the DB.

    Returns a stats dict:
        { "checked": <int>, "linked": <int>, "orphans_filled": <int> }
    """
    checked = 0
    linked = 0
    orphans_filled = 0

    for movie in TelegramMovie.objects.all().only("id", "title", "year"):
        checked += 1
        if auto_link_movie(movie):
            linked += 1

    # Second pass: if any registry membership is still orphaned but a
    # matching movie now exists in the DB, fill it in.
    orphans = (
        UniverseMembership.objects
        .filter(movie__isnull=True)
        .select_related("universe")
    )
    for orphan in orphans:
        # Find a movie that matches this specific registry entry.
        # `find_all_matches` is title/year based, so we re-run it from
        # the orphan's canonical title and see whether any candidate
        # movie exists in the DB.
        matches = find_all_matches(orphan.title, orphan.year)
        for match in matches:
            # Match the orphan to the same universe slot it lives in.
            if slugify(match.spec["name"]) != orphan.universe.slug:
                continue
            if match.title != orphan.title or match.year != orphan.year:
                continue
            # Look up the movie that would fill it.
            candidate = (
                TelegramMovie.objects
                .filter(title__iexact=orphan.title, year=orphan.year)
                .first()
                or TelegramMovie.objects
                .filter(title__icontains=orphan.title, year=orphan.year)
                .first()
            )
            if candidate:
                orphan.movie = candidate
                orphan.save(update_fields=["movie"])
                orphans_filled += 1
                logger.info(
                    "Orphan filled during relink: '%s' #%s -> movie id=%s (%r)",
                    orphan.universe.name, orphan.watch_order,
                    candidate.pk, candidate.title,
                )
            break

    return {
        "checked": checked,
        "linked": linked,
        "orphans_filled": orphans_filled,
    }

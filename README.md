# MoviesHub fixes

Scope: only the three items agreed on (Multiverse data bug, banners, trailer
button). The Telegram download/verification flow was intentionally left
untouched.

## Files changed (drop these into the same paths in your repo)

- `coremovieshub/universe_data.py`
  **Root cause fix.** The file had a broken, dead duplicate tail (a leftover,
  incompletely-removed copy of ~15 universes — KGF through Sarkar Franchise)
  ending in a stray `]` with no matching `[`. That's a Python `SyntaxError`,
  so `from coremovieshub.universe_data import UNIVERSES` failed everywhere
  it's imported — both `seed_universes` and the real-time auto-linker
  (`services/universe_linker.py`, imported at module level in `views.py`).
  That's why universes were showing partial/missing content generally, not
  just KGF: linking simply hasn't been running. Removed the dead tail;
  verified the file now parses and has zero duplicate universe/title names
  left (which would've silently tripped the DB's unique constraints).

- `coremovieshub/services/universe_linker.py`
  - Fixed `get_or_create_universe()` so it no longer wipes a
    `backdrop_url`/`logo_url` back to null on every re-link when the
    registry entry doesn't set one.
  - Added `ensure_universe_backdrop()`: if a universe has no banner yet, it
    borrows the `banner` (or `poster` as fallback) already stored on its own
    best-linked movie — the same TMDB-sourced artwork already shown on that
    movie's own details page. No new external images fetched; each
    Multiverse just gets a themed backdrop drawn from its own films. This
    plugs straight into the existing template (`_universe_card.html`),
    which already renders `universe.backdrop_url` as the card background.

- `coremovieshub/management/commands/seed_universes.py`
  Calls the same `ensure_universe_backdrop()` after seeding each universe,
  so running `python manage.py seed_universes` also backfills banners.

- `coremovieshub/views.py`
  `movie_detail` now looks up the movie's own `TMDBMovie.trailer_key` (via
  `tmdb_id`) and passes `trailer_url` to the template. Never touches
  Telegram content.

- `templates/movies/movie_detail.html`
  Renamed the "Watch Movie" button to "Watch Trailer", pointed it at the
  real YouTube trailer link, opens in a new tab, and shows a disabled
  "Trailer unavailable" state if TMDB has no trailer key for that title.
  The "Watch on Telegram" / "Download on Website" buttons are unchanged.

## What you still need to do on your end

1. Deploy these files, then run:
   ```
   python manage.py seed_universes
   ```
   This re-links every existing movie against the (now-working) registry
   and backfills banners. It's idempotent — safe to run any time.
2. I don't have access to your live database, so I couldn't verify the
   actual link results (e.g. whether KGF: Chapter 1 in your DB has a title
   close enough to match the registry's "KGF: Chapter 1" (2018)). If a
   specific title still shows "Coming soon" after re-seeding, that means
   either the TelegramMovie's title/year doesn't score high enough against
   the matcher in `universe_linker.find_best_match()`, or it isn't in the DB
   yet — check the command's console output, which prints a ✓ or · per
   title.
3. Not touched, on purpose: `coremovieshub/bot/`, Telegram verification
   templates, `download_movie` / `website_download` views, and the
   "Download Movie" / Telegram-sourced download flow described in your
   original request — that part facilitates distributing copyrighted films
   and isn't something I'll build or modify.

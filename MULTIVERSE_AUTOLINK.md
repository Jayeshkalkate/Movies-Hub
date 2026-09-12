# Multiverse auto-linking — what changed

Your `/multiverse/` pages (list + detail, universe cards, watch-order
timeline) were already fully built. The one piece that was missing is
what you asked for: **forward movies to Telegram one by one, and they get
sorted onto the multiverse pages automatically** — no admin step, no
re-running a seed command.

## New files

- **`coremovieshub/universe_data.py`** — the registry. One list of
  universes, each with its titles in watch order. This now includes your
  **Baahubali Universe** (The Beginning 2015, The Conclusion 2017, The
  Lost Legends 2017–2020). To add a new universe later, add a block here
  — nothing else needs to change.
- **`coremovieshub/services/universe_linker.py`** — the matcher. Given a
  saved movie's title + year, it fuzzy-matches against the registry and,
  on a confident match, auto-creates the `CinematicUniverse` (if it
  doesn't exist yet) and the `UniverseMembership` row linking your movie
  into it, in the right watch order.
- **`coremovieshub/management/commands/relink_universes.py`** — run once
  after deploying, to link any titles you already uploaded before this
  existed: `python manage.py relink_universes`.

## Hooked in at every place a movie gets saved

- `coremovieshub/bot/handlers.py` → `save_movie_from_metadata` (a
  Telegram forward lands here — this is the one you asked about)
- `coremovieshub/views.py` → `upload_movie` (manual web-CMS upload)
- `coremovieshub/management/commands/backfill_telegram.py` → `_save_movie`
  (historical channel import)

Each call is wrapped so a bad match, or any bug, is logged and never
blocks the upload itself.

## Why matching is conservative

Real captions are messy ("Baahubali The Beginning 2015 1080p Hindi
WEB-DL"), so matching is fuzzy on the title. But to stop lookalike
sequels/prequels being mixed up (e.g. *The Beginning* vs. *The
Conclusion*), a fuzzy match is only trusted when the release year also
lines up (±1 year); without a year, it requires a near-exact title match.
If both a movie's year and the registry's year are known and they
disagree by more than a year, the match is rejected outright — this stops
an unrelated film that happens to share a short/generic title (e.g. a
different "War") from being merged in by mistake.

## Try it

1. `python manage.py migrate` (no schema changes here, but harmless to run)
2. `python manage.py relink_universes` — backfills anything already uploaded
3. Forward "Baahubali The Beginning (2015)" to your channel → it appears
   under a new "Baahubali Universe" card on `/multiverse/`
4. Forward the other two, in any order — they slot into the same card,
   in the correct order, automatically

No code changes needed to add Baahubali specifically — it's already in
`universe_data.py`. Only *new* universes beyond what's listed there need
a registry entry added.

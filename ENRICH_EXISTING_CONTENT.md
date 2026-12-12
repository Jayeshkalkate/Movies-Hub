# Fill missing metadata for existing MoviesHub content

MoviesHub includes a one-time/batch backfill command for existing `TelegramMovie`
records. It checks **all incomplete records by default**, not only records
manually selected in Django Admin.

## Before running

1. Deploy this project version to Render.
2. Confirm `TMDB_API_KEY` is set in the MoviesHub web service environment.
   TVMaze, AniList and Jikan are used as fallback catalogues by the existing
   metadata manager. Network access to those providers is required.
3. Keep a database backup before running a bulk update.

## Preview first

Run this from the MoviesHub web service Shell:

```bash
python manage.py enrich_movie_metadata --dry-run --skip-trailers
```

The command prints the records and fields that can be enriched without saving
changes. A title is not treated as a match merely because the API returned a
non-empty result; the existing metadata manager/provider matching is used.

## Fill every incomplete record

```bash
python manage.py enrich_movie_metadata
```

This processes all incomplete movie/series/anime records, one record at a time,
with a one-second pause between records. It fills missing values only and keeps
existing manually populated values unchanged. It also attempts to find a
YouTube trailer for records that do not already have one.

For a longer catalogue, run it in smaller batches:

```bash
python manage.py enrich_movie_metadata --limit 50
python manage.py enrich_movie_metadata --limit 50
```

The default command rechecks any still-incomplete rows, so it can be run again
safely. To re-query every record, including those that appear complete:

```bash
python manage.py enrich_movie_metadata --all-records --skip-trailers
```

To skip trailer searches during the normal backfill:

```bash
python manage.py enrich_movie_metadata --skip-trailers
```

## What can be filled

- Release year and exact release date, when a catalogue provides them.
- Poster and backdrop images.
- Synopsis/overview; an empty description is populated from a verified synopsis.
- Rating, runtime, genres, and TMDB ID when returned by a matching provider.
- Quality, audio language, season, and episode when the upload caption or
  output filename contains those facts.
- Content type when a catalogue identifies a series/anime rather than a movie.
- Category from the source Telegram channel's configured category.
- Tags derived from verified genres, caption quality/languages, and year.
- A YouTube trailer, when the trailer finder locates a plausible result.
- Human-readable file size, but only when Telegram file-size bytes were already
  saved on the record.

The command deliberately does **not** invent unknown values. It does not change
admin-controlled Featured status, overwrite existing values, infer a video
extension, invent file IDs, or create a Telegram post URL when the channel's
public username cannot be established. Some catalogue-only or release-specific
fields may remain blank when no reliable source contains them.

## Django Admin

The existing Admin action still works for selected records:

`Auto-fill missing metadata (selected records)`

For the entire catalogue, use the management command above. This avoids having
to manually select every page of records in the Admin changelist.

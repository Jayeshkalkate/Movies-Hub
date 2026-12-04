# Telegram import and homepage display repair

## Fixes included

- Cleaned release-name extraction for uploader captions such as `File name:- ...` and separate `Audio: Hindi` lines, so field labels do not become part of the title sent to TMDb/TVMaze/AniList.
- Kept season-only markers such as `S01` when a release title also contains a year (for example `Panchayat 2020 S01`).
- Classified the supplied `Apocalypse Bringer Mynoghra` title as anime so the anime catalogue is searched first.
- Carried detected `content_type`, `season`, and `episode` from the metadata manager into the saved Telegram movie record. TV releases now persist as `series` instead of being forced to `movie`.
- Applied the same classification and season/episode handling to caption-only fallback imports and the Telethon backfill command.
- Changed homepage poster rendering to use the local `static/images/no-poster.jpg` asset when a catalogue poster is missing or its image URL fails, instead of showing an empty camera tile.
- Disabled the inline queue consumer in the Render Blueprint because the Blueprint already provisions a dedicated `movieshub-telegram-worker`. This keeps a single queue consumer and avoids concurrent processing of ordered Telegram updates.

## Validation performed

- Direct parser checks passed for the supplied Panchayat, Mynoghra, Mr and Mrs Khiladi, Home Shanti, The Railway Man, Bokshi, and Kohram release names.
- `python -m compileall -q metadata coremovieshub` passed.
- Django test runner could not be executed in this container because Django is not installed. Regression tests were added to `coremovieshub/tests/test_channel_post_parsing.py` and should be run in CI or on the Render environment.

## Render deployment note

Sync/redeploy the Blueprint and confirm that `movieshub-telegram-worker` is running. The web service now has `TELEGRAM_INLINE_WORKER=false`, so queued updates require that dedicated worker. If you intentionally do not run the background worker service, change that setting back to `true` on the web service instead.

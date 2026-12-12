# Metadata backfill PostgreSQL fix

The metadata backfill command no longer iterates a Django QuerySet using a server-side cursor while calling external catalogue APIs. It first materializes the target primary keys, then fetches each movie separately before enrichment. This avoids PostgreSQL `InvalidCursorName` failures when a connection is reset or transaction pooling is used during long-running lookups.

For hosted PostgreSQL, `DISABLE_SERVER_SIDE_CURSORS` is also enabled in `movieshub/settings.py`.

The caption token `DS4K` is not treated as a season marker. The sample `Kuberaa 2025 ... DS4K ...` is now parsed as title `Kuberaa`, year 2025, with no season/episode and detected as a movie.

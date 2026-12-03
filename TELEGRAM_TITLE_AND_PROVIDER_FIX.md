# Telegram title parsing and provider-failure fix (2026-12-03)

## Symptom (Render logs)
A channel post for a series episode was searched on TMDb as
`Panchayat 5 1 File Name: Panchayat Audio` (0 results), then the Jikan network
error aborted the whole update. The queue retried it 5 times and the post was
never published to the website.

## Root causes
1. `movie_parser.parse_movie` let uploader noise into the title: the audio layout
   ("5.1" -> "5 1"), the `File Name:` label with a repeated copy of the title, and
   the word `Audio`.
2. `Manager._sync_process` raised `MetadataProvidersUnavailable` when *any* provider
   errored and nothing matched. A dead anime fallback (Jikan) therefore turned a
   normal "no match" into a retry loop. The class docstring said "every attempted
   source", but the code did not do that.

## Changes
- `coremovieshub/utils/movie_parser.py`
  - The title is now the text before the first season/episode marker (`S05E08`,
    `Season 5`, `Ep 8`) or the first `File Name:`/`Audio:`-style label.
  - Audio layouts (`DDP5.1`, `AAC 5.1`, bare `5.1`/`7.1`) are removed as noise.
  - A leftover `File Name` label or trailing `Audio` is stripped from the title.
  - Captions that start with `Season 2 Ep 8 of <Show>` keep the previous behaviour.
- `metadata/manager.py`
  - The queue item is retried only if a primary provider failed or no provider
    answered at all. If only Jikan/AniList failed for non-anime content, the post is
    treated as "no match" and published from its caption (existing fallback path).
  - A Jikan/AniList transport failure puts that provider in a 60 s cooldown so it
    does not add about 16 s to every post. TMDb and TVMaze are never put in cooldown.
  - A provider 404 is an answer, not an outage.

## Tests
- `coremovieshub/tests/test_metadata_parser_regressions.py` (4 new tests)
- `coremovieshub/tests/test_metadata_provider_failures.py` (5 new tests)

Run: `python manage.py test coremovieshub.tests`

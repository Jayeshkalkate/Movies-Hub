# MoviesHub UI theme and readability update

## What changed

- Replaced fixed white card headers on the movie detail page with theme-aware surfaces.
- Added explicit light/dark color tokens for the detail-page cards, headings, body text, muted text, community rating, provider chips, input controls, and movie-details table.
- Fixed contrast for Bootstrap `bg-white`, `bg-light`, `text-dark`, `text-muted`, and table utility combinations in dark mode across older templates.
- Improved movie-detail table row separators and hover feedback.
- Added restrained card entrance and hover motion, with `prefers-reduced-motion` support.
- Kept the cinematic movie hero artwork dark so its white title and metadata remain legible in both site themes.

## Files changed

- `templates/movies/movie_detail.html`
- `templates/base.html`

## Deployment

Deploy the updated MoviesHub source as usual. No database migration or environment-variable change is required for these styling updates. Verify a movie detail page in both Light and Dark theme after deployment, especially the Where to Watch, Community Rating, Overview, Movie Details, Tags, and Recommendations sections.

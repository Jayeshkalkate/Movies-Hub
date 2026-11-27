# MoviesHub UI update

This patch addresses the visual issues from the supplied screenshots.

## Changes

1. Corrected the SceneSeek destination to `https://sceneseek-web.onrender.com/` in application defaults, Render configuration, Docker Compose, navbar fallback, and documentation.
2. Reworked the homepage hero into a responsive two-column layout. The right side now displays a layered, animated collage based on featured titles; when the featured list is empty, it uses the latest movie posters. When the catalogue is empty, genre-themed art cards are rendered instead.
3. Replaced the `bg-light` page counter with a dedicated theme-aware pagination status label. Applied it to the shared movie pagination and admin movie-management pagination.
4. Added subtle entrance, floating-poster, glow, hover, navigation, and catalogue-card motion. The new animations respect the user's reduced-motion preference.

## Deploy note

The repository and Render blueprint now point to the correct SceneSeek frontend. If `SCENESEEK_BASE_URL` was manually set on the existing Render service, update that environment variable to `https://sceneseek-web.onrender.com` and redeploy/sync the blueprint.

## Validation

- Python source compile check passed.
- YAML parsing passed for Render, Docker Compose, and GitHub Actions configuration.
- CSS tokenization passed for the edited template style blocks.
- Django template block nesting sanity checks passed for the edited templates.
- Homepage inline JavaScript syntax check passed with Node.js.
- Django's runtime checks and test suite were not run because Django is not installed in this environment and package installation is unavailable.

# MoviesHub — Premium Cinematic UI (v2)

Drop-in replacement for your Django `templates/` folder. No views, models, URLs or
settings need to change — every `{% url %}` name, context variable and block is unchanged.

## Install
1. Back up your current `templates/` folder.
2. Unzip this archive over your project root so it replaces `templates/`.
3. Hard-refresh the browser (Ctrl/Cmd + Shift + R).

## What changed
| File | Change |
|---|---|
| `base.html` | New `#mh-premium` CSS layer (deep charcoal `#0F0F0F` + black sections + crimson `#E50914`), global expanding search in the navbar, floating player control bar, shared-element page-transition engine, rail/inertia engine, skeleton controller. Defaults to dark mode. |
| `home/home.html` | Rewritten: cross-fading hero billboard + three horizontal rails (Trending / Recently Added / Top Picks) with shimmer skeletons and hover info overlays. |
| `videos/video_list.html` and other grid pages | Poster cards inherit the 105 % scale-up, glow border and shared-element transition. |

## Feature map
- **Hero billboard** — 7 s auto cross-fade, pauses on hover/tab-blur, clickable progress dots.
- **Cards** — `transform: scale(1.05)` + drop-shadow lift + glowing crimson border on
  `all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1)`; info overlay (IMDb / year / genre) slides up from the bottom.
- **Rails** — arrow buttons, drag-to-scroll with momentum glide, wheel-to-horizontal, snap points, hidden scrollbars.
- **Skeletons** — CSS shimmer via `.mh-skeleton`; swap timing per section with `data-mh-load="620"`.
- **Page transition** — any element with `data-mh-transition` clones its poster and scales it
  out full-bleed before navigating.
- **Search** — collapsed pill expands to 340 px on focus; `/` or `Ctrl/Cmd + K` opens it; `Esc` closes. Posts `?q=` to `search_movies`.
- **Player bar** — slides up on mouse movement, fades after ~2.6 s idle. `Space` toggles play.
  API: `MHPlayer.show()`, `MHPlayer.toggle()`, `MHPlayer.setTitle('…')`.

## Optional context fields
The hero and cards use `movie.backdrop`, `movie.rating`, `movie.release_year` and `movie.genre`
when present, and fall back gracefully when they are not — so nothing breaks if your model
does not define them yet.

## Customising the accent
In `base.html`, inside `<style id="mh-premium">`:
```css
:root { --mh-accent: #E50914; --mh-accent-2: #ff2e44; }
/* Neon purple variant: */
/* :root { --mh-accent: #8b5cf6; --mh-accent-2: #a855f7; } */
```

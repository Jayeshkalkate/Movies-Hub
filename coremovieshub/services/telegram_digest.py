"""Build a metadata-only weekly digest; never shares movie files."""

from urllib.parse import quote


def build_weekly_digest(movies, base_url, region="IN"):
    lines = ["🎬 MoviesHub — your weekly discovery digest", ""]
    movies = list(movies)
    if not movies:
        return "🎬 MoviesHub: No new titles were added this week. Check back soon."

    for index, movie in enumerate(movies, start=1):
        year = f" ({movie.year})" if getattr(movie, "year", None) else ""
        detail_url = f"{base_url.rstrip('/')}/movie/{movie.pk}/"
        search_url = (
            f"https://www.justwatch.com/{region.lower()}/search"
            f"?q={quote(movie.title)}"
        )
        lines.append(f"{index}. {movie.title}{year}")
        lines.append(f"   Explore on MoviesHub: {detail_url}")
        lines.append(f"   Check legal availability: {search_url}")
        lines.append("")
    lines.append("Manage this digest: /digest_unsubscribe")
    return "\n".join(lines)

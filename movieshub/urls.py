"""
URL configuration for the movieshub project.

Root URLconf. Wires:
    * Django admin
    * /accounts/* — login, logout, and password reset (Django's built-in views)
    * the coremovieshub app (everything else)
    * error handlers
    * dev-only media serving

Production media is served by S3 / WhiteNoise — never by this file.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import TemplateView


from coremovieshub.seo import robots_txt
from coremovieshub.sitemaps import MovieSitemap, StaticViewSitemap, UniverseSitemap

SITEMAPS = {
    "static": StaticViewSitemap,
    "movies": MovieSitemap,
    "universes": UniverseSitemap,
}

# ============================================================
# ERROR HANDLERS
# ============================================================
# These are optional — Django falls back to sensible defaults — but
# declaring them keeps everything visible in one file.
handler400 = "django.views.defaults.bad_request"
handler403 = "django.views.defaults.permission_denied"
handler404 = "django.views.defaults.page_not_found"
handler500 = "django.views.defaults.server_error"


# ============================================================
# URL PATTERNS
# ============================================================
urlpatterns = [
    path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS}, name="django.contrib.sitemaps.views.sitemap"),
    path("robots.txt", robots_txt, name="robots_txt"),
    
    path(
        "googleb2111897b41dceb9.html",
        TemplateView.as_view(
            template_name="googleb2111897b41dceb9.html",
            content_type="text/html",
        ),
    ),
    
    # --- Django admin (must come first) ---
    path("admin/", admin.site.urls),

    # --- Auth endpoints -----------------------------------------
    # Declared BEFORE the catch-all app include so Django's resolver
    # hits them first. The app does not currently define any
    # /accounts/* paths, but keeping order correct is future-proof.
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="accounts/login.html"),
        name="login",
    ),
    path(
        "accounts/logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),
    path(
        "accounts/",
        include("django.contrib.auth.urls"),
    ),

    # --- Application (catch-all — keep last) ---
    path("", include("coremovieshub.urls")),
]


# ============================================================
# MEDIA (development only)
# ============================================================
# Only serve local media when:
#   1. We're in DEBUG mode, AND
#   2. S3 storage is NOT configured.
#
# When S3 is active, settings.MEDIA_URL is an absolute S3 URL
# (https://bucket.s3.region.amazonaws.com/) and the static() helper
# would generate a broken pattern. Guarding prevents that.
if settings.DEBUG and not getattr(settings, "AWS_STORAGE_BUCKET_NAME", ""):
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
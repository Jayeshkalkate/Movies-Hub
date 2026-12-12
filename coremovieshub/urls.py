# coremovieshub/urls.py
"""
URL configuration for the coremovieshub app.

Organised by function:
    1. Static pages  (home / about / contact)
    2. Authentication & profile
    3. Movie browsing (library, detail, category, search)
    4. Playback & downloads  (trailer / download / website-download)
    5. Watchlist
    6. Telegram (verification, webhook, join-channel)
    7. Admin (staff-only dashboard and CRUD)
    8. Multiverse (cinematic universes)

The project-level URLconf (movieshub/urls.py) includes these under
the site root, and provides /accounts/ login/logout/password-reset.
"""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

# app_name = "coremovieshub"   # optional namespace; safe to remove

urlpatterns = [

    # ============================================================
    # 1. STATIC PAGES
    # ============================================================
    path("",         views.home,    name="home"),
    path("about/",   views.about,   name="about"),
    path("favicon.ico", views.favicon, name="favicon"),
    path("contact/", views.contact, name="contact"),

    # ============================================================
    # 2. AUTHENTICATION & PROFILE
    # ============================================================
    path("register/",       views.register,     name="register"),
    path("profile/",        views.profile,      name="profile"),
    path("profile/edit/",   views.edit_profile, name="edit_profile"),

    # ============================================================
    # 3. MOVIE BROWSING
    # ============================================================
    path("videos/",
         views.video_list,
         name="video_list"),

    path("movie/<int:movie_id>/",
         views.movie_detail,
         name="movie_detail"),

    path("movie/<int:movie_id>/rate/", views.rate_movie, name="rate_movie"),
    path("recommendations/", views.personalized_recommendations, name="personalized_recommendations"),

    path("category/<slug:slug>/",
         views.category_movies,
         name="category_movies"),

    path("search/",
         views.search_movies,
         name="search_movies"),

    # Member content requests and request progress.
    path("content/request/", views.create_content_request, name="create_content_request"),
    path("content/my-requests/", views.my_content_requests, name="my_content_requests"),

    # ============================================================
    # 4. PLAYBACK & DOWNLOADS
    # ============================================================
    # 'Watch Trailer' button target — strictly plays the trailer.
    path("watch/<int:movie_id>/",
         views.watch_movie,
         name="watch_movie"),

    # Alias route for clarity in templates: {% url 'watch_trailer' movie.id %}
    path("trailer/<int:movie_id>/",
         views.watch_movie,
         name="watch_trailer"),

    # 'Download Movie' button target — pulls the Telegram-shared content.
    path("download/<int:movie_id>/",
         views.download_movie,
         name="download_movie"),

    # Hosted Bot API fallback for small files and explicit legacy downloads.
    path("website-download/<int:movie_id>/",
         views.website_download,
         name="website_download"),
    path("download/progress/<int:movie_id>/<uuid:job_id>/",
         views.download_job_progress,
         name="download_job_progress"),
    path("download/status/<uuid:job_id>/",
         views.download_job_status,
         name="download_job_status"),
    path("download/file/<int:movie_id>/<uuid:job_id>/",
         views.download_job_file,
         name="download_job_file"),

    # ============================================================
    # 5. WATCHLIST
    # ============================================================
    path("watchlist/",
         views.my_watchlist,
         name="my_watchlist"),

    path("watchlist/add/<int:movie_id>/",
         views.add_to_watchlist,
         name="add_to_watchlist"),

    path("watchlist/remove/<int:movie_id>/",
         views.remove_from_watchlist,
         name="remove_from_watchlist"),

    # ============================================================
    # 6. TELEGRAM
    # ============================================================
    path("verify/",
         views.verify_telegram,
         name="verify_telegram"),

    path("check-verification/",
         views.check_verification,
         name="check_verification"),

    path("webhook/",
         views.telegram_webhook,
         name="telegram_webhook"),

    path("telegram/login/",
         views.telegram_login,
         name="telegram_login"),

    path("healthz/",
         views.healthz,
         name="healthz"),

    path("join-channel/<int:movie_id>/",
         views.join_channel,
         name="join_channel"),

    # ============================================================
    # 7. ADMIN (staff-only; enforced by @staff_member_required)
    # ============================================================
    path("dashboard/",
         views.admin_dashboard,
         name="admin_dashboard"),

    path("dashboard/users/", views.user_management, name="user_management"),
    path("dashboard/users/add-telegram/", views.add_existing_telegram_member, name="add_existing_telegram_member"),
    path("dashboard/users/<int:membership_id>/", views.user_management_detail, name="user_management_detail"),
    path("dashboard/users/<int:membership_id>/action/", views.user_management_action, name="user_management_action"),
    path("dashboard/users/<int:membership_id>/note/", views.update_user_admin_note, name="update_user_admin_note"),

    path("dashboard/content-requests/", views.manage_content_requests, name="manage_content_requests"),
    path("dashboard/content-requests/<int:request_id>/", views.manage_content_request_detail, name="manage_content_request_detail"),

    path("dashboard/movies/",
         views.movie_management,
         name="movie_management"),

    path("dashboard/movies/edit/<int:movie_id>/",
         views.edit_movie,
         name="edit_movie"),

    path("dashboard/movies/delete/<int:movie_id>/",
         views.delete_movie,
         name="delete_movie"),

    path("dashboard/upload-movie/",
         views.upload_movie,
         name="upload_movie"),

    path("categories/add/",
         views.add_category,
         name="add_category"),

    # ============================================================
    # 8. MULTIVERSE (cinematic universes)
    # ============================================================
    path("multiverse/",
         views.multiverse_list,
         name="multiverse_list"),

    path("multiverse/<slug:slug>/",
         views.multiverse_detail,
         name="multiverse_detail"),
]

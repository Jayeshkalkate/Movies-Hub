"""Public view exports. Implementation is split by feature domain."""
from .telegram import telegram_webhook
from .movies import (
    movie_detail,
    remove_from_watchlist,
    rate_movie,
    personalized_recommendations,
    my_watchlist,
    my_library,
    update_library_status,
    website_download,
    video_list,
    download_movie,
    download_job_progress,
    download_job_status,
    download_job_file,
    add_to_watchlist,
    search_movies,
    category_movies,
    watch_movie,
)
from .accounts import edit_profile, register, profile
from .admin import movie_management, add_category, delete_movie, upload_movie, edit_movie, admin_dashboard, review_movie_rights, bulk_review_movie_rights
from .pages import healthz, contact, about, home, favicon
from .multiverse import multiverse_detail, multiverse_list

from .user_management import (user_management, user_management_detail, user_management_action, update_user_admin_note)

from .content_requests import create_content_request, my_content_requests, manage_content_requests, manage_content_request_detail

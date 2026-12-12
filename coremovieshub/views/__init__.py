"""Public view exports. Implementation is split by feature domain."""
from .telegram import telegram_webhook, telegram_login
from .movies import (
    movie_detail,
    remove_from_watchlist,
    rate_movie,
    personalized_recommendations,
    my_watchlist,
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
from .verification import verification_expired, verify_telegram, join_channel, check_verification
from .admin import movie_management, add_category, delete_movie, upload_movie, edit_movie, admin_dashboard
from .pages import healthz, contact, about, home, favicon
from .multiverse import multiverse_detail, multiverse_list

from .user_management import (user_management, user_management_detail, user_management_action, add_existing_telegram_member, update_user_admin_note)

from .content_requests import create_content_request, my_content_requests, manage_content_requests, manage_content_request_detail

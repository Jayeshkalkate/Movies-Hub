"""
Django settings for the movieshub project.

Django 6.0.2
Docs:  https://docs.djangoproject.com/en/6.0/topics/settings/
Env:   loaded via python-dotenv from BASE_DIR/.env
"""

from pathlib import Path
import logging
import os
import re

from dotenv import load_dotenv
import dj_database_url

logger = logging.getLogger(__name__)


# ============================================================
# BASE DIRECTORY + ENV
# ============================================================
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env for local development (Render sets env vars directly).
load_dotenv(BASE_DIR / ".env")
logger.debug("Loaded environment from %s", BASE_DIR / ".env")

# Render production instances must never expose Django's technical debug page,
# even if an old dashboard variable accidentally remains set to True.
_ON_RENDER = any(os.getenv(name) for name in (
    "RENDER_EXTERNAL_HOSTNAME", "RENDER_SERVICE_ID", "RENDER_INSTANCE_ID", "RENDER"
)) or "onrender.com" in os.getenv("BASE_URL", "").lower()
DEBUG = os.getenv("DEBUG", "False").strip().lower() == "true" and not _ON_RENDER

# Sentry is opt-in: deployments without SENTRY_DSN remain fully functional.
SENTRY_DSN = os.getenv("SENTRY_DSN", "").strip()
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration()],
        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.05")),
        send_default_pii=False,
    )


# ============================================================
# SECURITY
# ============================================================
SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY and not DEBUG:
    raise ValueError("SECRET_KEY environment variable is required.")

if not SECRET_KEY:
    SECRET_KEY = "django-insecure-dev-only-key"


ALLOWED_HOSTS = [
    host.strip()
    for host in (
        [
            "localhost",
            "127.0.0.1",
            "movies-hub-6dhp.onrender.com",
        ]
        + os.getenv("ALLOWED_HOSTS", "").split(",")
        + [os.getenv("RENDER_EXTERNAL_HOSTNAME", "")]  # injected by Render
    )
    if host.strip()
]


# ============================================================
# APPLICATIONS
# ============================================================
INSTALLED_APPS = [
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.sitemaps",

    # Third-party
    "storages",

    # Local
    "coremovieshub.apps.CoremovieshubConfig",
]


# ============================================================
# MIDDLEWARE
# ============================================================
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # Compress dynamic HTML (home page is ~130 KB, library ~150 KB uncompressed).
    "django.middleware.gzip.GZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "movieshub.urls"


# ============================================================
# TEMPLATES
# ============================================================
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "coremovieshub.context_processors.site_navigation",
            ],
        },
    },
]

WSGI_APPLICATION = "movieshub.wsgi.application"


# ============================================================
# DATABASE
# ============================================================
DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=0,
            ssl_require=True,
        )
    }
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
    DATABASES["default"]["OPTIONS"] = {"sslmode": "require"}
    # Hosted Postgres providers may use transaction pooling. Disable Django's
    # named server-side cursors to avoid InvalidCursorName during long jobs.
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# ============================================================
# AUTHENTICATION
# ============================================================
AUTH_USER_MODEL = "coremovieshub.CustomUser"

LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"
LOGIN_URL = "login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ============================================================
# INTERNATIONALIZATION
# ============================================================
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True


# ============================================================
# STATIC FILES
# ============================================================
STATIC_URL = "/static/"

STATICFILES_DIRS = []
STATIC_DIR = BASE_DIR / "static"
if STATIC_DIR.exists():
    STATICFILES_DIRS.append(STATIC_DIR)

STATIC_ROOT = BASE_DIR / "staticfiles"


# ============================================================
# MEDIA (local fallback when S3 is off)
# ============================================================
# Required by movieshub/urls.py under DEBUG=True.
MEDIA_ROOT = BASE_DIR / "media"


# ============================================================
# AWS S3
# ============================================================
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME") or ""
AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "eu-north-1")
AWS_S3_SIGNATURE_VERSION = "s3v4"

AWS_DEFAULT_ACL = None
AWS_QUERYSTRING_AUTH = False
AWS_S3_FILE_OVERWRITE = False

AWS_S3_CUSTOM_DOMAIN = (
    f"{AWS_STORAGE_BUCKET_NAME}.s3.{AWS_S3_REGION_NAME}.amazonaws.com"
    if AWS_STORAGE_BUCKET_NAME
    else None
)

MEDIA_URL = (
    f"https://{AWS_S3_CUSTOM_DOMAIN}/"
    if AWS_STORAGE_BUCKET_NAME
    else "/media/"
)


# ============================================================
# DJANGO 6 STORAGE
# ============================================================
if AWS_STORAGE_BUCKET_NAME:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
            "OPTIONS": {
                "default_acl": None,
                "querystring_auth": False,
                "file_overwrite": False,
            },
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }
else:
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }


# ============================================================
# DEFAULT PRIMARY KEY
# ============================================================
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ============================================================
# CACHE
# ============================================================
# Redis when REDIS_URL is present — required for cross-worker cache
# invalidation of recommendations. Falls back to LocMemCache otherwise.
REDIS_URL = os.getenv("REDIS_URL", "").strip()

if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "movieshub",
            "TIMEOUT": 300,
        }
    }
    logger.info("Cache: Redis (%s)", REDIS_URL.split("@")[-1])
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "movieshub-cache",
        }
    }
    logger.info("Cache: LocMemCache (single-process only)")


# ============================================================
# TELEGRAM BOT
# ============================================================
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Telegram Bot API configuration. In local mode the Bot API returns absolute
# paths on the Bot API server's own filesystem, so large-file downloads are
# streamed through a private file gateway that shares that filesystem.
TELEGRAM_LOCAL_API_ENABLED = (
    os.getenv("TELEGRAM_LOCAL_API_ENABLED", "false").strip().lower() == "true"
)
TELEGRAM_API_HOST = os.getenv("TELEGRAM_API_HOST", "").strip()
TELEGRAM_API_BASE_URL = os.getenv("TELEGRAM_API_BASE_URL", "").strip().rstrip("/")
if TELEGRAM_LOCAL_API_ENABLED:
    if not TELEGRAM_API_BASE_URL and TELEGRAM_API_HOST:
        TELEGRAM_API_BASE_URL = f"http://{TELEGRAM_API_HOST}:8081"
    if not TELEGRAM_API_BASE_URL:
        raise ValueError(
            "TELEGRAM_API_HOST or TELEGRAM_API_BASE_URL must point to the private "
            "Local Bot API service when TELEGRAM_LOCAL_API_ENABLED=true."
        )
else:
    TELEGRAM_API_BASE_URL = TELEGRAM_API_BASE_URL or "https://api.telegram.org"

TELEGRAM_DOWNLOAD_GATEWAY_HOST = os.getenv("TELEGRAM_DOWNLOAD_GATEWAY_HOST", "").strip()
TELEGRAM_DOWNLOAD_GATEWAY_URL = os.getenv("TELEGRAM_DOWNLOAD_GATEWAY_URL", "").strip().rstrip("/")
if not TELEGRAM_DOWNLOAD_GATEWAY_URL and TELEGRAM_DOWNLOAD_GATEWAY_HOST:
    TELEGRAM_DOWNLOAD_GATEWAY_URL = f"http://{TELEGRAM_DOWNLOAD_GATEWAY_HOST}:10000"
TELEGRAM_DOWNLOAD_GATEWAY_TOKEN = os.getenv("TELEGRAM_DOWNLOAD_GATEWAY_TOKEN", "").strip()
TELEGRAM_DOWNLOAD_GATEWAY_ENABLED = bool(
    TELEGRAM_LOCAL_API_ENABLED
    and TELEGRAM_DOWNLOAD_GATEWAY_URL
    and TELEGRAM_DOWNLOAD_GATEWAY_TOKEN
)
if TELEGRAM_LOCAL_API_ENABLED and not TELEGRAM_DOWNLOAD_GATEWAY_ENABLED:
    raise ValueError(
        "TELEGRAM_DOWNLOAD_GATEWAY_HOST/URL and TELEGRAM_DOWNLOAD_GATEWAY_TOKEN "
        "are required when TELEGRAM_LOCAL_API_ENABLED=true."
    )
if not DEBUG and not TELEGRAM_BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN environment variable is required.")

# --- Main channel ID (int) ---
_main_channel_raw = os.getenv("MAIN_CHANNEL_ID", "").strip()
if _main_channel_raw:
    try:
        MAIN_CHANNEL_ID = int(_main_channel_raw)
    except ValueError as exc:
        raise ValueError(
            "MAIN_CHANNEL_ID must be a valid Telegram chat ID "
            "(example: -1001234567890)."
        ) from exc
else:
    MAIN_CHANNEL_ID = None
    if not DEBUG:
        logger.warning("MAIN_CHANNEL_ID is not configured.")
        
# --- Members channel (optional) ---
# _members_raw = os.getenv("MAIN_CHANNEL_ID", "").strip()
# if _members_raw:
#     try:
#         MAIN_CHANNEL_ID = int(_members_raw)
#     except ValueError as exc:
#         raise ValueError(
#             "MAIN_CHANNEL_ID must be a valid Telegram chat ID."
#         ) from exc
# else:
#     MAIN_CHANNEL_ID = None

TELEGRAM_BOT_USERNAME = os.getenv(
    "TELEGRAM_BOT_USERNAME",
    "jaymovieshubbot",
)

# Only this website account is labelled as the MoviesHub platform owner.
# Override on Render if the Django username changes. The Telegram bot remains
# a separate bot/admin identity and is never treated as a subscriber account.
MOVIESHUB_OWNER_USERNAME = os.getenv("MOVIESHUB_OWNER_USERNAME", "Jayesh_Kalkate").strip()

TELEGRAM_ADMIN_IDS = [
    int(x)
    for x in os.getenv("TELEGRAM_ADMIN_IDS", "").split(",")
    if x.strip()
]

# Process queued webhook updates inside the web process only when no
# dedicated `process_telegram_updates` worker is configured (for example, on a
# free Render plan without background workers). Never run both consumers.
TELEGRAM_INLINE_WORKER = os.getenv("TELEGRAM_INLINE_WORKER", "true").strip().lower() == "true"

# Public invite URL of the main channel (used by verify.html)
TELEGRAM_CHANNEL_URL = os.getenv("TELEGRAM_CHANNEL_URL", "")

TELEGRAM_SECRET = os.getenv("TELEGRAM_SECRET", "")
if not DEBUG and not TELEGRAM_SECRET:
    raise ValueError("TELEGRAM_SECRET environment variable is required.")

CSRF_TRUSTED_ORIGINS = [
    "https://movies-hub-6dhp.onrender.com",
]
if os.getenv("BASE_URL", "").startswith("https://"):
    CSRF_TRUSTED_ORIGINS.append(os.environ["BASE_URL"].rstrip("/"))
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(CSRF_TRUSTED_ORIGINS))
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    CSRF_TRUSTED_ORIGINS.append("https://" + os.environ["RENDER_EXTERNAL_HOSTNAME"])

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


# ============================================================
# TELEGRAM USER SESSION (backfill_telegram command)
# ============================================================
# API_ID / API_HASH from https://my.telegram.org
TELEGRAM_API_ID = os.getenv("TELEGRAM_API_ID", "").strip()
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
TELEGRAM_USER_SESSION = os.getenv("TELEGRAM_USER_SESSION", "").strip()

if TELEGRAM_API_ID and TELEGRAM_API_HASH:
    logger.info("Telegram user session available (backfill enabled).")
else:
    logger.debug(
        "TELEGRAM_API_ID / TELEGRAM_API_HASH not set — "
        "backfill_telegram will be unavailable."
    )


# ============================================================
# BASE URL
# ============================================================
BASE_URL = os.getenv(
    "BASE_URL",
    "https://movies-hub-6dhp.onrender.com",
).rstrip("/")

SCENESEEK_BASE_URL = os.getenv(
    "SCENESEEK_BASE_URL",
    "https://sceneseek-web.onrender.com",
).rstrip("/")
WATCH_PROVIDER_REGION = os.getenv("WATCH_PROVIDER_REGION", "IN").strip().upper() or "IN"


# ============================================================
# COOKIE / BROWSER SECURITY
# ============================================================
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = False  # avoid a DB write on every request
CSRF_COOKIE_HTTPONLY = False
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

SECURE_SSL_REDIRECT = not DEBUG
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]  # platform health checks arrive over plain HTTP
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
X_FRAME_OPTIONS = "DENY"


# ============================================================
# EMAIL
# ============================================================
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER or "noreply@movieshub.com"


# ============================================================
# CONTACT INFO (consumed by views.contact → home/contact.html)
# ============================================================
CONTACT_EMAIL       = os.getenv("CONTACT_EMAIL", "kalkatejayesh@gmail.com")
CONTACT_INSTAGRAM   = os.getenv("CONTACT_INSTAGRAM", "")
CONTACT_LINKEDIN    = os.getenv("CONTACT_LINKEDIN", "")
CONTACT_GITHUB      = os.getenv("CONTACT_GITHUB", "")
CONTACT_PORTFOLIO   = os.getenv("CONTACT_PORTFOLIO", "")
CONTACT_BOT_URL     = os.getenv("CONTACT_BOT_URL", "")
CONTACT_GROUP_URL   = os.getenv("CONTACT_GROUP_URL", "")
CONTACT_CHANNEL_URL = os.getenv("CONTACT_CHANNEL_URL", "")


# ============================================================
# EXTERNAL APIs
# ============================================================

# Optional. If set, the YouTube Data API v3 is used for the search.
# Free tier: 10 000 units/day — a search costs 100 units, so ~100 lookups/day.
# https://console.cloud.google.com/apis/library/youtube.googleapis.com
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")

# ---- TMDB ----
TMDB_API_KEY = os.getenv("TMDB_API_KEY", "").strip()

if not TMDB_API_KEY:
    if DEBUG:
        logger.warning("TMDB_API_KEY not found. Metadata lookup is disabled.")
    else:
        raise ValueError("TMDB_API_KEY environment variable is required.")
else:
    if not re.fullmatch(r"[A-Fa-f0-9]{32}", TMDB_API_KEY):
        logger.warning(
            "TMDB_API_KEY format looks unusual (expected 32 hex characters)."
        )
    logger.info("TMDB API key loaded successfully.")

TMDB_BASE_URL = os.getenv(
    "TMDB_BASE_URL", "https://api.themoviedb.org/3",
).rstrip("/")
TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p"

# ---- TVMaze ----
TVMAZE_BASE_URL = os.getenv(
    "TVMAZE_BASE_URL", "https://api.tvmaze.com",
).rstrip("/")

# ---- Jikan ----
JIKAN_BASE_URL = os.getenv(
    "JIKAN_BASE_URL", "https://api.jikan.moe/v4",
).rstrip("/")

# ---- AniList ----
ANILIST_URL = os.getenv(
    "ANILIST_URL", "https://graphql.anilist.co",
).rstrip("/")

# ---- Google Gemini (AI Studio free tier) ----
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip()

if GEMINI_API_KEY:
    logger.info("Gemini AI search enabled (model=%s).", GEMINI_MODEL)
else:
    logger.warning("Gemini AI search disabled (GEMINI_API_KEY missing).")

# Debug-level log of resolved endpoints
logger.debug("TMDB base URL: %s", TMDB_BASE_URL)
logger.debug("TMDB image base URL: %s", TMDB_IMAGE_BASE_URL)
logger.debug("TVMaze base URL: %s", TVMAZE_BASE_URL)
logger.debug("Jikan base URL: %s", JIKAN_BASE_URL)
logger.debug("AniList URL: %s", ANILIST_URL)


# ============================================================
# LOGGING
# ============================================================
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "DEBUG" if DEBUG else "INFO",
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        # App + metadata
        "coremovieshub": {
            "handlers": ["console"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
        "metadata": {
            "handlers": ["console"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
        # Quiet third parties
        "urllib3": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "httpx":   {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "telethon": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
# handlers.py
"""
Telegram bot handlers for MoviesHub.

Handles:
- /start with deep‑link verification
- Membership verification (async)
- Movie upload conversation (admin only)
- /search command
- Automatic channel post processing with full metadata enrichment
"""

import logging
import re
from typing import Optional, List, Dict, Any

from asgiref.sync import sync_to_async
from django.conf import settings
from django.utils import timezone
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler

# ---------------------------------------------------------------------
# Import project models and utilities
# ---------------------------------------------------------------------
from coremovieshub.models import (
    MembershipVerification,
    Category,
    TelegramChannel,
    TelegramMovie,
    TelegramDigestSubscription,
    TelegramWebhookUpdate,
)
from coremovieshub.telegram_utils import check_telegram_membership
from coremovieshub.services.universe_linker import auto_link_movie
from coremovieshub.services.telegram_accounts import sync_channel_membership
from coremovieshub.utils.log_sanitizer import sanitize_external_error

# Import the metadata manager (assumed to be at metadata.manager)
# If not available, fallback to a dummy manager.
try:
    from metadata.manager import get_manager
except ImportError:
    # Fallback: define a dummy manager that returns None
    def get_manager():
        class DummyManager:
            def process_caption(self, caption, filename=None, telegram_file_id=None):
                return None
        return DummyManager()

# Import movie_parser utilities – fallback to simple regex if missing.
try:
    from coremovieshub.utils.movie_parser import (
        clean_caption,
        extract_title,
        extract_quality,
        extract_languages,
        extract_season,
        extract_year,
    )
except ImportError:
    # Fallback implementations
    def clean_caption(text: str) -> str:
        return re.sub(r'\s+', ' ', text).strip()

    def extract_title(text: str) -> Optional[str]:
        # Simple: take first few words or use regex
        # In production, use proper parser
        return text.split('\n')[0].strip()

    def extract_quality(text: str) -> Optional[str]:
        match = re.search(r'\b(480p|720p|1080p|4K|2160p)\b', text, re.I)
        return match.group(1).upper() if match else None

    def extract_languages(text: str) -> List[str]:
        # Simple: look for language names
        langs = []
        for lang in ['Hindi', 'English', 'Tamil', 'Telugu', 'Malayalam', 'Kannada']:
            if re.search(rf'\b{lang}\b', text, re.I):
                langs.append(lang)
        return langs

    def extract_season(text: str) -> Optional[int]:
        match = re.search(r'\bS(\d{1,2})\b', text, re.I)
        return int(match.group(1)) if match else None

    def extract_year(text: str) -> Optional[int]:
        match = re.search(r'\b(19|20)\d{2}\b', text)
        return int(match.group()) if match else None

logger = logging.getLogger(__name__)


async def telegram_queue_error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Persist handler errors so the durable worker can retry the update."""
    error = context.error
    if error:
        # Exception strings can contain request URLs and query-string API keys.
        # Log only the exception class; retain a redacted summary in the queue.
        logger.error("Telegram update handler failed: %s", type(error).__name__)
    else:
        logger.error("Telegram update handler failed without an exception object")
    queue_id = context.application.bot_data.get("_movieshub_queue_id")
    if not queue_id:
        return

    message = sanitize_external_error(
        f"{type(error).__name__}: {error}" if error else "Unknown Telegram handler error"
    )
    # Keep an in-memory marker as a fallback if the database write below fails.
    context.application.bot_data["_movieshub_queue_error"] = message
    await sync_to_async(
        TelegramWebhookUpdate.objects.filter(
            pk=queue_id,
            status=TelegramWebhookUpdate.Status.PROCESSING,
        ).update
    )(last_error=message)

# ------------------- Constants -------------------
REQUIRED_CHANNELS = [settings.MAIN_CHANNEL_ID] if settings.MAIN_CHANNEL_ID else []
ADMIN_IDS = {
    int(x) for x in getattr(settings, "TELEGRAM_ADMIN_IDS", [])
    if str(x).strip()
}
UPLOAD_STATES = range(5)  # TITLE, CATEGORY_STATE, YEAR, QUALITY, UPLOAD
TITLE, CATEGORY_STATE, YEAR, QUALITY, UPLOAD = UPLOAD_STATES




# ------------------- Weekly discovery digest -------------------

@sync_to_async
def _set_digest_subscription(chat_id: int, username: str, active: bool):
    subscription, _ = TelegramDigestSubscription.objects.update_or_create(
        chat_id=chat_id,
        defaults={"username": username or "", "is_active": active},
    )
    return subscription


async def digest_subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Opt a user in to one weekly MoviesHub discovery message."""
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message
    if not chat or not message:
        return
    if str(getattr(chat, "type", "")).lower() != "private":
        await message.reply_text("Please subscribe in a private chat with @MoviesHubBot.")
        return

    await _set_digest_subscription(chat.id, getattr(user, "username", "") or "", True)
    await message.reply_text(
        "✅ You’re subscribed to the weekly MoviesHub discovery digest. "
        "It contains movie discovery links and legal availability searches. "
        "Send /digest_unsubscribe any time to stop."
    )


async def digest_unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Opt out of weekly MoviesHub messages."""
    chat = update.effective_chat
    message = update.effective_message
    if not chat or not message:
        return
    if str(getattr(chat, "type", "")).lower() != "private":
        await message.reply_text("Manage your digest subscription in a private chat.")
        return

    await sync_to_async(
        TelegramDigestSubscription.objects.filter(chat_id=chat.id).update
    )(is_active=False)
    await message.reply_text("You’re unsubscribed from the weekly MoviesHub digest.")


# ------------------- Helper Functions -------------------

def user_has_admin_access(user_id: int) -> bool:
    """Check if the user is in the admin list."""
    return user_id in ADMIN_IDS


def _extract_trailer_url(metadata: dict) -> str:
    """
    Pull a trailer URL out of the metadata dict produced by the
    metadata manager. Supports the common key variants that TMDB-based
    managers return.
    """
    if not metadata:
        return ""
    # Direct URL first
    for key in ("trailer_url", "trailer", "youtube_url"):
        value = metadata.get(key)
        if value:
            return str(value).strip()
    # Otherwise build one from a YouTube key
    key = metadata.get("trailer_key") or metadata.get("youtube_key")
    if key:
        return f"https://www.youtube.com/watch?v={key}"
    return ""


# ------------------- Database Helpers (async) -------------------

@sync_to_async
def get_categories() -> List[Category]:
    return list(Category.objects.order_by("name"))


@sync_to_async
def get_category(category_id: int) -> Optional[Category]:
    return Category.objects.filter(id=category_id).first()


@sync_to_async
def get_channel_for_category(category: Category) -> Optional[TelegramChannel]:
    return TelegramChannel.objects.filter(category=category).first()


@sync_to_async
def save_movie_record(**kwargs) -> TelegramMovie:
    return TelegramMovie.objects.create(**kwargs)


@sync_to_async
def get_or_create_verification(telegram_id: int):
    return MembershipVerification.objects.get_or_create(
        telegram_id=str(telegram_id),
        defaults={"membership_status": False},
    )


@sync_to_async
def get_verification_by_code(code: str) -> Optional[MembershipVerification]:
    return MembershipVerification.objects.filter(verification_code=code).first()


@sync_to_async
def get_movies_by_title(query: str) -> List[TelegramMovie]:
    return list(
        TelegramMovie.objects.filter(title__icontains=query)
        .select_related("category", "channel")
        .order_by("-created_at")[:10]
    )


@sync_to_async
def get_channel_by_chat_id(chat_id: str) -> Optional[TelegramChannel]:
    channel = (
        TelegramChannel.objects.select_related("category")
        .filter(chat_id=chat_id)
        .first()
    )
    if channel or str(chat_id) != str(getattr(settings, "MAIN_CHANNEL_ID", "") or ""):
        return channel

    # The configured main channel has no TelegramChannel row yet (the usual
    # reason why posts "do not show on the website"): create it automatically.
    category = Category.objects.filter(telegram_channel__isnull=True).order_by("name").first()
    if category is None:
        category, _ = Category.objects.get_or_create(
            name="Movies", defaults={"description": "Auto-created for the main channel"}
        )
        if TelegramChannel.objects.filter(category=category).exists():
            category = Category.objects.create(name="Telegram Uploads")
    channel, _ = TelegramChannel.objects.get_or_create(
        chat_id=str(chat_id),
        defaults={"name": "MoviesHub Main Channel", "category": category},
    )
    logger.info("Auto-registered main Telegram channel %s -> category %s", chat_id, category.name)
    return channel


_PROMO_LINE_RE = re.compile(
    r"(?i)^\W*(files?\s*by|join|powered\s*by|uploaded\s*by|shared\s*by|"
    r"channel|group|support|share|follow|forwarded\s*from|downloaded\s*from)\b"
)


def clean_post_text(text: str) -> str:
    """Strip markdown bold/italics, URLs and promo lines ("Files By @bot", "JOIN @x")."""
    if not text:
        return ""
    kept = []
    for line in text.replace("\r", "").split("\n"):
        line = re.sub(r"https?://\S+|t\.me/\S+", " ", line)
        line = line.replace("**", "").replace("__", "").replace("`", "")
        line = line.strip()
        if not line or _PROMO_LINE_RE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def fallback_metadata(caption: str, filename: str, media) -> Optional[dict]:
    """Metadata built from the caption/filename alone (no TMDB/TVMaze match)."""
    try:
        from metadata.extractor import extract

        for text in (caption.split("\n")[0] if caption else "", filename, caption):
            parsed = extract(text) if text else None
            if parsed and parsed.title:
                break
        else:
            parsed = None
    except Exception:  # noqa: BLE001
        parsed = None

    title = (parsed.title if parsed else "") or ""
    if not title:
        title = (caption.split("\n")[0] if caption else "") or filename or ""
        title = re.sub(r"[._]+", " ", title).strip()
    if not title:
        return None
    detected_type = "movie"
    if parsed:
        try:
            from metadata.detector import ContentType, detect

            content_type = detect(parsed)
            if content_type == ContentType.ANIME:
                detected_type = "anime"
            elif content_type == ContentType.TV:
                detected_type = "series"
        except Exception:  # noqa: BLE001 - caption fallback must remain usable
            if parsed.season is not None or parsed.episode is not None:
                detected_type = "series"
    return {
        "title": title.strip()[:255],
        "year": parsed.year if parsed else None,
        "quality": (parsed.quality if parsed else "") or "",
        "languages": [l.title() for l in (parsed.languages if parsed else [])],
        "content_type": detected_type,
        "season": parsed.season if parsed else None,
        "episode": parsed.episode if parsed else None,
        "overview": "",
        "_provider": "caption_only",
    }


# ------------------- Membership Verification -------------------

async def verify_membership(telegram_id: int, verification_code: str = None) -> str:
    try:
        if verification_code:
            logger.info("Verifying Telegram link code for user %s", telegram_id)
            verification = await get_verification_by_code(verification_code)
            if not verification:
                logger.warning("Verification link code was not found for user %s", telegram_id)
                return "invalid_code"

            # Update telegram_id
            verification.telegram_id = str(telegram_id)
            await sync_to_async(verification.save)()

            # Check membership for all required channels
            all_joined = True
            for ch in REQUIRED_CHANNELS:
                joined = await check_telegram_membership(telegram_id, ch)
                if not joined:
                    logger.info("User %s not a member of channel %s", telegram_id, ch)
                    all_joined = False
                    break

            if all_joined:
                verification.membership_status = True
                verification.verified_at = timezone.now()
                await sync_to_async(verification.save)()
                logger.info("User %s verified successfully", telegram_id)
                return "verified"
            else:
                return "not_member"

        # Path without code (e.g., re‑check)
        # ... (existing logic)
    except Exception as exc:
        logger.warning("Membership verification failed for user %s (%s)", telegram_id, type(exc).__name__)
        return "error"


# ------------------- /start Command -------------------

async def handle_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Create/update a MoviesHub account when someone joins the main channel."""
    change = update.chat_member
    if not change or not getattr(change, "chat", None):
        return

    if settings.MAIN_CHANNEL_ID is None or str(change.chat.id) != str(settings.MAIN_CHANNEL_ID):
        return

    member = change.new_chat_member
    telegram_user = getattr(member, "user", None)
    if not telegram_user or getattr(telegram_user, "is_bot", False):
        return

    profile = {
        "id": telegram_user.id,
        "first_name": getattr(telegram_user, "first_name", ""),
        "last_name": getattr(telegram_user, "last_name", ""),
        "username": getattr(telegram_user, "username", ""),
        "language_code": getattr(telegram_user, "language_code", ""),
    }
    status = getattr(member, "status", "left")
    is_member = getattr(member, "is_member", None)

    try:
        verification = await sync_to_async(sync_channel_membership, thread_sensitive=True)(
            chat_id=change.chat.id,
            telegram_user=profile,
            status=status,
            is_member=is_member,
        )
        if verification:
            logger.info(
                "Synced Telegram channel membership for account_id=%s active=%s created_from_telegram=%s",
                verification.user_id,
                verification.membership_status,
                verification.account_created_from_telegram,
            )
    except Exception as exc:  # noqa: BLE001 - queue retries failed updates
        logger.error("Telegram member sync failed (%s)", type(exc).__name__)
        raise


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command with optional deep‑link verification."""
    user = update.effective_user
    if not user:
        return

    telegram_id = user.id
    raw_code = context.args[0].strip() if context.args else None
    verification_code = None

    # Existing channel subscribers can tap /start once to let MoviesHub
    # identify and sync their account. Telegram does not expose a full roster
    # of historic channel members to bots, so this is the opt-in backfill path.
    if settings.MAIN_CHANNEL_ID is not None:
        try:
            currently_in_channel = await check_telegram_membership(
                telegram_id, settings.MAIN_CHANNEL_ID
            )
            if currently_in_channel:
                profile = {
                    "id": telegram_id,
                    "first_name": getattr(user, "first_name", ""),
                    "last_name": getattr(user, "last_name", ""),
                    "username": getattr(user, "username", ""),
                    "language_code": getattr(user, "language_code", ""),
                }
                await sync_to_async(sync_channel_membership, thread_sensitive=True)(
                    chat_id=settings.MAIN_CHANNEL_ID,
                    telegram_user=profile,
                    status="member",
                    record_join_event=False,
                )
        except Exception as exc:  # noqa: BLE001 - bot must still show its welcome message
            logger.warning("/start member sync failed (%s)", type(exc).__name__)

    if raw_code and raw_code.startswith("verify_"):
        verification_code = raw_code.replace("verify_", "", 1).strip()
        logger.info("Telegram verification link received for user %s", telegram_id)

    # No parameter → welcome message
    if not raw_code:
        keyboard = [[InlineKeyboardButton("🌐 Open Website", url=settings.BASE_URL)]]
        await update.message.reply_text(
            "🎬 Welcome to MoviesHub!\n\n"
            "Join our official channel and MoviesHub will automatically create your website account.\n"
            "Already subscribed? Tap /start here once and MoviesHub will check your channel membership and sync your account.\n"
            "Then open the website and choose ‘Login with Telegram’ to access your account.\n\n"
            "We only use the Telegram profile details Telegram shares with the bot (your Telegram ID, display name, public username and language code when available).\n\n"
            "Subscribe to the weekly discovery digest with /digest_subscribe.\n"
            "Stop it any time with /digest_unsubscribe.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # Invalid code format
    if verification_code is None:
        await update.message.reply_text(
            "⚠️ Invalid verification link.\n\n"
            "Please return to MoviesHub and generate a new verification link."
        )
        return

    # Perform verification
    result = await verify_membership(telegram_id, verification_code)
    logger.info("Verification result for %s: %s", telegram_id, result)

    # Renamed to avoid conflict with Django's messages module
    verification_messages = {
        "verified": (
            "✅ Account verified successfully!\n\n"
            "You can now return to MoviesHub and continue.",
            InlineKeyboardMarkup(
                [[InlineKeyboardButton("🎬 Open MoviesHub", url=settings.BASE_URL)]]
            ),
        ),
        "not_member": (
            "❌ Verification failed.\n\n"
            "Please join the required Telegram channel and try again.",
            None,
        ),
        "invalid_code": (
            "⚠️ Invalid or expired verification link.\n\n"
            "Please generate a new one.",
            None,
        ),
        "verification_not_found": (
            "⚠️ Verification record not found.",
            None,
        ),
        "error": (
            "⚠️ Verification could not be completed.\n\n"
            "Please try again later.",
            None,
        ),
    }
    text, reply_markup = verification_messages.get(result, ("⚠️ Unexpected error.", None))
    await update.message.reply_text(text, reply_markup=reply_markup)


# ------------------- Movie Upload Conversation -------------------

async def upload_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the movie upload conversation (admin only)."""
    if not user_has_admin_access(update.effective_user.id):
        await update.message.reply_text("❌ Only administrators can upload movies.")
        return ConversationHandler.END

    context.user_data.clear()
    await update.message.reply_text("🎬 Enter movie title:")
    return TITLE


async def title_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Store title and ask for category."""
    context.user_data["title"] = update.message.text.strip()
    categories = await get_categories()
    if not categories:
        await update.message.reply_text("❌ No categories found.")
        return ConversationHandler.END

    keyboard = [
        [InlineKeyboardButton(cat.name, callback_data=str(cat.id))]
        for cat in categories
    ]
    await update.message.reply_text(
        "📂 Choose category:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return CATEGORY_STATE


async def category_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Store category ID and ask for year."""
    query = update.callback_query
    await query.answer()
    context.user_data["category_id"] = int(query.data)
    await query.edit_message_text("📅 Enter release year (e.g., 2024):")
    return YEAR


async def year_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Store year (validate) and ask for quality."""
    year_text = update.message.text.strip()
    try:
        year = int(year_text)
        if 1900 <= year <= timezone.now().year + 1:
            context.user_data["year"] = year
        else:
            context.user_data["year"] = None
            await update.message.reply_text("⚠️ Invalid year. Using 'N/A'.")
    except ValueError:
        context.user_data["year"] = None
        await update.message.reply_text("⚠️ Invalid year. Using 'N/A'.")

    await update.message.reply_text("🎥 Enter quality (480p / 720p / 1080p / 4K):")
    return QUALITY


async def quality_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Store quality and ask for file."""
    context.user_data["quality"] = update.message.text.strip()
    await update.message.reply_text("📤 Send the movie file now.")
    return UPLOAD


async def video_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Process uploaded video/document and save to channel & DB."""
    video = update.message.video or update.message.document
    if not video:
        await update.message.reply_text("❌ Please send a video or document file.")
        return UPLOAD

    category = await get_category(context.user_data["category_id"])
    if not category:
        await update.message.reply_text("❌ Category not found.")
        return ConversationHandler.END

    channel = await get_channel_for_category(category)
    if not channel:
        await update.message.reply_text("❌ No Telegram channel configured for this category.")
        return ConversationHandler.END

    await update.message.reply_text("⏳ Uploading movie...")

    caption = (
        f"🎬 {context.user_data['title']}\n"
        f"📅 Year: {context.user_data.get('year', 'N/A')}\n"
        f"🎥 Quality: {context.user_data['quality']}"
    )

    try:
        if update.message.video:
            sent = await context.bot.send_video(
                chat_id=channel.chat_id,
                video=video.file_id,
                caption=caption,
                supports_streaming=True,
            )
        else:
            sent = await context.bot.send_document(
                chat_id=channel.chat_id,
                document=video.file_id,
                caption=caption,
            )
    except Exception as e:
        logger.error(
            "Failed to send media to channel (%s): %s",
            type(e).__name__,
            sanitize_external_error(e, limit=500),
        )
        await update.message.reply_text("❌ Failed to upload movie. Please try again.")
        return ConversationHandler.END

    # Build message link
    chat_id_str = str(channel.chat_id)
    if chat_id_str.startswith("-100"):
        chat_id_str = chat_id_str[4:]
    message_link = f"https://t.me/c/{chat_id_str}/{sent.message_id}"

    # File size (best-effort — Telegram gives us an integer of bytes)
    file_size_bytes = getattr(video, "file_size", None)
    if file_size_bytes:
        if file_size_bytes >= 1024 ** 3:
            file_size_str = f"{round(file_size_bytes / (1024 ** 3), 2)} GB"
        else:
            file_size_str = f"{round(file_size_bytes / (1024 ** 2), 2)} MB"
    else:
        file_size_str = ""

    # Save to database
    movie = await save_movie_record(
        title=context.user_data["title"],
        category=category,
        channel=channel,
        telegram_message_id=sent.message_id,
        telegram_file_id=video.file_id,
        telegram_message_link=message_link,
        year=context.user_data.get("year"),
        quality=context.user_data["quality"],
        description=caption,
        language=", ".join(extract_languages(caption)) if extract_languages(caption) else "",
        season=extract_season(caption),
        file_size=file_size_str,
        file_size_bytes=file_size_bytes,
        # `trailer_url` is intentionally left unset here — the admin can
        # fill it in later via the web CMS / Django admin, or the metadata
        # manager will populate it on channel-post ingestion.
    )

    # Auto-link into the correct multiverse the same way channel posts do.
    try:
        auto_link_movie(movie)
    except Exception:
        logger.exception("auto_link_movie failed for bot upload %s", movie.pk)

    await update.message.reply_text(
        f"✅ Movie uploaded successfully!\n\n🎬 {context.user_data['title']}"
    )
    context.user_data.clear()
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancel upload conversation."""
    context.user_data.clear()
    await update.message.reply_text("❌ Upload cancelled.")
    return ConversationHandler.END


# ------------------- /search Command -------------------

async def search_movies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Search for movies by title."""
    if not context.args:
        await update.message.reply_text("Usage:\n/search movie_name")
        return

    query = " ".join(context.args).strip()
    movies = await get_movies_by_title(query)

    if not movies:
        await update.message.reply_text("❌ No movies found.")
        return

    for movie in movies:
        category = movie.category.name if movie.category else "Unknown"
        year = movie.year or "N/A"
        quality = movie.quality or "N/A"
        link = movie.telegram_message_link or (
            f"https://t.me/c/{str(movie.channel.chat_id)[4:]}/{movie.telegram_message_id}"
            if movie.channel and movie.telegram_message_id else "#"
        )

        text = (
            f"🎬 *{movie.title}*\n"
            f"📂 Category: {category}\n"
            f"📅 Year: {year}\n"
            f"🎥 Quality: {quality}\n\n"
            f"🔗 [Watch on Telegram]({link})"
        )
        await update.message.reply_text(
            text,
            parse_mode="Markdown",
            disable_web_page_preview=True,
        )


# ------------------- Channel Post Handler -------------------

@sync_to_async
def save_movie_from_metadata(
    post,
    channel: TelegramChannel,
    media,
    metadata: dict,
) -> Optional[TelegramMovie]:
    """
    Save or update a TelegramMovie record using enriched metadata from the manager.

    This is where every channel post gets converted into a full
    TelegramMovie row. It also stores the trailer URL when the metadata
    manager provides one, so the movie's "Watch Trailer" button has
    something to point at on the detail page.
    """
    # Build message link
    chat_id = str(channel.chat_id)
    if chat_id.startswith("-100"):
        chat_id = chat_id[4:]
    message_link = f"https://t.me/c/{chat_id}/{post.message_id}"

    # Extract fields from metadata
    title = metadata.get("title", "Untitled Movie")[:255]
    year = metadata.get("year")
    quality = metadata.get("quality") or ""
    languages = metadata.get("languages") or []
    poster = metadata.get("poster") or metadata.get("poster_url")
    banner = metadata.get("backdrop") or metadata.get("backdrop_url") or poster
    clean_caption_text = metadata.get("_clean_caption") or post.caption or ""
    overview = metadata.get("overview") or metadata.get("description") or clean_caption_text
    rating = metadata.get("rating") or metadata.get("vote_average")
    release_date_str = metadata.get("release_date")
    tmdb_id = metadata.get("external_id") or metadata.get("tmdb_id")
    runtime = metadata.get("runtime")
    genres = metadata.get("genres")
    season = metadata.get("season")
    episode = metadata.get("episode")

    raw_content_type = str(metadata.get("content_type") or "movie").lower()
    if raw_content_type in {"tv", "tvshow", "series"}:
        content_type = "series"
    elif raw_content_type in {"anime", "documentary"}:
        content_type = raw_content_type
    else:
        content_type = "series" if season is not None or episode is not None else "movie"

    # Trailer — direct URL or YouTube key, per what the manager returned.
    trailer_url = _extract_trailer_url(metadata)

    # Type conversions
    try:
        rating = float(rating) if rating is not None else None
    except (TypeError, ValueError):
        rating = None

    release_date = None
    if isinstance(release_date_str, str):
        try:
            release_date = timezone.datetime.strptime(release_date_str, "%Y-%m-%d").date()
        except ValueError:
            pass

    try:
        tmdb_id = int(tmdb_id) if tmdb_id is not None else None
    except (TypeError, ValueError):
        tmdb_id = None

    try:
        runtime = int(runtime) if runtime is not None else None
    except (TypeError, ValueError):
        runtime = None

    try:
        season = int(season) if season is not None else None
    except (TypeError, ValueError):
        season = None
    try:
        episode = int(episode) if episode is not None else None
    except (TypeError, ValueError):
        episode = None

    # Duration
    if runtime:
        duration = runtime
    elif hasattr(media, "duration") and media.duration:
        duration = media.duration // 60
    else:
        duration = None

    # File size
    file_size_bytes = getattr(media, "file_size", None)
    if file_size_bytes:
        if file_size_bytes >= 1024 ** 3:
            file_size = f"{round(file_size_bytes / (1024 ** 3), 2)} GB"
        else:
            file_size = f"{round(file_size_bytes / (1024 ** 2), 2)} MB"
    else:
        file_size = ""

    language = ", ".join(sorted(set(languages))) if languages else ""

    # Genres: metadata may give a list, a dict, or a string.
    if isinstance(genres, list):
        genres_str = ", ".join(str(g) for g in genres)
    elif isinstance(genres, dict):
        genres_str = ", ".join(str(v) for v in genres.values())
    else:
        genres_str = str(genres or "")

    defaults = {
        "title": title,
        "content_type": content_type,
        "category": channel.category,
        "release_date": release_date,
        "year": year,
        "season": season,
        "episode": episode,
        "telegram_file_id": media.file_id,
        "telegram_message_link": message_link,
        "quality": quality,
        "description": clean_caption_text,
        "poster": poster,
        "banner": banner,
        "overview": overview,
        "rating": rating,
        "tmdb_id": tmdb_id,
        "file_size": file_size,
        "file_size_bytes": file_size_bytes,
        "duration": duration,
        "language": language,
        "genres": genres_str,
        # NEW: persisted trailer URL — only written if the manager
        # actually returned one, so an existing manual value is never
        # clobbered with an empty string.
        **({"trailer_url": trailer_url} if trailer_url else {}),
    }

    movie, created = TelegramMovie.objects.get_or_create(
        telegram_message_id=post.message_id,
        channel=channel,
        defaults=defaults,
    )

    if not created:
        updated = False
        for key, value in defaults.items():
            if getattr(movie, key) != value:
                setattr(movie, key, value)
                updated = True
        if updated:
            movie.save()
            logger.info("Movie updated: %s", movie.title)
    else:
        logger.info("Movie saved: %s (ID %s)", movie.title, movie.pk)

    # Auto-distribute into the multiverse: if this title matches a known
    # cinematic universe (see coremovieshub/universe_data.py), link it in
    # automatically — no manual admin step needed. Never blocks the save.
    membership = auto_link_movie(movie)
    if membership:
        logger.info(
            "🌌 '%s' auto-linked to universe '%s' (#%s)",
            movie.title, membership.universe.name, membership.watch_order,
        )

    return movie


async def handle_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    post = update.channel_post or update.message
    if not post:
        return

    media = post.video or post.document
    if not media:
        logger.info("No media found in post.")
        return

    chat_id = str(post.chat.id)
    channel = await get_channel_by_chat_id(chat_id)
    if not channel:
        logger.warning(
            "Channel %s is not registered: set MAIN_CHANNEL_ID=%s in Render (or add it in Django admin).",
            chat_id, chat_id,
        )
        return

    raw_caption = post.caption or ""
    caption = clean_post_text(raw_caption)
    filename = ""
    if hasattr(post, "document") and post.document:
        filename = post.document.file_name or ""
    elif hasattr(post, "video") and post.video:
        filename = getattr(post.video, "file_name", "") or ""
    # Generic names such as "video.mp4" carry no title information.
    if re.fullmatch(r"(?i)(video|vid|file|document)[\w\- ]*\.\w{2,4}", filename or ""):
        filename = ""

    manager = get_manager()
    if manager is None:
        logger.error("Metadata manager not available.")
        raise RuntimeError("Metadata manager is not available")

    # Await the async method on the metadata manager.
    metadata = await manager.process_caption(
        caption=caption,
        filename=filename,
        telegram_file_id=media.file_id,
    )

    if not metadata:
        # No catalogue match (new release, regional film, CAM/HDTC rip...).
        # Still publish the title from the caption so it shows on the website.
        metadata = fallback_metadata(caption, filename, media)
        if not metadata:
            logger.info("No usable title for Telegram message id=%s; skipping", post.message_id)
            return
        logger.info("No catalogue match for message id=%s; saving from caption", post.message_id)

    metadata["_clean_caption"] = caption

    # Save movie – synchronous, but wrapped with @sync_to_async
    await save_movie_from_metadata(post, channel, media, metadata)
    logger.info("Movie processing complete for message %s", post.message_id)

from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
import re
from datetime import timedelta

# =====================================================
# CUSTOM USER
# =====================================================

class CustomUser(AbstractUser):
    def __str__(self):
        return self.username


# =====================================================
# CATEGORY
# =====================================================

class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True, blank=True)
    description = models.TextField(blank=True)
    icon = models.CharField(
        max_length=50,
        blank=True,
        help_text="Emoji icon"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


# =====================================================
# WEBSITE VIDEOS
# =====================================================

class Video(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    thumbnail = models.ImageField(upload_to="thumbnails/")
    video_file = models.FileField(upload_to="videos/")

    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.title


# =====================================================
# LEGACY ACCOUNT ACCESS RECORD
# Kept under its original model/table name to preserve existing database data.
# Visitor Telegram verification has been removed; only admin pause metadata is active.
# =====================================================

class MembershipVerification(models.Model):
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE
    )

    telegram_id = models.CharField(
        max_length=50,
        blank=True,
        null=True
    )

    telegram_username = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    telegram_language_code = models.CharField(
        max_length=20,
        blank=True,
        default="",
        help_text="Language code exposed by Telegram, when available.",
    )

    account_created_from_telegram = models.BooleanField(
        default=False,
        help_text="True when this MoviesHub account was created after Telegram channel membership was confirmed.",
    )

    membership_status = models.BooleanField(default=False)

    verification_code = models.CharField(
        max_length=64,
        unique=True,
        blank=True,
        null=True
    )

    verified_at = models.DateTimeField(
        blank=True,
        null=True
    )

    admin_paused = models.BooleanField(
        default=False,
        help_text="Staff can pause MoviesHub access without changing Telegram membership.",
    )
    admin_note = models.TextField(blank=True, default="")
    admin_paused_at = models.DateTimeField(blank=True, null=True)
    admin_paused_by = models.ForeignKey(
        "coremovieshub.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="paused_telegram_accounts",
    )
    was_active_before_admin_pause = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["telegram_id"],
                condition=models.Q(telegram_id__isnull=False) & ~models.Q(telegram_id=""),
                name="unique_telegram_membership_id",
            ),
        ]

    def __str__(self):
        state = "Access paused" if self.admin_paused else "Account active"
        return f"{self.user.username} - {state}"


# =====================================================
# TELEGRAM CHANNELS
# =====================================================

class UserActivityEvent(models.Model):
    """Auditable user and staff actions in MoviesHub."""

    class EventType(models.TextChoices):
        ACCOUNT_CREATED = "account_created", "Account created"
        # Retained as historical event labels for existing audit rows only.
        CHANNEL_JOINED = "channel_joined", "Joined Telegram channel"
        CHANNEL_LEFT = "channel_left", "Left Telegram channel"
        CHANNEL_REMOVED = "channel_removed", "Removed from Telegram channel"
        TELEGRAM_LOGIN = "telegram_login", "Signed in with Telegram"
        LOGIN = "login", "Signed in"
        LOGOUT = "logout", "Signed out"
        PROFILE_UPDATED = "profile_updated", "Profile updated"
        MOVIE_VIEWED = "movie_viewed", "Viewed movie"
        TRAILER_PLAYED = "trailer_played", "Played trailer"
        MOVIE_DOWNLOAD = "movie_download", "Requested movie download"
        WATCHLIST_ADDED = "watchlist_added", "Added to watchlist"
        WATCHLIST_REMOVED = "watchlist_removed", "Removed from watchlist"
        LIBRARY_STATUS_UPDATED = "library_status_updated", "Updated personal library status"
        MOVIE_RATED = "movie_rated", "Rated movie"
        SEARCHED = "searched", "Searched movie library"
        CONTENT_REQUESTED = "content_requested", "Requested content"
        CONTENT_REQUEST_UPDATED = "content_request_updated", "Content request updated"
        CONTENT_REQUEST_PUBLISHED = "content_request_published", "Requested content published"
        ADMIN_ADDED = "admin_added", "Added by staff"
        ADMIN_PAUSED = "admin_paused", "Access paused by staff"
        ADMIN_RESUMED = "admin_resumed", "Access resumed by staff"
        ADMIN_NOTE_UPDATED = "admin_note_updated", "Staff note updated"
        ADMIN_DELETED = "admin_deleted", "Account deleted by staff"

    user = models.ForeignKey(
        "coremovieshub.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity_events",
    )
    actor = models.ForeignKey(
        "coremovieshub.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user_management_actions",
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices, db_index=True)
    summary = models.CharField(max_length=255)
    target_username = models.CharField(max_length=150, blank=True, default="")
    target_telegram_id = models.CharField(max_length=50, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="user_activity_user_date_idx"),
            models.Index(fields=["event_type", "-created_at"], name="user_activity_type_date_idx"),
        ]

    def __str__(self):
        return f"{self.summary} ({self.created_at:%Y-%m-%d %H:%M})"


class TelegramChannel(models.Model):
    name = models.CharField(max_length=100, unique=True)

    chat_id = models.CharField(
        max_length=50,
        unique=True,
        help_text="Telegram Channel ID (Example: -1001234567890)"
    )
    public_username = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="Public Telegram channel username without @. Synced from Telegram when the bot receives channel updates.",
    )
    invite_link = models.URLField(
        blank=True,
        default="",
        help_text="Optional current Telegram invite link for private channels. Keep it updated if Telegram revokes it.",
    )

    category = models.OneToOneField(
        Category,
        on_delete=models.CASCADE,
        related_name="telegram_channel"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.category.name})"


# =====================================================
# TMDB MOVIE
# =====================================================

class TMDBMovie(models.Model):
    title = models.CharField(
        max_length=500,
        db_index=True,
    )

    title_normalized = models.CharField(
        max_length=500,
        db_index=True,
        blank=True,
    )

    tmdb_id = models.IntegerField(
        unique=True,
        null=True,
        blank=True,
        db_index=True,
    )
    
    last_updated = models.DateTimeField(auto_now=True)  

    backdrop_path = models.TextField(
        blank=True,
        default="",          # <-- added default
    )

    poster_path = models.TextField(
        blank=True,
        default="",          # <-- added default
    )

    overview = models.TextField(
        blank=True,
        default="",          # <-- added default
    )

    genres = models.TextField(
        blank=True,
        default="",          # <-- added default
    )

    release_date = models.DateField(
        null=True,
        blank=True,
    )

    vote_average = models.FloatField(
        null=True,
        blank=True,
    )

    original_title = models.CharField(
        max_length=500,
        blank=True,
        default=""
    )

    original_language = models.CharField(
        max_length=20,
        blank=True,
        default=""
    )

    runtime = models.PositiveIntegerField(
        null=True,
        blank=True,
        default=None,        # <-- added default=None
        help_text="Runtime in minutes"
    )

    status = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )
    
    tagline = models.CharField(
        max_length=500,
        blank=True,
        default=""
    )
    
    budget = models.BigIntegerField(
        null=True,
        blank=True
    )
    
    revenue = models.BigIntegerField(
        null=True,
        blank=True
    )
    
    production_companies = models.TextField(
        blank=True,
        default=""
    )
    
    production_countries = models.TextField(
        blank=True,
        default=""
    )
    
    spoken_languages = models.TextField(
        blank=True,
        default=""
    )
    
    vote_count = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    # -------------------------------------------------
    # Trailer metadata (new)
    # -------------------------------------------------
    trailer_key = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="YouTube video key (e.g. 'dQw4w9WgXcQ').",
    )
    trailer_site = models.CharField(
        max_length=30,
        blank=True,
        default="YouTube",
        help_text="Hosting site for the trailer (YouTube, Vimeo, …).",
    )

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if self.title:
            self.title_normalized = re.sub(
                r"[^\w\s]",
                " ",
                self.title.lower()
            )
            self.title_normalized = re.sub(
                r"\s+",
                " ",
                self.title_normalized
            ).strip()
        super().save(*args, **kwargs)

    # -------------------------------------------------
    # Trailer URL helper (new)
    # -------------------------------------------------
    @property
    def trailer_url(self) -> str:
        """
        Build a canonical watch URL for the trailer from `trailer_key`
        and `trailer_site`. Returns '' if no key is stored.
        """
        if not self.trailer_key:
            return ""
        site = (self.trailer_site or "YouTube").lower()
        if site == "youtube":
            return f"https://www.youtube.com/watch?v={self.trailer_key}"
        if site == "vimeo":
            return f"https://vimeo.com/{self.trailer_key}"
        # Unknown site — return the bare key so templates can decide
        return self.trailer_key

    class Meta:
        indexes = [
            models.Index(fields=["title"]),
            models.Index(fields=["title_normalized"]),
            models.Index(fields=["release_date"]),
            models.Index(fields=["vote_average"]),
        ]


# =====================================================
# TELEGRAM MOVIES
# =====================================================

class TelegramMovie(models.Model):

    CONTENT_TYPES = (
        ("movie", "Movie"),
        ("series", "Series"),
        ("anime", "Anime"),
        ("documentary", "Documentary"),
        ("tvshow", "TV Show"),
    )

    STATUS_CHOICES = (
        ("ongoing", "Ongoing"),
        ("completed", "Completed"),
        ("upcoming", "Upcoming"),
    )

    title = models.CharField(max_length=300)

    slug = models.SlugField(
        max_length=300,
        unique=True,
        blank=True,
        db_index=True,
    )

    content_type = models.CharField(
        max_length=20,
        choices=CONTENT_TYPES,
        default="movie",
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    channel = models.ForeignKey(
        TelegramChannel,
        on_delete=models.CASCADE,
        related_name="movies",
    )

    telegram_message_id = models.BigIntegerField(
        blank=True,
        null=True,
    )

    telegram_file_id = models.TextField(
        blank=True,
        null=True,
    )

    telegram_file_parts = models.JSONField(
        blank=True,
        default=list,
        help_text=(
            "Ordered Telegram Bot API file IDs for this title. Use every part ID "
            "in binary-split order to reassemble a large source file. Empty means "
            "use telegram_file_id only."
        ),
    )

    download_filename = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Optional output filename including its extension, e.g. Film.mkv.",
    )

    telegram_message_link = models.URLField(
        blank=True,
        null=True,
    )

    year = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    release_date = models.DateField(
        null=True,
        blank=True,
    )

    quality = models.CharField(
        max_length=20,
        blank=True,
        default="",          # <-- added default
    )

    language = models.CharField(
        max_length=50,
        blank=True,
        default="",          # <-- added default
    )

    duration = models.PositiveIntegerField(
        null=True,
        blank=True,
        default=None,        # <-- added default=None
        help_text="Duration in minutes",
    )

    poster = models.URLField(
        blank=True,
        null=True,
    )

    banner = models.URLField(
        blank=True,
        null=True,
    )

    overview = models.TextField(
        blank=True,
        default="",
    )

    rating = models.FloatField(
        null=True,
        blank=True,
    )

    description = models.TextField(
        blank=True,
        default="",
        help_text="Telegram caption or custom notes",
    )

    file_size = models.CharField(
        max_length=30,
        blank=True,
        default="",          # <-- added default
    )

    file_size_bytes = models.BigIntegerField(
        null=True,
        blank=True,
    )

    DOWNLOAD_RIGHTS_CHOICES = (
        ("licensed", "Licensed distribution rights"),
        ("permission", "Written permission granted"),
        ("public_domain", "Public-domain content"),
        ("original", "Owned or produced by MoviesHub"),
    )
    download_authorized = models.BooleanField(
        default=False,
        help_text=(
            "Enable Telegram channel handoff only after verifying that MoviesHub "
            "has the legal right to distribute this file. Telegram availability is not proof of rights."
        ),
    )
    download_rights_basis = models.CharField(
        max_length=20,
        choices=DOWNLOAD_RIGHTS_CHOICES,
        blank=True,
        default="",
        help_text="Document the legal basis for Telegram channel distribution. Required before the Telegram handoff is enabled.",
    )
    download_rights_reference = models.URLField(
        blank=True,
        default="",
        help_text="Internal reference to the licence, permission record or public-domain evidence. Keep private evidence behind appropriate access controls.",
    )
    DOWNLOAD_RIGHTS_STATUS_CHOICES = (
        ("not_reviewed", "Not reviewed"),
        ("pending", "Pending evidence / review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    )
    download_rights_status = models.CharField(
        max_length=20,
        choices=DOWNLOAD_RIGHTS_STATUS_CHOICES,
        default="not_reviewed",
        db_index=True,
    )
    download_rights_scope = models.CharField(
        max_length=300,
        blank=True,
        default="",
        help_text="Exact permission scope, including whether Telegram channel distribution is allowed and any territory or format restrictions.",
    )
    download_rights_valid_until = models.DateField(
        null=True,
        blank=True,
        help_text="Leave blank only when the permission has no stated expiry.",
    )
    download_rights_review_notes = models.TextField(
        blank=True,
        default="",
        help_text="Internal reviewer notes. Do not place confidential contract text here unless storage access is restricted.",
    )
    download_rights_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="movie_rights_reviews",
    )
    download_rights_reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="completed",
    )

    season = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    episode = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    tags = models.CharField(
        max_length=500,
        blank=True,
        default="",          # <-- added default
        help_text="Comma separated tags",
    )

    tmdb_id = models.IntegerField(
        null=True,
        blank=True,
        db_index=True,
    )

    views = models.PositiveIntegerField(default=0)
    downloads = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,       # <-- index added
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        db_index=True,       # <-- index added
    )
    
    genres = models.CharField(
        max_length=500,
        blank=True,
        default="",
        help_text="Comma-separated genres (e.g., Action, Sci-Fi)",
    )

    # -------------------------------------------------
    # Trailer (new)
    # -------------------------------------------------
    trailer_url = models.URLField(
        blank=True,
        null=True,
        help_text=(
            "Direct trailer link (YouTube/TMDB). "
            "Separate from the Telegram movie file — used only by the "
            "'Watch Trailer' button on the movie detail page."
        ),
    )
    
    class Meta:
        ordering = ["-created_at", "-id"]   # <-- better ordering
        verbose_name = "Telegram Movie"
        verbose_name_plural = "Telegram Movies"

        indexes = [
            models.Index(fields=["title"]),
            models.Index(fields=["slug"]),
            models.Index(fields=["tmdb_id"]),
            models.Index(fields=["telegram_message_id"]),
            models.Index(fields=["content_type"]),
            models.Index(fields=["status"]),
            models.Index(fields=["category"]),
            models.Index(fields=["channel"]),
            models.Index(fields=["created_at"]),
            # Additional indexes from your recommendations
            models.Index(fields=["year"]),
            models.Index(fields=["quality"]),
            models.Index(fields=["language"]),
            models.Index(fields=["is_featured"]),
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["telegram_message_id", "channel"],
                condition=models.Q(telegram_message_id__isnull=False),
                name="unique_channel_message",
            )
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title.strip())[:90] or "movie"   # <-- strip()
            slug = base_slug
            counter = 1
            while TelegramMovie.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def download_rights_is_expired(self):
        return bool(
            self.download_rights_valid_until
            and self.download_rights_valid_until < timezone.localdate()
        )

    @property
    def download_rights_effective_status(self):
        if self.download_rights_status == "approved" and self.download_rights_is_expired:
            return "expired"
        return self.download_rights_status or "not_reviewed"

    @property
    def download_rights_verified(self):
        """Only an audited, in-scope, non-expired staff approval enables delivery."""
        return bool(
            self.download_authorized
            and self.download_rights_status == "approved"
            and self.download_rights_basis
            and self.download_rights_reference
            and self.download_rights_scope
            and self.download_rights_reviewed_by is not None
            and self.download_rights_reviewed_at is not None
            and not self.download_rights_is_expired
        )

    # -------------------------------------------------
    # Convenience: resolved trailer (own field first,
    # then TMDB lookup is done in the view, not here)
    # -------------------------------------------------
    @property
    def has_trailer(self) -> bool:
        return bool(self.trailer_url)

    def get_telegram_download_file_ids(self) -> list[str]:
        """Return ordered file IDs for this title, falling back to its legacy ID."""
        parts = self.telegram_file_parts
        if isinstance(parts, list):
            ordered = [str(value).strip() for value in parts if value is not None and str(value).strip()]
            if ordered:
                return list(dict.fromkeys(ordered))
        return [self.telegram_file_id] if self.telegram_file_id else []

    def get_telegram_message_url(self) -> str:
        """Return a trusted Telegram post URL, deriving a private-channel URL if possible.

        The website never proxies a media file. It sends the member to the original
        Telegram post, where Telegram handles file size, delivery and account access.
        """
        from urllib.parse import urlsplit

        stored_url = (self.telegram_message_link or "").strip()
        message_id = self.telegram_message_id
        if not message_id or not self.channel_id:
            # A manually recorded, valid post URL can still be used when the
            # numeric message id was not imported separately.
            try:
                parsed = urlsplit(stored_url)
                if parsed.scheme == "https" and (parsed.hostname or "").lower() in {"t.me", "telegram.me"} and len([p for p in parsed.path.split("/") if p]) >= 2 and not parsed.username and not parsed.password and parsed.port in (None, 443):
                    return stored_url
            except ValueError:
                pass
            return ""

        # Prefer the public permalink when the channel has a public username.
        # A t.me/c/... permalink is private and only opens for channel members.
        username = (getattr(self.channel, "public_username", "") or "").strip().lstrip("@").strip("/")
        if username and all(ch.isalnum() or ch == "_" for ch in username):
            return f"https://t.me/{username}/{message_id}"

        if stored_url:
            try:
                parsed = urlsplit(stored_url)
                hostname = (parsed.hostname or "").lower()
                if parsed.scheme.lower() == "https" and hostname in {"t.me", "telegram.me"} and len([part for part in parsed.path.split("/") if part]) >= 2 and not parsed.username and not parsed.password and parsed.port in (None, 443):
                    # For private channel links retain the original permalink.
                    return stored_url
            except ValueError:
                pass

        chat_id = str(self.channel.chat_id or "").strip()
        if chat_id.startswith("-100") and chat_id[4:].isdigit():
            return f"https://t.me/c/{chat_id[4:]}/{message_id}"
        return ""

    @property
    def telegram_distribution_verified(self) -> bool:
        """Allow a recorded staff-approved distribution scope unless it explicitly excludes Telegram.

        The approval record itself remains mandatory (authorization, legal basis, evidence,
        scope, reviewer, review timestamp and non-expired validity). The scope no longer
        has to contain the literal word "Telegram"; common territory-only values such as
        "worldwide" are accepted. Explicit restrictions such as "website only" or
        "no Telegram distribution" continue to block the handoff.
        """
        if not self.download_rights_verified:
            return False

        scope = " ".join((self.download_rights_scope or "").casefold().split())
        explicit_exclusions = (
            "website only",
            "website distribution only",
            "website downloads only",
            "web only",
            "no telegram",
            "not telegram",
            "telegram not included",
            "telegram not authorized",
            "telegram excluded",
            "excluding telegram",
            "without telegram",
            "telegram distribution prohibited",
        )
        return not any(term in scope for term in explicit_exclusions)

    @property
    def can_open_on_telegram(self) -> bool:
        """A reviewed title with a trusted Telegram post can be handed off."""
        return bool(self.telegram_distribution_verified and self.get_telegram_message_url())

    @property
    def has_download(self) -> bool:
        """True only when a rights-approved Telegram post handoff is available."""
        return self.can_open_on_telegram


# =====================================================
# SAVE CHANNEL (Helper function – kept as is)
# =====================================================

def save_channel_movie(message, channel, **extra_data):
    telegram_message_id = message.message_id
    movie, created = TelegramMovie.objects.get_or_create(
        telegram_message_id=telegram_message_id,
        channel=channel,
        defaults={
            'title': message.caption or "Untitled",
            # ... other fields
        }
    )
    if created:
        pass
    else:
        pass
    return movie, created


def content_request_due_at():
    """Default service target: twelve hours after a request is created."""
    return timezone.now() + timedelta(hours=12)


class DownloadRightsReviewAudit(models.Model):
    """Immutable snapshot of each staff rights-review decision."""

    movie = models.ForeignKey(
        "coremovieshub.TelegramMovie",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="download_rights_audit_events",
    )
    movie_title = models.CharField(max_length=255)
    decision = models.CharField(max_length=20)
    rights_basis = models.CharField(max_length=20, blank=True, default="")
    evidence_reference = models.URLField(blank=True, default="")
    distribution_scope = models.CharField(max_length=300, blank=True, default="")
    valid_until = models.DateField(null=True, blank=True)
    reviewer_notes = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="download_rights_audit_events",
    )
    reviewed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_at", "-pk"]
        indexes = [
            models.Index(fields=["reviewed_at"], name="rights_audit_reviewed_idx"),
            models.Index(fields=["movie", "reviewed_at"], name="rights_audit_movie_review_idx"),
        ]

    def __str__(self):
        return f"{self.movie_title} — {self.decision} ({self.reviewed_at:%Y-%m-%d %H:%M})"


class ContentRequest(models.Model):
    """A member's request for a title that is not currently in the library."""

    class ContentType(models.TextChoices):
        MOVIE = "movie", "Movie"
        SERIES = "series", "Series / TV show"
        ANIME = "anime", "Anime"
        DOCUMENTARY = "documentary", "Documentary"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NEW = "new", "New"
        REVIEWING = "reviewing", "Reviewing"
        SEARCHING = "searching", "Finding the content"
        PUBLISHED = "published", "Published on MoviesHub"
        UNAVAILABLE = "unavailable", "Not available"
        CLOSED = "closed", "Closed"

    requester = models.ForeignKey(
        "coremovieshub.CustomUser",
        on_delete=models.CASCADE,
        related_name="content_requests",
    )
    title = models.CharField(max_length=180)
    content_type = models.CharField(
        max_length=20, choices=ContentType.choices, default=ContentType.MOVIE
    )
    release_year = models.PositiveSmallIntegerField(null=True, blank=True)
    language = models.CharField(max_length=60, blank=True, default="")
    preferred_quality = models.CharField(max_length=30, blank=True, default="")
    reference_url = models.URLField(max_length=500, blank=True, default="")
    details = models.TextField(max_length=1500, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.NEW, db_index=True
    )
    staff_note = models.TextField(blank=True, default="")
    published_movie = models.ForeignKey(
        "coremovieshub.TelegramMovie",
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="fulfilled_content_requests",
    )
    submitted_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    due_at = models.DateTimeField(default=content_request_due_at, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    requester_notified_at = models.DateTimeField(null=True, blank=True)
    notification_channels = models.JSONField(default=list, blank=True)
    notification_error = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-submitted_at", "-id"]
        indexes = [
            models.Index(fields=["status", "due_at"], name="cr_status_due_idx"),
            models.Index(fields=["requester", "-submitted_at"], name="cr_user_date_idx"),
        ]

    def __str__(self):
        return f"{self.title} — {self.requester.username}"

    @property
    def is_overdue(self):
        return (
            self.status not in {self.Status.PUBLISHED, self.Status.UNAVAILABLE, self.Status.CLOSED}
            and self.due_at < timezone.now()
        )

    @property
    def is_open(self):
        return self.status not in {self.Status.PUBLISHED, self.Status.UNAVAILABLE, self.Status.CLOSED}


# =====================================================
# USER WATCHLIST
# =====================================================

class WatchList(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    movie = models.ForeignKey(TelegramMovie, on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "movie"], name="unique_watchlist")
        ]

    def __str__(self):
        return f"{self.user.username} - {self.movie.title}"


class PersonalLibraryEntry(models.Model):
    """A user's current relationship with a movie or series."""

    STATUS_CHOICES = (
        ("watching", "Currently Watching"),
        ("watched", "Watched"),
        ("favorite", "Favorites"),
        ("not_interested", "Not Interested"),
    )

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="library_entries"
    )
    movie = models.ForeignKey(
        TelegramMovie, on_delete=models.CASCADE, related_name="library_entries"
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "movie"], name="unique_personal_library_entry"
            )
        ]
        indexes = [models.Index(fields=["user", "status", "updated_at"], name="pl_user_status_upd_idx")]
        ordering = ["-updated_at", "-id"]

    def __str__(self):
        return f"{self.user.username} - {self.movie.title} ({self.status})"


# =====================================================
# USER MOVIE RATINGS
# =====================================================

class MovieRating(models.Model):
    """A signed-in user's 1–10 rating for a MoviesHub title."""

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="movie_ratings",
    )
    movie = models.ForeignKey(
        TelegramMovie,
        on_delete=models.CASCADE,
        related_name="user_ratings",
    )
    score = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(10),
        ],
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "movie"],
                name="unique_user_movie_rating",
            ),
            models.CheckConstraint(
                condition=models.Q(score__gte=1) & models.Q(score__lte=10),
                name="movie_rating_score_1_10",
            ),
        ]
        indexes = [models.Index(fields=["movie", "score"], name="coremoviesh_movie__0a6c7e_idx")]

    def __str__(self):
        return f"{self.user.username}: {self.movie.title} ({self.score}/10)"


# =====================================================
# WEEKLY TELEGRAM DIGEST SUBSCRIPTIONS
# =====================================================

class TelegramDigestSubscription(models.Model):
    """Private Telegram chats that explicitly opted in to weekly digests."""

    chat_id = models.BigIntegerField(unique=True)
    username = models.CharField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["is_active", "updated_at"], name="coremoviesh_is_acti_0e771d_idx")]

    def __str__(self):
        state = "active" if self.is_active else "unsubscribed"
        return f"{self.chat_id} ({state})"


# =====================================================
# DOWNLOAD HISTORY
# =====================================================

class DownloadHistory(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    movie = models.ForeignKey(TelegramMovie, on_delete=models.CASCADE)
    downloaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["user"]),
            models.Index(fields=["movie"]),
            models.Index(fields=["downloaded_at"]),
        ]

    def __str__(self):
        return f"{self.user.username} downloaded {self.movie.title}"

# =====================================================
# CINEMATIC UNIVERSES (Multiverse)
# =====================================================

class CinematicUniverse(models.Model):
    """
    A shared cinematic universe — MCU, YRF Spy Universe, LCU, etc.
    """
    name = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    description = models.TextField(blank=True)
    studio = models.CharField(max_length=200, blank=True)
    logo_url = models.URLField(blank=True, null=True)
    backdrop_url = models.URLField(blank=True, null=True)
    accent_color = models.CharField(
        max_length=20,
        default="#e50914",
        help_text="Hex colour used for cards and headers.",
    )
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Cinematic Universe"
        verbose_name_plural = "Cinematic Universes"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    @property
    def member_count(self):
        return self.memberships.count()


class UniverseMembership(models.Model):
    """
    A single title inside a universe, with its canonical watch order.

    `movie` is nullable so the sequence can list titles that aren't
    uploaded to Telegram yet — the entry shows "coming soon" until
    an admin links an actual TelegramMovie.
    """
    universe = models.ForeignKey(
        CinematicUniverse,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    movie = models.ForeignKey(
        TelegramMovie,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="universe_memberships",
    )

    # Always-present canonical fields
    title = models.CharField(max_length=300)
    year = models.PositiveIntegerField(null=True, blank=True)
    character_name = models.CharField(
        max_length=200, blank=True,
        help_text="Role in this universe (e.g. 'Tiger', 'Pathaan', 'Kabir').",
    )
    notes = models.CharField(
        max_length=300, blank=True,
        help_text="Optional context shown under the title.",
    )
    watch_order = models.PositiveIntegerField(default=0, db_index=True)

    class Meta:
        ordering = ["watch_order", "year", "title"]
        verbose_name = "Universe Membership"
        verbose_name_plural = "Universe Memberships"
        constraints = [
            models.UniqueConstraint(
                fields=["universe", "title", "year"],
                name="unique_universe_title_year",
            ),
        ]
        indexes = [
            models.Index(fields=["universe", "watch_order"]),
        ]

    def __str__(self):
        return f"{self.universe.name} #{self.watch_order}: {self.title}"
    
    

# =====================================================
# TELEGRAM WEBHOOK QUEUE
# =====================================================

class TelegramWebhookUpdate(models.Model):
    """Durable inbox for Telegram webhook updates.

    The public webhook only persists and acknowledges updates. A dedicated
    worker performs bot handlers and external metadata lookups, keeping slow
    provider APIs out of Gunicorn request workers.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    update_id = models.BigIntegerField(unique=True)
    payload = models.JSONField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    locked_at = models.DateTimeField(blank=True, null=True)
    processed_at = models.DateTimeField(blank=True, null=True)
    last_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["status", "available_at", "created_at"],
                name="tg_webhook_queue_idx",
            ),
        ]

    def __str__(self):
        return f"Telegram update {self.update_id} ({self.status})"

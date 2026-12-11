# coremovieshub/admin.py

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib import messages
from django.utils import timezone

from .models import (
    CustomUser,
    Category,
    Video,
    MembershipVerification,
    TelegramChannel,
    TelegramMovie,
    TMDBMovie,
    CinematicUniverse,
    UniverseMembership,
    MovieRating,
    TelegramDigestSubscription,
    TelegramWebhookUpdate,
    UserActivityEvent,
    ContentRequest,
)

class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("MoviesHub media consent", {
            "fields": (
                "content_access_consent",
                "content_access_consent_at",
                "content_access_consent_version",
            ),
        }),
    )
    readonly_fields = UserAdmin.readonly_fields + (
        "content_access_consent_at",
        "content_access_consent_version",
    )


admin.site.register(CustomUser, CustomUserAdmin)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    prepopulated_fields = {
        "slug": ("name",)
    }

    list_display = (
        "name",
        "icon",
        "created_at",
    )

    search_fields = (
        "name",
    )

    ordering = (
        "name",
    )


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "created_at",
    )

    list_filter = (
        "category",
        "created_at",
    )

    search_fields = (
        "title",
        "description",
    )

    ordering = (
        "-created_at",
    )


@admin.register(MembershipVerification)
class MembershipVerificationAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "telegram_id",
        "membership_status",
        "admin_paused",
        "account_created_from_telegram",
        "verified_at",
    )

    list_filter = (
        "membership_status",
        "admin_paused",
        "account_created_from_telegram",
    )

    search_fields = (
        "user__username",
        "telegram_id",
        "telegram_username",
    )

    ordering = (
        "-verified_at",
    )


@admin.register(TelegramChannel)
class TelegramChannelAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "chat_id",
        "category",
    )

    search_fields = (
        "name",
        "chat_id",
    )

    list_filter = (
        "category",
    )

    ordering = (
        "name",
    )


# =====================================================
# TMDB MOVIE (has trailer metadata now)
# =====================================================

@admin.register(TMDBMovie)
class TMDBMovieAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "tmdb_id",
        "release_date",
        "vote_average",
        "has_trailer",
        "last_updated",
    )

    list_filter = (
        "release_date",
        "original_language",
    )

    search_fields = (
        "title",
        "original_title",
        "tmdb_id",
    )

    ordering = (
        "-last_updated",
    )

    readonly_fields = (
        "last_updated",
        "title_normalized",
    )

    @admin.display(boolean=True, description="Trailer")
    def has_trailer(self, obj):
        return bool(obj.trailer_key)


# =====================================================
# TELEGRAM MOVIE
# =====================================================

@admin.register(TelegramMovie)
class TelegramMovieAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "rating",
        "year",
        "tmdb_id",
        "status",
        "language",
        "has_tmdb",          # Custom boolean indicator
        "has_trailer",       # NEW: shows whether the trailer button will work
        "has_download",      # NEW: shows whether the download button will work
        "slug",
        "content_type",
        "category",
        "quality",
        "duration",
        "is_featured",
        "views",
        "downloads",
        "created_at",
    )

    list_filter = (
        "content_type",
        "category",
        "quality",
        "is_featured",
        "year",
        "status",
        "language",
        "created_at",
    )

    search_fields = (
        "title",
        "description",
        "tags",
        "trailer_url",
    )

    prepopulated_fields = {
        "slug": ("title",)
    }

    readonly_fields = (
        "telegram_message_link",
        "telegram_file_id",
        "views",
        "downloads",
        "created_at",
        "updated_at",
    )

    list_per_page = 100

    ordering = (
        "-created_at",
    )

    date_hierarchy = "created_at"

    list_editable = (
        "is_featured",
    )

    # Organise the change form so the "trailer" and "download" fields
    # sit clearly apart from the rest of the metadata.
    fieldsets = (
        ("Identity", {
            "fields": (
                "title", "slug", "content_type", "category", "channel",
            )
        }),
        ("Presentation", {
            "fields": (
                "poster", "banner", "overview", "description",
                "trailer_url",
            )
        }),
        ("Metadata", {
            "fields": (
                "year", "release_date", "quality", "language",
                "duration", "rating", "season", "episode",
                "tags", "genres", "status", "is_featured",
            )
        }),
        ("MoviesHub hosted media", {
            "fields": ("content_file", "file_size", "file_size_bytes"),
        }),
        ("Optional Telegram source", {
            "fields": (
                "telegram_message_id", "telegram_message_link",
                "telegram_file_id",
            )
        }),
        ("TMDB", {
            "classes": ("collapse",),
            "fields": ("tmdb_id",),
        }),
        ("Stats", {
            "classes": ("collapse",),
            "fields": ("views", "downloads", "created_at", "updated_at"),
        }),
    )

    def save_model(self, request, obj, form, change):
        if "content_file" in form.changed_data:
            if obj.content_file:
                size = obj.content_file.size
                obj.file_size_bytes = size
                if size >= 1024 ** 3:
                    obj.file_size = f"{size / (1024 ** 3):.2f} GB"
                else:
                    obj.file_size = f"{size / (1024 ** 2):.1f} MB"
            else:
                obj.file_size_bytes = None
                obj.file_size = ""
        super().save_model(request, obj, form, change)

    def has_tmdb(self, obj):
        return bool(obj.tmdb_id)
    has_tmdb.boolean = True
    has_tmdb.short_description = "Has TMDB ID"

    @admin.display(boolean=True, description="Trailer")
    def has_trailer(self, obj):
        """
        True when the movie's own trailer_url is set, OR when its linked
        TMDB record carries a trailer_key. The 'Watch Trailer' button
        will therefore resolve to something playable.
        """
        if obj.trailer_url:
            return True
        if obj.tmdb_id:
            return TMDBMovie.objects.filter(
                tmdb_id=obj.tmdb_id
            ).exclude(trailer_key="").exists()
        return False

    @admin.display(boolean=True, description="Download")
    def has_download(self, obj):
        """
        True when MoviesHub has a hosted file or a small legacy Telegram file
        that can be proxied through the website.
        Mirrors the `download_available` flag used by movie_detail.html.
        """
        return obj.has_platform_media


# =====================================================
# CINEMATIC UNIVERSES (Multiverse)
# =====================================================

class UniverseMembershipInline(admin.TabularInline):
    model = UniverseMembership
    extra = 0
    fields = (
        "watch_order",
        "title",
        "year",
        "character_name",
        "movie",
        "notes",
    )
    autocomplete_fields = ["movie"]
    ordering = ("watch_order",)


@admin.register(CinematicUniverse)
class CinematicUniverseAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "studio",
        "member_count",
        "has_backdrop",     # NEW: quick sanity check for the hero banner
        "is_featured",
        "created_at",
    )
    list_filter = ("is_featured", "studio")
    search_fields = ("name", "studio")
    prepopulated_fields = {"slug": ("name",)}
    list_editable = ("is_featured",)
    inlines = [UniverseMembershipInline]

    @admin.display(boolean=True, description="Banner")
    def has_backdrop(self, obj):
        return bool(obj.backdrop_url)


@admin.register(UniverseMembership)
class UniverseMembershipAdmin(admin.ModelAdmin):
    list_display = (
        "universe",
        "watch_order",
        "title",
        "year",
        "character_name",
        "movie",
        "is_available",     # NEW: at-a-glance linked/unlinked status
    )
    list_filter = ("universe",)
    search_fields = ("title", "character_name", "universe__name")
    autocomplete_fields = ["movie", "universe"]
    ordering = ("universe", "watch_order")

    @admin.display(boolean=True, description="Linked")
    def is_available(self, obj):
        return obj.movie_id is not None

@admin.register(MovieRating)
class MovieRatingAdmin(admin.ModelAdmin):
    list_display = ("user", "movie", "score", "updated_at")
    list_filter = ("score", "updated_at")
    search_fields = ("user__username", "movie__title")
    readonly_fields = ("updated_at",)


@admin.register(TelegramDigestSubscription)
class TelegramDigestSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("chat_id", "username", "is_active", "updated_at")
    list_filter = ("is_active", "updated_at")
    search_fields = ("chat_id", "username")
    readonly_fields = ("created_at", "updated_at")


@admin.register(TelegramWebhookUpdate)
class TelegramWebhookUpdateAdmin(admin.ModelAdmin):
    list_display = ("update_id", "status", "attempts", "created_at", "processed_at")
    list_filter = ("status", "created_at")
    search_fields = ("update_id", "last_error")
    readonly_fields = ("update_id", "payload", "status", "attempts", "available_at", "locked_at", "processed_at", "last_error", "created_at", "updated_at")
    ordering = ("-created_at",)


@admin.action(description="Retry selected failed Telegram webhook updates")
def requeue_failed_telegram_updates(modeladmin, request, queryset):
    queryset.filter(status=TelegramWebhookUpdate.Status.FAILED).update(
        status=TelegramWebhookUpdate.Status.PENDING,
        attempts=0,
        available_at=timezone.now(),
        locked_at=None,
        processed_at=None,
        last_error="",
    )


# Add the safe retry action to the queue admin.
TelegramWebhookUpdateAdmin.actions = [requeue_failed_telegram_updates]


@admin.register(UserActivityEvent)
class UserActivityEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "event_type", "target_username", "target_telegram_id", "summary", "actor")
    list_filter = ("event_type", "created_at")
    search_fields = ("target_username", "target_telegram_id", "summary", "actor__username")
    readonly_fields = ("user", "actor", "event_type", "summary", "target_username", "target_telegram_id", "metadata", "created_at")
    ordering = ("-created_at",)



@admin.register(ContentRequest)
class ContentRequestAdmin(admin.ModelAdmin):
    list_display = ("title", "requester", "content_type", "status", "submitted_at", "due_at", "completed_at")
    list_filter = ("status", "content_type", "submitted_at")
    search_fields = ("title", "requester__username", "requester__email")
    autocomplete_fields = ("requester", "published_movie")
    readonly_fields = ("submitted_at", "updated_at", "due_at", "requester_notified_at", "notification_channels", "notification_error")
    ordering = ("status", "due_at", "-submitted_at")

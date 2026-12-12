# coremovieshub/admin.py

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib import messages
from django.utils import timezone

from .models import (
    CustomUser,
    Category,
    Video,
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
    PersonalLibraryEntry,
    DownloadRightsReviewAudit,
)

admin.site.register(CustomUser, UserAdmin)


@admin.register(PersonalLibraryEntry)
class PersonalLibraryEntryAdmin(admin.ModelAdmin):
    list_display = ("user", "movie", "status", "updated_at")
    list_filter = ("status", "updated_at")
    search_fields = ("user__username", "movie__title")
    autocomplete_fields = ("user", "movie")
    readonly_fields = ("created_at", "updated_at")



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


@admin.register(TelegramChannel)
class TelegramChannelAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "chat_id",
        "public_username",
        "category",
    )

    search_fields = (
        "name",
        "chat_id",
        "public_username",
    )

    fields = ("name", "chat_id", "public_username", "category")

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

def autofill_missing_movie_metadata(modeladmin, request, queryset):
    """Enrich selected records; use the management command for the whole catalogue."""
    from metadata.manager import get_manager
    from coremovieshub.services.metadata_enrichment import enrich_movie_record

    try:
        manager = get_manager()
    except Exception as exc:
        modeladmin.message_user(
            request,
            f"Metadata providers could not be initialized ({type(exc).__name__}). Check TMDB_API_KEY.",
            level=messages.ERROR,
        )
        return

    updated = failed = 0
    for movie in queryset.select_related("channel__category", "category").iterator(chunk_size=25):
        try:
            changed = enrich_movie_record(movie, manager, fetch_trailer=True)
            if changed:
                updated += 1
            else:
                failed += 1
        except Exception:
            failed += 1

    modeladmin.message_user(
        request,
        f"Selected-record enrichment finished: {updated} record(s) updated; "
        f"{failed} record(s) had no verified additions or could not be processed. "
        "Existing values were preserved. To process every incomplete record, "
        "run `python manage.py enrich_movie_metadata` from the Render Shell.",
        level=messages.SUCCESS if updated else messages.WARNING,
    )


autofill_missing_movie_metadata.short_description = "Auto-fill missing metadata (selected records)"


@admin.register(TelegramMovie)
class TelegramMovieAdmin(admin.ModelAdmin):
    actions = (autofill_missing_movie_metadata,)

    list_display = (
        "title",
        "rating",
        "year",
        "tmdb_id",
        "status",
        "language",
        "has_tmdb",          # Custom boolean indicator
        "has_trailer",       # NEW: shows whether the trailer button will work
        "has_download",      # Rights-approved Telegram post handoff availability
        "download_authorized",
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
        "download_authorized",
        "download_rights_status",
        "download_rights_basis",
        "created_at",
    )

    search_fields = (
        "title",
        "description",
        "tags",
        "trailer_url",
        "download_rights_reference",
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
        "download_authorized",
        "download_rights_status",
        "download_rights_basis",
        "download_rights_reference",
        "download_rights_scope",
        "download_rights_valid_until",
        "download_rights_review_notes",
        "download_rights_reviewed_by",
        "download_rights_reviewed_at",
        "is_featured",
    )

    list_per_page = 100

    ordering = (
        "-created_at",
    )

    date_hierarchy = "created_at"

    # Homepage featured status is calculated automatically from engagement,
    # rating and recency. Staff do not need to curate this flag manually.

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
        ("Telegram source (internal)", {
            "fields": (
                "telegram_message_id", "telegram_message_link",
                "telegram_file_id", "telegram_file_parts", "download_filename", "file_size", "file_size_bytes",
            )
        }),
        ("Website distribution permission", {
            "description": (
                "Direct website delivery is disabled by default. Enable it only after "
                "verifying that MoviesHub has distribution rights. Telegram availability "
                "does not establish permission."
            ),
            "fields": (
                "download_authorized", "download_rights_status", "download_rights_basis",
                "download_rights_reference", "download_rights_scope", "download_rights_valid_until",
                "download_rights_review_notes", "download_rights_reviewed_by", "download_rights_reviewed_at",
            ),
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

    @admin.display(boolean=True, description="Telegram handoff")
    def has_download(self, obj):
        """Only report Telegram handoffs when rights and a post destination are configured."""
        return obj.has_download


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


@admin.register(DownloadRightsReviewAudit)
class DownloadRightsReviewAuditAdmin(admin.ModelAdmin):
    list_display = ("movie_title", "decision", "rights_basis", "reviewed_by", "reviewed_at")
    list_filter = ("decision", "rights_basis", "reviewed_at")
    search_fields = ("movie_title", "evidence_reference", "distribution_scope", "reviewed_by__username")
    readonly_fields = (
        "movie", "movie_title", "decision", "rights_basis", "evidence_reference",
        "distribution_scope", "valid_until", "reviewer_notes", "reviewed_by",
        "reviewed_at", "created_at",
    )
    ordering = ("-reviewed_at", "-pk")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

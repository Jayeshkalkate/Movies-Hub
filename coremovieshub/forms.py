from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django import forms
from django.conf import settings
from django.utils import timezone

from .models import (
    CustomUser,
    Category,
    TelegramMovie,
    ContentRequest,
)


class CustomUserCreationForm(UserCreationForm):
    content_access_consent = forms.BooleanField(
        required=True,
        label="I agree to the MoviesHub Content Access Terms",
        help_text=(
            "I understand that MoviesHub playback and downloads are provided only "
            "for media the platform is authorized to host or distribute. I will not "
            "copy, record, redistribute, or share content unless I have permission. "
            "I understand that MoviesHub may record access and download activity for "
            "security and licensing compliance. I can access supported media on the "
            "MoviesHub website without joining or opening Telegram."
        ),
        error_messages={"required": "You must read and accept the Content Access Terms to enable playback and downloads."},
    )

    class Meta:
        model = CustomUser
        fields = ("username", "email", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.content_access_consent = bool(self.cleaned_data.get("content_access_consent"))
        if user.content_access_consent:
            user.content_access_consent_at = timezone.now()
            user.content_access_consent_version = getattr(
                settings, "CONTENT_ACCESS_CONSENT_VERSION", "1"
            )
        if commit:
            user.save()
        return user


class CustomUserChangeForm(UserChangeForm):
    class Meta:
        model = CustomUser
        fields = ("username", "email")


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description", "icon"]

        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g., Action, Comedy, Drama",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 3,
                    "class": "form-control",
                }
            ),
        }


# =====================================================
# TELEGRAM MOVIE UPLOAD FORM
# =====================================================

class TelegramMovieUploadForm(forms.ModelForm):
    movie_file = forms.FileField(
        label="Video File for MoviesHub",
        required=True,
        help_text=(
            "Upload MP4, MKV, AVI, MOV or WEBM (max 2GB). The file is stored in "
            "MoviesHub media storage. MP4 (H.264/AAC) or WebM is recommended for "
            "in-browser playback."
        ),
    )
    publish_to_telegram = forms.BooleanField(
        required=False,
        initial=False,
        label="Also publish a copy to Telegram (optional)",
        help_text="Leave unchecked to keep this upload on MoviesHub only.",
    )

    class Meta:
        model = TelegramMovie

        fields = [
            "title",
            "content_type",
            "category",
            "year",
            "quality",
            "language",
            "description",
            "poster",
            "banner",
            "trailer_url",       # <-- NEW: trailer for the 'Watch Trailer' button
            "duration",
            "rating",
            "season",
            "episode",
            "tags",
            "is_featured",
        ]

        widgets = {
            "title": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "content_type": forms.Select(
                attrs={"class": "form-select"}
            ),
            "category": forms.Select(
                attrs={"class": "form-select"}
            ),
            "year": forms.NumberInput(
                attrs={"class": "form-control"}
            ),
            "quality": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "language": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 3,
                    "class": "form-control",
                }
            ),
            "poster": forms.URLInput(
                attrs={"class": "form-control"}
            ),
            "banner": forms.URLInput(
                attrs={"class": "form-control"}
            ),
            "trailer_url": forms.URLInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "https://www.youtube.com/watch?v=...",
                }
            ),
            "duration": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "rating": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.1",
                }
            ),
            "season": forms.NumberInput(
                attrs={"class": "form-control"}
            ),
            "episode": forms.NumberInput(
                attrs={"class": "form-control"}
            ),
            "tags": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "action, thriller, bollywood",
                }
            ),
            "is_featured": forms.CheckboxInput(
                attrs={"class": "form-check-input"}
            ),
        }

    def clean_movie_file(self):
        file = self.cleaned_data.get("movie_file")

        if not file:
            raise forms.ValidationError(
                "Please select a video file."
            )

        allowed_extensions = [
            ".mp4",
            ".mkv",
            ".avi",
            ".mov",
            ".webm",
        ]

        filename = file.name.lower()

        if not any(
            filename.endswith(ext)
            for ext in allowed_extensions
        ):
            raise forms.ValidationError(
                "Only MP4, MKV, AVI, MOV and WEBM files are allowed."
            )

        # Prevent empty uploads
        if file.size == 0:
            raise forms.ValidationError(
                "Uploaded file is empty."
            )

        # 2 GB limit
        max_size = 2 * 1024 * 1024 * 1024

        if file.size > max_size:
            raise forms.ValidationError(
                "Video file exceeds the 2GB upload limit."
            )

        return file

    def clean_rating(self):
        rating = self.cleaned_data.get("rating")

        if rating is not None:
            if rating < 0 or rating > 10:
                raise forms.ValidationError(
                    "IMDb rating must be between 0 and 10."
                )

        return rating


class TelegramMovieEditForm(forms.ModelForm):

    class Meta:
        model = TelegramMovie

        fields = [
            "title",
            "content_type",
            "category",
            "year",
            "quality",
            "language",
            "description",
            "poster",
            "banner",
            "trailer_url",       # <-- NEW: trailer for the 'Watch Trailer' button
            "duration",
            "rating",
            "season",
            "episode",
            "tags",
            "is_featured",
            "status",
            "content_file",
        ]

        widgets = {
            "content_file": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "title": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "content_type": forms.Select(
                attrs={"class": "form-select"}
            ),
            "category": forms.Select(
                attrs={"class": "form-select"}
            ),
            "year": forms.NumberInput(
                attrs={"class": "form-control"}
            ),
            "quality": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "language": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "class": "form-control"
                }
            ),
            "poster": forms.URLInput(
                attrs={"class": "form-control"}
            ),
            "banner": forms.URLInput(
                attrs={"class": "form-control"}
            ),
            "trailer_url": forms.URLInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "https://www.youtube.com/watch?v=...",
                }
            ),
            "duration": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "rating": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.1"
                }
            ),
            "season": forms.NumberInput(
                attrs={"class": "form-control"}
            ),
            "episode": forms.NumberInput(
                attrs={"class": "form-control"}
            ),
            "tags": forms.TextInput(
                attrs={"class": "form-control"}
            ),
            "status": forms.Select(
                attrs={"class": "form-select"}
            ),
        }

    def clean_rating(self):
        rating = self.cleaned_data.get("rating")
        if rating is not None and (rating < 0 or rating > 10):
            raise forms.ValidationError(
                "IMDb rating must be between 0 and 10."
            )
        return rating

    def clean_content_file(self):
        """Validate replacement media files added from the edit form."""
        media = self.cleaned_data.get("content_file")
        if not media:
            return media

        allowed_extensions = (".mp4", ".mkv", ".avi", ".mov", ".webm")
        filename = (getattr(media, "name", "") or "").lower()
        if not filename.endswith(allowed_extensions):
            raise forms.ValidationError(
                "Only MP4, MKV, AVI, MOV and WEBM media files are allowed."
            )
        if getattr(media, "size", 0) > 2 * 1024 * 1024 * 1024:
            raise forms.ValidationError("Media file exceeds the 2GB upload limit.")
        return media

    def clean_trailer_url(self):
        """Allow blank, but if present, must be a valid http(s) URL."""
        url = self.cleaned_data.get("trailer_url")
        if url:
            url = url.strip()
            if not (url.startswith("http://") or url.startswith("https://")):
                raise forms.ValidationError(
                    "Trailer URL must start with http:// or https://"
                )
        return url


class ContentRequestForm(forms.ModelForm):
    """Member-facing form for requesting titles that are missing from the library."""

    preferred_quality = forms.ChoiceField(
        required=False,
        choices=[("", "No preference"), ("480p", "480p"), ("720p", "720p"), ("1080p", "1080p"), ("4K", "4K")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = ContentRequest
        fields = [
            "title", "content_type", "release_year", "language",
            "preferred_quality", "reference_url", "details",
        ]
        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control form-control-lg",
                "placeholder": "e.g. Interstellar, Panchayat Season 4",
                "autocomplete": "off",
                "maxlength": "180",
            }),
            "content_type": forms.Select(attrs={"class": "form-select form-select-lg"}),
            "release_year": forms.NumberInput(attrs={
                "class": "form-control", "placeholder": "e.g. 2024", "min": "1888", "max": "2100",
            }),
            "language": forms.TextInput(attrs={
                "class": "form-control", "placeholder": "Hindi, English, Tamil…", "maxlength": "60",
            }),
            "preferred_quality": forms.Select(attrs={"class": "form-select"}),
            "reference_url": forms.URLInput(attrs={
                "class": "form-control", "placeholder": "Optional IMDb / TMDB / official reference link",
            }),
            "details": forms.Textarea(attrs={
                "class": "form-control", "rows": 4,
                "placeholder": "Any season, episode, language, cut or other detail that will help us find the right title…",
                "maxlength": "1500",
            }),
        }
        labels = {
            "title": "What content are you looking for?",
            "content_type": "Content type",
            "release_year": "Release year (optional)",
            "language": "Preferred language (optional)",
            "preferred_quality": "Preferred quality (optional)",
            "reference_url": "Reference link (optional)",
            "details": "Additional details (optional)",
        }

    def clean_title(self):
        title = " ".join((self.cleaned_data.get("title") or "").split())
        if len(title) < 2:
            raise forms.ValidationError("Please enter at least two characters for the title.")
        return title

    def clean_release_year(self):
        year = self.cleaned_data.get("release_year")
        if year is not None and (year < 1888 or year > 2100):
            raise forms.ValidationError("Enter a valid release year between 1888 and 2100.")
        return year

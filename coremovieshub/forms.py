from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django import forms
from django.utils import timezone
import os

from .models import (
    CustomUser,
    Category,
    TelegramMovie,
    ContentRequest,
)


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = CustomUser
        fields = ("username", "email", "password1", "password2")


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
        label="Video File",
        required=True,
        help_text="MoviesHub upload limit: 2 GB per upload. Existing Telegram-hosted files are opened directly in Telegram and are not transferred through MoviesHub.",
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
    telegram_file_parts_text = forms.CharField(
        required=False,
        label="Telegram source file IDs (ordered parts)",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 6, "spellcheck": "false"}),
        help_text=(
            "Enter every Bot API file_id in exact playback order, one per line. "
            "Use binary-split parts of the same original file, in exact order. "
            "The first ID becomes the primary Telegram file. Leave blank to use "
            "the existing primary file only. Up to 50 parts are accepted. For "
            "multiple parts, set the original output filename and extension below."
        ),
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
            "status",
            "download_filename",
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
            "download_filename": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Film.mkv"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            stored_parts = getattr(self.instance, "telegram_file_parts", None)
            if isinstance(stored_parts, list) and stored_parts:
                initial_parts = stored_parts
            elif self.instance.telegram_file_id:
                initial_parts = [self.instance.telegram_file_id]
            else:
                initial_parts = []
            self.fields["telegram_file_parts_text"].initial = "\n".join(str(value) for value in initial_parts)

    def clean_telegram_file_parts_text(self):
        raw = self.cleaned_data.get("telegram_file_parts_text", "") or ""
        parts = [line.strip() for line in raw.splitlines() if line.strip()]
        if len(parts) > 50:
            raise forms.ValidationError("A title can contain at most 50 Telegram file parts.")
        if any(len(part) > 4096 or any(char.isspace() for char in part) for part in parts):
            raise forms.ValidationError("Each Telegram file_id must be a single value of at most 4096 characters.")
        if len(parts) != len(set(parts)):
            raise forms.ValidationError("Duplicate Telegram file IDs are not allowed.")
        return parts

    def save(self, commit=True):
        movie = super().save(commit=False)
        ordered_parts = self.cleaned_data.get("telegram_file_parts_text", [])
        movie.telegram_file_parts = ordered_parts
        if ordered_parts:
            movie.telegram_file_id = ordered_parts[0]
        if commit:
            movie.save()
            self.save_m2m()
        return movie

    def clean(self):
        cleaned = super().clean()
        parts = cleaned.get("telegram_file_parts_text") or []
        output_name = (cleaned.get("download_filename") or "").strip()
        if len(parts) > 1 and not output_name:
            self.add_error(
                "download_filename",
                "Set the original output filename and extension when combining multiple binary parts.",
            )
        if output_name:
            if "/" in output_name or "\\" in output_name or output_name in {".", ".."}:
                self.add_error("download_filename", "Enter a filename only, without a folder path.")
            elif not os.path.splitext(output_name)[1]:
                self.add_error("download_filename", "Include the original file extension, for example Movie.mkv.")
        return cleaned

    def clean_rating(self):
        rating = self.cleaned_data.get("rating")
        if rating is not None and (rating < 0 or rating > 10):
            raise forms.ValidationError(
                "IMDb rating must be between 0 and 10."
            )
        return rating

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


class DownloadRightsReviewForm(forms.Form):
    def __init__(self, *args, allow_existing_approval_data=False, **kwargs):
        self.allow_existing_approval_data = allow_existing_approval_data
        super().__init__(*args, **kwargs)

    DECISION_CHOICES = (
        ("approve", "Approve Telegram channel distribution"),
        ("pending", "Keep pending / request more evidence"),
        ("reject", "Reject Telegram channel distribution"),
    )

    decision = forms.ChoiceField(
        choices=DECISION_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
        initial="pending",
    )
    rights_basis = forms.ChoiceField(
        choices=[("", "Select legal basis")] + list(TelegramMovie.DOWNLOAD_RIGHTS_CHOICES),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Legal basis",
    )
    evidence_reference = forms.URLField(
        required=False,
        widget=forms.URLInput(attrs={"class": "form-control", "placeholder": "https://..."}),
        label="Evidence / licence reference URL",
        help_text="Use a trusted rights-holder, licence, signed-permission record or public-domain source. In bulk review, leave blank to retain each title’s existing evidence reference. This reference is for staff review, not shown to users.",
    )
    distribution_scope = forms.CharField(
        required=False, max_length=300,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. worldwide; English audio only"}),
        label="Territory / format limits",
        help_text="Enter any territory or format restrictions. The separate confirmation records Telegram channel distribution.",
    )
    telegram_distribution_confirmed = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        label="I confirm the recorded permission covers distribution through the MoviesHub Telegram channel for every selected title.",
        help_text="Only check this when the referenced licence, written permission, public-domain basis, or ownership applies to all selected titles and allows Telegram distribution.",
    )
    valid_until = forms.DateField(
        required=False,
        # Keep the HTML date control's submitted value deterministic (ISO-8601)
        # and also accept day-first values from browsers/manual submissions in
        # the Indian locale. Django's default DATE_INPUT_FORMATS vary by locale.
        input_formats=("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"),
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"class": "form-control", "type": "date"},
        ),
        label="Permission valid until",
        help_text="Leave blank only when the evidence confirms no expiry. Accepted formats: YYYY-MM-DD or DD-MM-YYYY.",
    )
    reviewer_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4, "placeholder": "Record what was checked, restrictions, or why more evidence is needed."}),
        label="Internal review notes / rejection reason",
    )

    def clean(self):
        cleaned = super().clean()
        decision = cleaned.get("decision")
        if decision == "approve":
            if not self.allow_existing_approval_data:
                for field, label in (("rights_basis", "legal basis"), ("evidence_reference", "evidence reference URL")):
                    if not cleaned.get(field):
                        self.add_error(field, f"Enter the {label} before approving Telegram distribution.")
            if not cleaned.get("telegram_distribution_confirmed"):
                self.add_error(
                    "telegram_distribution_confirmed",
                    "Confirm that the recorded permission covers Telegram channel distribution for every selected title.",
                )
            # The scope field now records only territory / format limits. Add the
            # explicitly confirmed channel to the stored scope so downstream
            # checks remain unambiguous and auditable without brittle wording rules.
            scope = (cleaned.get("distribution_scope") or "").strip()
            if cleaned.get("telegram_distribution_confirmed") and scope and "telegram channel distribution" not in scope.casefold():
                cleaned["distribution_scope"] = f"Telegram channel distribution; {scope}"[:300]
            valid_until = cleaned.get("valid_until")
            if valid_until and valid_until < timezone.localdate():
                self.add_error("valid_until", "The permission expiry date cannot be in the past.")
        elif decision == "reject" and not (cleaned.get("reviewer_notes") or "").strip():
            self.add_error("reviewer_notes", "Record a reason when rejecting distribution permission.")
        return cleaned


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

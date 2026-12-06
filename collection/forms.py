from django import forms

from catalog.uploads import (
    MAX_SCAN_BYTES,
    SUPPORTED_LABEL,
    DamagedImage,
    UnsupportedImage,
    inspect_image,
)

from .grades import COMPANY_CHOICES, GRADE_VALUES, UNGRADED


class SearchForm(forms.Form):
    q = forms.CharField(label="Card name or number", max_length=100)


class ScanUploadForm(forms.Form):
    photo = forms.FileField(
        label="Card photo",
        help_text=f"{SUPPORTED_LABEL}, up to 5 MB. The photo is discarded after the scan.",
        # A hint for the file picker only. The content is checked on the server.
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
    )

    error_messages = {
        "too_large": (
            f"That photo is larger than 5 MB. Upload a {SUPPORTED_LABEL} photo up to 5 MB."
        ),
        "unsupported": f"That file isn't a supported image. Upload a {SUPPORTED_LABEL} photo.",
        "damaged": (
            "That image couldn't be read. It may be damaged or incomplete. "
            f"Upload a {SUPPORTED_LABEL} photo."
        ),
    }

    def clean_photo(self):
        """Return a ScanImage: the original bytes and the MIME type found by decoding them.

        The browser's file name and content type are never trusted.
        """
        uploaded = self.cleaned_data["photo"]
        # Size first, so an oversized file is never decoded.
        if uploaded.size > MAX_SCAN_BYTES:
            raise forms.ValidationError(self.error_messages["too_large"], code="too_large")
        try:
            return inspect_image(uploaded.read())
        except UnsupportedImage:
            raise forms.ValidationError(
                self.error_messages["unsupported"], code="unsupported"
            ) from None
        except DamagedImage:
            raise forms.ValidationError(self.error_messages["damaged"], code="damaged") from None


class RemoveCopiesForm(forms.Form):
    count = forms.IntegerField(
        label="Copies to remove",
        min_value=1,
        initial=1,
        error_messages={
            "required": "Enter how many copies to remove.",
            "invalid": "Enter a whole number of copies to remove.",
            "min_value": "Remove at least 1 copy.",
        },
    )


class GradeForm(forms.Form):
    grading_company = forms.ChoiceField(
        label="Grading company", choices=COMPANY_CHOICES, initial=UNGRADED
    )
    grade = forms.ChoiceField(
        label="Grade",
        choices=[("", "No grade (Ungraded)")] + [(value, value) for value in GRADE_VALUES],
        required=False,
        help_text="Leave as “No grade” for Ungraded. Graded copies need 1 to 10.",
    )

    def clean(self):
        cleaned = super().clean()
        company = cleaned.get("grading_company")
        grade = cleaned.get("grade")
        if company is None or grade is None:
            return cleaned  # a field-level error is already shown
        if company == UNGRADED and grade:
            self.add_error("grade", "Ungraded cards don't have a grade. Choose “No grade”.")
        elif company != UNGRADED and not grade:
            self.add_error("grade", "Choose a grade from 1 to 10 for a graded card.")
        return cleaned

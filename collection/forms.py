from django import forms

from .grades import COMPANY_CHOICES, GRADE_VALUES, UNGRADED


class SearchForm(forms.Form):
    q = forms.CharField(label="Card name or number", max_length=100)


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

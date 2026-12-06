from django.conf import settings
from django.db import models

from catalog.models import CardVariant

from .grades import COMPANY_CHOICES, UNGRADED, grade_label


class CollectionEntry(models.Model):
    """One owner's copies of one exact printing at one grade."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="collection_entries"
    )
    variant = models.ForeignKey(
        CardVariant, on_delete=models.PROTECT, related_name="collection_entries"
    )
    grading_company = models.CharField(max_length=10, choices=COMPANY_CHOICES, default=UNGRADED)
    grade = models.CharField(max_length=4, blank=True, default="")
    quantity = models.PositiveIntegerField(default=0)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "collection entries"
        ordering = ["-added_at", "-pk"]
        constraints = [
            # One entry per owner, exact printing and grade. Ungraded is stored as
            # UNGRADED with an empty grade, never NULL, so duplicates are caught too.
            models.UniqueConstraint(
                fields=["owner", "variant", "grading_company", "grade"],
                name="unique_entry_per_owner_variant_grade",
            ),
            # Ungraded has no grade; every grading company has one.
            models.CheckConstraint(
                condition=(
                    models.Q(grading_company=UNGRADED, grade="")
                    | (~models.Q(grading_company=UNGRADED) & ~models.Q(grade=""))
                ),
                name="entry_grade_matches_company",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0), name="entry_quantity_not_negative"
            ),
        ]

    def __str__(self):
        return f"{self.owner} · {self.variant.name} · {self.grade_label} ×{self.quantity}"

    @property
    def grade_label(self):
        return grade_label(self.grading_company, self.grade)

    @property
    def is_graded(self):
        return self.grading_company != UNGRADED

from django.conf import settings
from django.db import models

from catalog.models import CardVariant
from collection.grades import COMPANY_CHOICES, UNGRADED, grade_label
from collection.models import CollectionEntry


class Listing(models.Model):
    """One collector's offer to trade one copy of one exact printing at one grade.

    The listing keeps its own printing, grade and owner, so it stays readable
    after the collection entry it came from is deleted (PRD "Trade history").
    The link to the entry is cleared when the entry is deleted.
    """

    OPEN = "open"
    IN_TRADE = "in_trade"
    CLOSED = "closed"
    COMPLETED = "completed"
    STATUS_CHOICES = [
        (OPEN, "Open"),
        (IN_TRADE, "In trade"),
        (CLOSED, "Closed"),
        (COMPLETED, "Completed"),
    ]
    # Statuses that still hold the entry's one listing slot.
    ACTIVE_STATUSES = [OPEN, IN_TRADE]

    OWNER_CLOSED = "owner_closed"
    UNAVAILABLE = "unavailable"
    CLOSED_REASON_CHOICES = [
        (OWNER_CLOSED, "Closed by the owner"),
        (UNAVAILABLE, "Card no longer available"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listings"
    )
    variant = models.ForeignKey(CardVariant, on_delete=models.PROTECT, related_name="listings")
    grading_company = models.CharField(max_length=10, choices=COMPANY_CHOICES, default=UNGRADED)
    grade = models.CharField(max_length=4, blank=True, default="")
    entry = models.ForeignKey(
        CollectionEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="listings",
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=OPEN)
    closed_reason = models.CharField(
        max_length=20, choices=CLOSED_REASON_CHOICES, blank=True, default=""
    )
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            # At most one open (or in-trade) listing per collection entry, so the
            # same copy is never advertised twice (PRD story 56).
            models.UniqueConstraint(
                fields=["entry"],
                condition=models.Q(status__in=["open", "in_trade"]),
                name="one_active_listing_per_entry",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(grading_company=UNGRADED, grade="")
                    | (~models.Q(grading_company=UNGRADED) & ~models.Q(grade=""))
                ),
                name="listing_grade_matches_company",
            ),
        ]

    def __str__(self):
        return f"{self.owner} · {self.variant.name} · {self.grade_label} · {self.status}"

    @property
    def grade_label(self):
        return grade_label(self.grading_company, self.grade)

    @property
    def status_label(self):
        """The status in words, including why a closed listing closed."""
        if self.status == self.CLOSED and self.closed_reason == self.UNAVAILABLE:
            return "Closed: card no longer available"
        if self.status == self.CLOSED:
            return "Closed by the owner"
        return self.get_status_display()

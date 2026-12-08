from django.db import models

from collection.grades import COMPANY_CHOICES, UNGRADED

from .images import display_image_url, live_thumbnail_url
from .links import tcgplayer_product_url


class CardVariant(models.Model):
    """The local copy of one exact printing, saved when a collector confirms it.

    Fields copied from the catalog provider (everything except the timestamps
    Django sets) are kept on this row only, so provider-sourced data can be
    removed separately from first-party records if a provider's terms require
    it (PRD research §4.5).
    """

    provider = models.CharField(max_length=20)
    provider_id = models.CharField(max_length=64)
    tcgplayer_id = models.CharField(max_length=32, blank=True, default="")
    name = models.CharField(max_length=255)
    number = models.CharField(max_length=32)
    set_name = models.CharField(max_length=255, blank=True, default="")
    rarity = models.CharField(max_length=32, blank=True, default="")
    finish = models.CharField(max_length=64, blank=True, default="")
    image_url = models.CharField(max_length=500, blank=True, default="")
    is_demo = models.BooleanField(default=False)
    provider_fetched_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Demo and live rows can never collide: the provider is part of the key.
            models.UniqueConstraint(
                fields=["provider", "provider_id"], name="unique_variant_per_provider"
            ),
        ]

    def __str__(self):
        return f"{self.name} [{self.number}] · {self.set_name}"

    @property
    def display_image(self):
        return display_image_url(self.is_demo, self.image_url)

    @property
    def live_thumbnail(self):
        """The saved image URL for this exact printing, when LIVE_CARD_THUMBNAILS is on."""
        return live_thumbnail_url(self.is_demo, self.image_url)

    @property
    def tcgplayer_url(self):
        return tcgplayer_product_url(self.is_demo, self.tcgplayer_id)


class PriceEstimate(models.Model):
    """The stored price for one exact printing at one exact grade.

    A graded entry only ever uses the estimate for its own grade. TCG API Free
    has no graded prices, so its market_price is saved as the Ungraded estimate.
    `last_success_at` drives the 24-hour refresh; `last_attempt_at` drives the
    15-minute wait after a failed refresh. A successful "no price" answer is
    still a successful check.
    """

    variant = models.ForeignKey(CardVariant, on_delete=models.CASCADE, related_name="prices")
    grading_company = models.CharField(max_length=10, choices=COMPANY_CHOICES, default=UNGRADED)
    grade = models.CharField(max_length=4, blank=True, default="")
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    source = models.CharField(max_length=20, blank=True, default="")
    as_of = models.DateField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    is_demo = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["variant", "grading_company", "grade"],
                name="unique_price_per_variant_grade",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(grading_company=UNGRADED, grade="")
                    | (~models.Q(grading_company=UNGRADED) & ~models.Q(grade=""))
                ),
                name="price_grade_matches_company",
            ),
        ]

    def __str__(self):
        return f"{self.variant.name} · {self.grading_company} {self.grade} · {self.price}"

    SOURCE_LABELS = {"demo": "demo prices", "tcgapi": "TCG API"}

    @property
    def source_label(self):
        return self.SOURCE_LABELS.get(self.source, self.source or "an unknown source")

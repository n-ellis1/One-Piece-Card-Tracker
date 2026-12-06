from django.db import models

from .images import display_image_url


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

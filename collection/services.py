"""Collection writes. Each runs inside one atomic block."""

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from catalog.models import CardVariant

from .models import CollectionEntry


@transaction.atomic
def add_confirmed_copy(owner, card, grading_company, grade):
    """Save the confirmed printing locally and add one copy at this grade.

    An entry is owner + printing + grade: the same printing and grade raises
    that entry's quantity, and a different grade gets its own entry.
    Returns the updated entry.
    """
    variant, _ = CardVariant.objects.update_or_create(
        provider=card.provider,
        provider_id=card.provider_id,
        defaults={
            "tcgplayer_id": card.tcgplayer_id,
            "name": card.name,
            "number": card.number,
            "set_name": card.set_name,
            "rarity": card.rarity,
            "finish": card.finish,
            "image_url": card.image_url,
            "is_demo": card.is_demo,
            "provider_fetched_at": timezone.now(),
        },
    )
    entry, _ = CollectionEntry.objects.get_or_create(
        owner=owner, variant=variant, grading_company=grading_company, grade=grade
    )
    CollectionEntry.objects.filter(pk=entry.pk).update(quantity=F("quantity") + 1)
    entry.refresh_from_db()
    return entry

"""Collection writes. Each runs inside one atomic block."""

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from catalog.models import CardVariant
from catalog.pricing import save_confirmed_price
from trading.services import close_for_lost_entry

from .availability import free_copies
from .models import CollectionEntry


class NotEnoughFreeCopies(Exception):
    """A removal asked for more copies than the entry has free."""

    def __init__(self, entry, requested, free):
        self.entry = entry
        self.requested = requested
        self.free = free
        super().__init__(f"Requested {requested}, only {free} free.")


@transaction.atomic
def remove_copies(owner, entry_pk, count):
    """Remove `count` copies from one of the owner's entries.

    Refuses more than the entry's free copies. The free-copy check, the
    decrement and the deletion at zero happen in one atomic block (an IMMEDIATE
    transaction on SQLite, so the write lock is held before anything is read).
    When the last copy goes, the entry's open listing, the pending offers on it,
    and the owner's pending offers made with the entry all close as "card no
    longer available" in the same transaction, before the entry is deleted.
    Removing one of several copies leaves them all as they were.
    Raises CollectionEntry.DoesNotExist when the owner has no such entry.
    Returns (entry, remaining quantity, listings closed, own offers closed); a
    remaining quantity of 0 means the entry was deleted.
    """
    entry = CollectionEntry.objects.select_related("variant").get(pk=entry_pk, owner=owner)
    free = free_copies(entry)
    if count > free:
        raise NotEnoughFreeCopies(entry, count, free)

    # Conditional update: only applies if the copies are still there, leaving
    # every reserved copy in place.
    reserved = entry.quantity - free
    updated = CollectionEntry.objects.filter(pk=entry.pk, quantity__gte=count + reserved).update(
        quantity=F("quantity") - count
    )
    if not updated:
        entry.refresh_from_db()
        raise NotEnoughFreeCopies(entry, count, free_copies(entry))

    entry.refresh_from_db(fields=["quantity"])
    listings_closed = offers_closed = 0
    if entry.quantity == 0:
        listings_closed, offers_closed = close_for_lost_entry(entry)
        CollectionEntry.objects.filter(pk=entry.pk, quantity=0).delete()
    return entry, entry.quantity, listings_closed, offers_closed


@transaction.atomic
def add_confirmed_copy(owner, card, grading_company, grade):
    """Save the confirmed printing locally and add one copy at this grade.

    An entry is owner + printing + grade: the same printing and grade raises
    that entry's quantity, and a different grade gets its own entry.
    Returns the updated entry.
    """
    now = timezone.now()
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
            "provider_fetched_at": now,
        },
    )
    # The search row's price is saved as the Ungraded estimate only, whatever
    # grade is being confirmed (TCG API Free has no graded prices).
    save_confirmed_price(variant, card, now)
    entry, _ = CollectionEntry.objects.get_or_create(
        owner=owner, variant=variant, grading_company=grading_company, grade=grade
    )
    CollectionEntry.objects.filter(pk=entry.pk).update(quantity=F("quantity") + 1)
    entry.refresh_from_db()
    return entry

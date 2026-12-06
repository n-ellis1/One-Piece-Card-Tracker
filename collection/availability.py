"""The shared free-copy check (PRD "Availability and concurrency", Q1).

Reservations are calculated, never stored. An entry's free copies are its
quantity minus the accepted trades, not yet completed or cancelled, that use it
on either side: as the listed card or as the offered card. Pending offers
reserve nothing. Removing copies, listing, offering and accepting all use this
one check. Call it inside the same atomic block as the change it allows.
"""

from django.db.models import Q


def reserved_copies(entry):
    """How many of this entry's copies are held by accepted trades."""
    from trading.models import Trade

    return Trade.objects.filter(
        Q(owner_entry=entry) | Q(maker_entry=entry), status=Trade.ACCEPTED
    ).count()


def free_copies(entry):
    """Return how many of this entry's copies aren't reserved by a trade."""
    return max(entry.quantity - reserved_copies(entry), 0)

"""The shared free-copy check (PRD "Availability and concurrency", Q1).

Reservations are calculated, never stored. Removing copies uses this check now;
listings, offers and acceptance will use it in later phases. Once trades exist
(Phase 9), free copies become the quantity minus the accepted trades, not yet
completed or cancelled, that use the entry. Call it inside the same atomic block
as the change it allows.
"""


def free_copies(entry):
    """Return how many of this entry's copies aren't reserved by a trade.

    There are no trades yet, so every copy is free.
    """
    return entry.quantity

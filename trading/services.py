"""Listing writes. Each runs inside one atomic block (an IMMEDIATE transaction on
SQLite, so the write lock is held before anything is read)."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from collection.availability import free_copies
from collection.models import CollectionEntry

from .models import Listing


class ListingRefused(Exception):
    """A listing action was refused. The message is safe to show the collector."""


def _card(entry):
    return f"{entry.variant.name} ({entry.grade_label})"


def create_listing(owner, entry_pk):
    """List one of the owner's entries for a one-for-one trade.

    The entry is looked up by both its pk and the owner, so nobody can list
    another collector's card. The free-copy check and the insert happen in one
    transaction. Raises CollectionEntry.DoesNotExist when the owner has no such
    entry, and ListingRefused when the entry has no free copy or already has an
    open listing. Returns the new listing.
    """
    try:
        with transaction.atomic():
            entry = CollectionEntry.objects.select_related("variant").get(pk=entry_pk, owner=owner)
            if free_copies(entry) < 1:
                raise ListingRefused(
                    f"{_card(entry)} has no free copy to list. Nothing was listed."
                )
            if Listing.objects.filter(entry=entry, status__in=Listing.ACTIVE_STATUSES).exists():
                raise ListingRefused(_already_listed(entry))
            return Listing.objects.create(
                owner=owner,
                variant=entry.variant,
                grading_company=entry.grading_company,
                grade=entry.grade,
                entry=entry,
            )
    except IntegrityError:
        # The database's one-open-listing rule is the backstop for the check above.
        raise ListingRefused(_already_listed(entry)) from None


@transaction.atomic
def close_listing(owner, listing_pk):
    """Close one of the owner's open listings.

    A conditional update from open to closed: if no row changed, nothing is
    written and the request stops with a message. A closed listing never
    reopens; listing the card again makes a new listing. Raises
    Listing.DoesNotExist when the owner has no such listing, and ListingRefused
    when it isn't open. Returns the closed listing.
    """
    listing = Listing.objects.select_related("variant").get(pk=listing_pk, owner=owner)
    closed = Listing.objects.filter(pk=listing.pk, owner=owner, status=Listing.OPEN).update(
        status=Listing.CLOSED, closed_reason=Listing.OWNER_CLOSED, closed_at=timezone.now()
    )
    if not closed:
        listing.refresh_from_db()
        if listing.status == Listing.CLOSED:
            raise ListingRefused("That listing is already closed. Nothing changed.")
        raise ListingRefused(
            f"That listing is {listing.status_label.lower()} and can't be closed. Nothing changed."
        )
    listing.refresh_from_db()
    return listing


def active_listings_by_entry(owner):
    """The owner's open or in-trade listings, keyed by collection entry pk."""
    listings = Listing.objects.filter(
        owner=owner, status__in=Listing.ACTIVE_STATUSES, entry__isnull=False
    )
    return {listing.entry_id: listing for listing in listings}


def close_listings_for_lost_entry(entry):
    """Close the entry's open listing as "card no longer available".

    Called by collection.services.remove_copies() inside its transaction, just
    before it deletes an entry whose last copy was removed. A conditional update
    from open; returns how many listings closed (0 or 1).
    """
    return Listing.objects.filter(entry=entry, status=Listing.OPEN).update(
        status=Listing.CLOSED, closed_reason=Listing.UNAVAILABLE, closed_at=timezone.now()
    )


def _already_listed(entry):
    return f"{_card(entry)} already has an open listing. Nothing was listed."

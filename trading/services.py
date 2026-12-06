"""Listing writes. Each runs inside one atomic block (an IMMEDIATE transaction on
SQLite, so the write lock is held before anything is read)."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from collection.availability import free_copies
from collection.models import CollectionEntry

from .models import Listing, Offer


class ListingRefused(Exception):
    """A listing action was refused. The message is safe to show the collector."""


class OfferRefused(Exception):
    """An offer action was refused. The message is safe to show the collector."""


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
    reopens; listing the card again makes a new listing. In the same
    transaction, the listing's pending offers are declined with "the owner
    closed this listing". Raises Listing.DoesNotExist when the owner has no such
    listing, and ListingRefused when it isn't open. Returns the closed listing.
    """
    listing = Listing.objects.select_related("variant").get(pk=listing_pk, owner=owner)
    now = timezone.now()
    closed = Listing.objects.filter(pk=listing.pk, owner=owner, status=Listing.OPEN).update(
        status=Listing.CLOSED, closed_reason=Listing.OWNER_CLOSED, closed_at=now
    )
    if closed:
        Offer.objects.filter(listing=listing, status=Offer.PENDING).update(
            status=Offer.DECLINED, decline_reason=Offer.LISTING_CLOSED, resolved_at=now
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


def close_for_lost_entry(entry):
    """Close everything that needed the entry's last copy, as "card no longer available".

    Called by collection.services.remove_copies() inside its transaction, just
    before it deletes an entry whose last copy was removed. Each is a
    conditional update from its expected status:

    - the entry's open listing, from open to closed;
    - other collectors' pending offers on that listing (incoming);
    - the owner's own pending offers made with this entry (outgoing).

    Returns (listings closed, outgoing offers closed). Incoming offers aren't
    counted: the removal message speaks only for the owner's own offers.
    """
    now = timezone.now()
    open_listings = list(
        Listing.objects.filter(entry=entry, status=Listing.OPEN).values_list("pk", flat=True)
    )
    Offer.objects.filter(listing__in=open_listings, status=Offer.PENDING).update(
        status=Offer.CLOSED, resolved_at=now
    )
    listings_closed = Listing.objects.filter(pk__in=open_listings, status=Listing.OPEN).update(
        status=Listing.CLOSED, closed_reason=Listing.UNAVAILABLE, closed_at=now
    )
    offers_closed = Offer.objects.filter(entry=entry, status=Offer.PENDING).update(
        status=Offer.CLOSED, resolved_at=now
    )
    return listings_closed, offers_closed


def make_offer(maker, listing_pk, entry_pk):
    """Offer one copy of one of the maker's own entries on another collector's listing.

    In one transaction: the entry is looked up by both its pk and the maker, the
    listing must still be open and belong to someone else, the entry needs a
    free copy, and the maker may have only one pending offer on the listing.
    A pending offer reserves nothing; copies are reserved only on acceptance.
    Raises CollectionEntry.DoesNotExist when the maker has no such entry,
    Listing.DoesNotExist when there is no such listing, and OfferRefused for
    the rules above. Returns the new offer.
    """
    try:
        with transaction.atomic():
            entry = CollectionEntry.objects.select_related("variant").get(pk=entry_pk, owner=maker)
            listing = Listing.objects.select_related("variant").get(pk=listing_pk)
            if listing.status != Listing.OPEN:
                raise OfferRefused("That listing is no longer open. Nothing was offered.")
            if listing.owner_id == maker.pk:
                raise OfferRefused(
                    "You can't make an offer on your own listing. Nothing was offered."
                )
            if free_copies(entry) < 1:
                raise OfferRefused(
                    f"{_card(entry)} has no free copy to offer. Nothing was offered."
                )
            if Offer.objects.filter(listing=listing, maker=maker, status=Offer.PENDING).exists():
                raise OfferRefused(_already_offered())
            return Offer.objects.create(
                listing=listing,
                maker=maker,
                variant=entry.variant,
                grading_company=entry.grading_company,
                grade=entry.grade,
                entry=entry,
            )
    except IntegrityError:
        # The database's one-pending-offer rule is the backstop for the check above.
        raise OfferRefused(_already_offered()) from None


@transaction.atomic
def withdraw_offer(maker, offer_pk):
    """The offer maker takes back one of their pending offers.

    A conditional update from pending to withdrawn. Raises Offer.DoesNotExist
    when the maker has no such offer, and OfferRefused when it isn't pending.
    Returns the withdrawn offer.
    """
    offer = Offer.objects.select_related("variant", "listing__variant").get(
        pk=offer_pk, maker=maker
    )
    changed = Offer.objects.filter(pk=offer.pk, maker=maker, status=Offer.PENDING).update(
        status=Offer.WITHDRAWN, resolved_at=timezone.now()
    )
    return _after_change(offer, changed)


@transaction.atomic
def decline_offer(owner, offer_pk):
    """The listing owner declines one pending offer on their listing.

    A conditional update from pending to declined (by the owner). Raises
    Offer.DoesNotExist when the offer isn't on one of the owner's listings, and
    OfferRefused when it isn't pending. Returns the declined offer.
    """
    offer = Offer.objects.select_related("variant", "maker").get(pk=offer_pk, listing__owner=owner)
    changed = Offer.objects.filter(pk=offer.pk, listing__owner=owner, status=Offer.PENDING).update(
        status=Offer.DECLINED, decline_reason=Offer.OWNER_DECLINED, resolved_at=timezone.now()
    )
    return _after_change(offer, changed)


def _after_change(offer, changed):
    if not changed:
        raise OfferRefused("That offer is no longer pending. Nothing changed.")
    offer.refresh_from_db(fields=["status", "decline_reason", "resolved_at"])
    return offer


def _already_offered():
    return (
        "You already have a pending offer on this listing. Withdraw it to make a "
        "different offer. Nothing was offered."
    )


def _already_listed(entry):
    return f"{_card(entry)} already has an open listing. Nothing was listed."

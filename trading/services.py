"""Listing writes. Each runs inside one atomic block (an IMMEDIATE transaction on
SQLite, so the write lock is held before anything is read)."""

from django.db import IntegrityError, models, transaction
from django.utils import timezone

from collection.availability import free_copies, reserved_copies
from collection.models import CollectionEntry

from .models import Listing, Offer, Trade, TradeMessage


class ListingRefused(Exception):
    """A listing action was refused. The message is safe to show the collector."""


class OfferRefused(Exception):
    """An offer action was refused. The message is safe to show the collector."""


class TradeRefused(Exception):
    """A trade action was refused. The message is safe to show the collector.

    Never put message text or a cancellation reason in it.
    """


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


def is_blocked_by_reservation(offer):
    """Whether accepting this pending offer would be refused right now.

    True when the listed entry or the offered entry has no free copy. Read
    only, for the reservation note; accept_offer() rechecks under its lock.
    """
    for entry in (offer.listing.entry, offer.entry):
        if entry is None or free_copies(entry) < 1:
            return True
    return False


@transaction.atomic
def accept_offer(owner, offer_pk):
    """The listing owner accepts one pending offer on their listing.

    Everything happens in one transaction (IMMEDIATE on SQLite, so the write
    lock is held before anything is read):

    - the offer goes from pending to accepted (a conditional update);
    - the listing goes from open to in trade (a conditional update);
    - every other pending offer on the listing is declined with "the owner
      accepted another offer";
    - a Trade records both collectors and both cards at their grades.

    Before any write, both entries are rechecked: acceptance is refused with
    "this card is currently reserved in another trade" only when the listed
    entry or the offered entry has zero free copies (an entry with 2 copies
    and 1 reserved still has one to trade). Then the offer stays pending, the
    listing stays open and competing offers are untouched.

    If the offer is no longer pending or the listing is no longer open,
    OfferRefused is raised inside the transaction, so any write already made
    in it is rolled back and nothing changes. Raises Offer.DoesNotExist when
    the offer isn't on one of the owner's listings. Returns the new trade.
    """
    # Read under the transaction's write lock, so these are current.
    offer = Offer.objects.select_related("listing", "maker", "variant", "listing__variant").get(
        pk=offer_pk, listing__owner=owner
    )
    listing = offer.listing
    if offer.status != Offer.PENDING:
        raise OfferRefused("That offer is no longer pending. Nothing changed.")
    if listing.status != Listing.OPEN:
        raise OfferRefused("That listing is no longer open. Nothing changed.")
    for entry_pk, card in (
        (listing.entry_id, f"{listing.variant.name} ({listing.grade_label})"),
        (offer.entry_id, f"{offer.variant.name} ({offer.grade_label})"),
    ):
        entry = CollectionEntry.objects.filter(pk=entry_pk).first() if entry_pk else None
        if entry is None:
            # The last copy is gone. Removal normally closes such offers first.
            raise OfferRefused(f"{card} is no longer available. Nothing changed.")
        if free_copies(entry) < 1:
            raise OfferRefused(
                f"This card is currently reserved in another trade: {card}. "
                "The offer stays pending."
            )
    now = timezone.now()
    accepted = Offer.objects.filter(pk=offer.pk, listing__owner=owner, status=Offer.PENDING).update(
        status=Offer.ACCEPTED, resolved_at=now
    )
    if not accepted:
        raise OfferRefused("That offer is no longer pending. Nothing changed.")
    moved = Listing.objects.filter(pk=listing.pk, owner=owner, status=Listing.OPEN).update(
        status=Listing.IN_TRADE
    )
    if not moved:
        # Rolls back the offer's acceptance above.
        raise OfferRefused("That listing is no longer open. Nothing changed.")
    Offer.objects.filter(listing=listing, status=Offer.PENDING).exclude(pk=offer.pk).update(
        status=Offer.DECLINED, decline_reason=Offer.ACCEPTED_ANOTHER, resolved_at=now
    )
    return Trade.objects.create(
        offer=offer,
        listing=listing,
        owner=owner,
        owner_variant=listing.variant,
        owner_grading_company=listing.grading_company,
        owner_grade=listing.grade,
        owner_entry_id=listing.entry_id,
        maker=offer.maker,
        maker_variant=offer.variant,
        maker_grading_company=offer.grading_company,
        maker_grade=offer.grade,
        maker_entry_id=offer.entry_id,
    )


def participant_trades(user):
    """The trades the user is one of the two participants of."""
    return Trade.objects.filter(models.Q(owner=user) | models.Q(maker=user))


@transaction.atomic
def post_trade_message(author, trade_pk, text):
    """Add one message to a trade's thread.

    The trade is read inside the same transaction as the insert (IMMEDIATE on
    SQLite, so the write lock is held first): a form loaded before the trade
    was cancelled can't post after it. Raises Trade.DoesNotExist when the
    author isn't a participant, and TradeRefused when the trade is no longer in
    progress. The text is never logged. Returns the new message.
    """
    trade = participant_trades(author).get(pk=trade_pk)
    if trade.status == Trade.CANCELLED:
        raise TradeRefused(
            "This trade was cancelled, so its thread is read-only. Nothing was sent."
        )
    if trade.status != Trade.ACCEPTED:
        raise TradeRefused("This trade is over, so its thread is read-only. Nothing was sent.")
    return TradeMessage.objects.create(trade=trade, author=author, text=text)


@transaction.atomic
def cancel_trade(user, trade_pk, reason):
    """Either participant cancels an accepted trade, alone, with a reason.

    Everything happens in one transaction (IMMEDIATE on SQLite):

    - the trade goes from accepted to cancelled (a conditional update), which
      releases both reservations, since they are calculated from accepted
      trades; no cards are swapped;
    - the reason is posted in the thread, which is read-only from then on;
    - the listing, if it is still in trade, reopens when the owner's listed
      entry has a free copy now that this trade's reservation is released,
      and otherwise closes as "card no longer available". Offers declined when
      the trade was accepted stay declined, so it reopens with no pending
      offers.

    Cancelling is locked once any card is marked sent or received: the
    conditional update requires all four step fields to be empty.

    Raises Trade.DoesNotExist when the user isn't a participant, and
    TradeRefused when the trade is no longer accepted or has started. The
    reason is never logged. Returns (trade, listing reopened).
    """
    trade = participant_trades(user).select_related("listing").get(pk=trade_pk)
    now = timezone.now()
    not_started = {
        f"{field}__isnull": True for fields in Trade.SIDE_FIELDS.values() for field in fields
    }
    cancelled = (
        participant_trades(user)
        .filter(pk=trade.pk, status=Trade.ACCEPTED, **not_started)
        .update(status=Trade.CANCELLED, cancelled_by=user, cancel_reason=reason, cancelled_at=now)
    )
    if not cancelled:
        trade.refresh_from_db()
        if trade.status == Trade.CANCELLED:
            raise TradeRefused("This trade is already cancelled. Nothing changed.")
        if trade.status == Trade.COMPLETED:
            raise TradeRefused("This trade is complete and can't be cancelled. Nothing changed.")
        raise TradeRefused(
            "A card has been marked sent, so this trade can no longer be cancelled. "
            "Nothing changed."
        )
    TradeMessage.objects.create(
        trade=trade, author=user, kind=TradeMessage.CANCELLATION, text=reason
    )
    listing = trade.listing
    # Read after the update above, so this trade no longer reserves the copy.
    entry = (
        CollectionEntry.objects.filter(pk=listing.entry_id).first() if listing.entry_id else None
    )
    still_in_trade = Listing.objects.filter(pk=listing.pk, status=Listing.IN_TRADE)
    if entry is not None and free_copies(entry) >= 1:
        reopened = bool(still_in_trade.update(status=Listing.OPEN))
    else:
        still_in_trade.update(
            status=Listing.CLOSED, closed_reason=Listing.UNAVAILABLE, closed_at=now
        )
        reopened = False
    trade.refresh_from_db()
    return trade, reopened


def _not_in_progress(trade):
    """The refusal for a step on a trade that is no longer accepted, or None."""
    if trade.status == Trade.CANCELLED:
        return TradeRefused("This trade was cancelled. Nothing changed.")
    if trade.status == Trade.COMPLETED:
        return TradeRefused("This trade is complete. Nothing changed.")
    return None


@transaction.atomic
def mark_sent(user, trade_pk):
    """The participant marks their own card sent or handed over. Permanent.

    A conditional update from accepted with no sent mark yet on the user's
    side: there is no way to clear a sent mark. Once any card is marked sent,
    cancel_trade() refuses. Raises Trade.DoesNotExist when the user isn't a
    participant, and TradeRefused when the trade isn't in progress or the card
    is already marked sent. Returns the trade.
    """
    trade = participant_trades(user).get(pk=trade_pk)
    sent_field, _ = Trade.SIDE_FIELDS[trade.side(user)]
    changed = (
        participant_trades(user)
        .filter(pk=trade.pk, status=Trade.ACCEPTED, **{f"{sent_field}__isnull": True})
        .update(**{sent_field: timezone.now()})
    )
    trade.refresh_from_db()
    if not changed:
        raise _not_in_progress(trade) or TradeRefused(
            "You already marked your card sent. Nothing changed."
        )
    return trade


@transaction.atomic
def confirm_receipt(user, trade_pk):
    """The participant confirms they received the other card.

    A conditional update from accepted, allowed only once the other card is
    marked sent and while the user hasn't already confirmed. Raises
    Trade.DoesNotExist when the user isn't a participant, and TradeRefused
    otherwise. Returns the trade.
    """
    trade = participant_trades(user).select_related("owner", "maker").get(pk=trade_pk)
    side = trade.side(user)
    _, received_field = Trade.SIDE_FIELDS[side]
    other_sent_field, _ = Trade.SIDE_FIELDS[Trade.other_side(side)]
    changed = (
        participant_trades(user)
        .filter(
            pk=trade.pk,
            status=Trade.ACCEPTED,
            **{f"{other_sent_field}__isnull": False, f"{received_field}__isnull": True},
        )
        .update(**{received_field: timezone.now()})
    )
    trade.refresh_from_db()
    if not changed:
        refusal = _not_in_progress(trade)
        if refusal:
            raise refusal
        if getattr(trade, other_sent_field) is None:
            other = trade.other_participant(user).username
            card = trade.owner_variant if side == "maker" else trade.maker_variant
            raise TradeRefused(
                f"You can't confirm receipt yet: {other} hasn't marked {card.name} sent. "
                "Nothing changed."
            )
        raise TradeRefused("You already confirmed receipt. Nothing changed.")
    _complete_if_both_received(trade)
    trade.refresh_from_db()
    return trade


def _complete_if_both_received(trade):
    """Swap the cards, exactly once, when both receipts are confirmed.

    Runs inside confirm_receipt()'s transaction, so the final receipt, both
    collection changes, the last-copy cleanup and the trade and listing
    completion commit together or not at all. The conditional update from
    accepted to completed is what makes the swap run once: a retry, or a second
    request that got the write lock later, finds no accepted trade to update.
    """
    now = timezone.now()
    completed = Trade.objects.filter(
        pk=trade.pk,
        status=Trade.ACCEPTED,
        owner_received_at__isnull=False,
        maker_received_at__isnull=False,
    ).update(status=Trade.COMPLETED, completed_at=now)
    if not completed:
        return

    # Each side: (outgoing entry pk, receiver, incoming variant, company, grade).
    sides = [
        (
            trade.owner_entry_id,
            trade.maker_id,
            trade.owner_variant_id,
            trade.owner_grading_company,
            trade.owner_grade,
        ),
        (
            trade.maker_entry_id,
            trade.owner_id,
            trade.maker_variant_id,
            trade.maker_grading_company,
            trade.maker_grade,
        ),
    ]
    # Add both incoming copies first, then take both outgoing copies, so an
    # entry traded for the same printing at the same grade never touches 0 and
    # keeps its links to other trades, listings and offers.
    for _, receiver_id, variant_id, company, grade in sides:
        incoming, _ = CollectionEntry.objects.get_or_create(
            owner_id=receiver_id, variant_id=variant_id, grading_company=company, grade=grade
        )
        CollectionEntry.objects.filter(pk=incoming.pk).update(quantity=models.F("quantity") + 1)
    for outgoing_pk, *_ in sides:
        outgoing = CollectionEntry.objects.filter(pk=outgoing_pk).first() if outgoing_pk else None
        if outgoing is None:
            # Reserved copies can't be removed, so this shouldn't happen. Refusing
            # rolls back the receipt and everything above.
            raise TradeRefused("A traded card is missing from its collection. Nothing changed.")
        # This trade no longer reserves the copy (it's completed); copies
        # reserved by other active trades must stay.
        others = reserved_copies(outgoing)
        taken = CollectionEntry.objects.filter(pk=outgoing.pk, quantity__gte=1 + others).update(
            quantity=models.F("quantity") - 1
        )
        if not taken:
            raise TradeRefused("A traded card is no longer free to swap. Nothing changed.")

    Listing.objects.filter(pk=trade.listing_id, status=Listing.IN_TRADE).update(
        status=Listing.COMPLETED, closed_at=now
    )
    # Last-copy cleanup, on the quantities after both sides of the swap.
    for outgoing_pk, *_ in sides:
        entry = CollectionEntry.objects.filter(pk=outgoing_pk, quantity=0).first()
        if entry is not None:
            close_for_lost_entry(entry)
            entry.delete()


@transaction.atomic
def undo_receipt(user, trade_pk):
    """The participant takes back their own receipt confirmation.

    A conditional update from accepted: once both receipts are confirmed the
    trade is completed, so an undo can no longer apply. Raises
    Trade.DoesNotExist when the user isn't a participant, and TradeRefused
    when the trade is over or there is no receipt to undo. Returns the trade.
    """
    trade = participant_trades(user).get(pk=trade_pk)
    _, received_field = Trade.SIDE_FIELDS[trade.side(user)]
    changed = (
        participant_trades(user)
        .filter(pk=trade.pk, status=Trade.ACCEPTED, **{f"{received_field}__isnull": False})
        .update(**{received_field: None})
    )
    trade.refresh_from_db()
    if not changed:
        if trade.status == Trade.COMPLETED:
            raise TradeRefused(
                "This trade is complete, so receipts can no longer be undone. Nothing changed."
            )
        raise _not_in_progress(trade) or TradeRefused(
            "You haven't confirmed receipt, so there's nothing to undo. Nothing changed."
        )
    return trade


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

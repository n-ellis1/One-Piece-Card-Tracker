from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from collection.availability import free_copies
from collection.models import CollectionEntry

from .models import Listing, Offer, Trade
from .services import (
    ListingRefused,
    OfferRefused,
    accept_offer,
    close_listing,
    create_listing,
    decline_offer,
    is_blocked_by_reservation,
    make_offer,
    participant_trades,
    withdraw_offer,
)


@login_required
def index(request):
    """Open listings from every collector, searchable by card name or number.

    Each shows only the listed printing, its grade and the owner's username.
    The signed-in collector's own listings, whatever their status, are listed
    separately so they can see which ones closed and why.
    """
    query = request.GET.get("q", "").strip()[:100]
    # Other collectors' open listings only: your own are managed under Your listings.
    listings = (
        Listing.objects.filter(status=Listing.OPEN)
        .exclude(owner=request.user)
        .select_related("variant", "owner")
    )
    if query:
        listings = listings.filter(
            Q(variant__name__icontains=query) | Q(variant__number__icontains=query)
        )
    my_listings = (
        Listing.objects.filter(owner=request.user)
        .select_related("variant")
        .annotate(pending_count=Count("offers", filter=Q(offers__status=Offer.PENDING)))
    )
    my_offers = _with_reservation_notes(
        Offer.objects.filter(maker=request.user).select_related(
            "variant", "entry", "listing__variant", "listing__owner", "listing__entry", "trade"
        )
    )
    my_trades = [
        _from_my_side(trade, request.user)
        for trade in participant_trades(request.user).select_related(
            "owner", "maker", "owner_variant", "maker_variant"
        )
    ]
    return render(
        request,
        "trading/index.html",
        {
            "listings": listings,
            "query": query,
            "my_listings": my_listings,
            "my_offers": my_offers,
            "active_trades": [trade for trade in my_trades if trade.status == Trade.ACCEPTED],
            "trade_history": [trade for trade in my_trades if trade.status != Trade.ACCEPTED],
        },
    )


def _from_my_side(trade, user):
    """Label a trade's two cards as the one you give and the one you get."""
    trade.is_owner = trade.owner_id == user.pk
    if trade.is_owner:
        trade.my_card, trade.my_grade = trade.owner_variant, trade.owner_grade_label
        trade.their_card, trade.their_grade = trade.maker_variant, trade.maker_grade_label
        trade.other = trade.maker
    else:
        trade.my_card, trade.my_grade = trade.maker_variant, trade.maker_grade_label
        trade.their_card, trade.their_grade = trade.owner_variant, trade.owner_grade_label
        trade.other = trade.owner
    return trade


@login_required
@require_http_methods(["POST"])
def create(request):
    try:
        entry_pk = int(request.POST.get("entry", ""))
    except ValueError:
        raise Http404("No such entry in your collection.") from None
    try:
        listing = create_listing(request.user, entry_pk)
    except CollectionEntry.DoesNotExist:
        # Another collector's entry, or a missing one: a 404 either way.
        raise Http404("No such entry in your collection.") from None
    except ListingRefused as refusal:
        messages.error(request, str(refusal))
        return redirect("collection:index")
    messages.success(request, f"Listed {listing.variant.name} ({listing.grade_label}) for trade.")
    return redirect("trading:detail", pk=listing.pk)


@login_required
@require_http_methods(["POST"])
def close(request, pk):
    try:
        listing = close_listing(request.user, pk)
    except Listing.DoesNotExist:
        # Another collector's listing, or a missing one: a 404 either way.
        raise Http404("No such listing of yours.") from None
    except ListingRefused as refusal:
        messages.error(request, str(refusal))
        return redirect("trading:detail", pk=pk)
    messages.success(
        request, f"Closed your listing for {listing.variant.name} ({listing.grade_label})."
    )
    return redirect("trading:detail", pk=pk)


@login_required
@require_http_methods(["POST"])
def make_offer_view(request, pk):
    try:
        entry_pk = int(request.POST.get("entry", ""))
    except ValueError:
        raise Http404("No such entry in your collection.") from None
    try:
        offer = make_offer(request.user, pk, entry_pk)
    except (CollectionEntry.DoesNotExist, Listing.DoesNotExist):
        # Another collector's entry, or a missing entry or listing: a 404 either way.
        raise Http404("No such entry or listing.") from None
    except OfferRefused as refusal:
        messages.error(request, str(refusal))
        if Listing.objects.filter(pk=pk, status=Listing.OPEN).exists():
            return redirect("trading:detail", pk=pk)
        return redirect("trading:index")
    messages.success(
        request,
        f"Offered {offer.variant.name} ({offer.grade_label}) for "
        f"{offer.listing.variant.name} ({offer.listing.grade_label}).",
    )
    return redirect("trading:detail", pk=pk)


@login_required
@require_http_methods(["POST"])
def withdraw(request, pk):
    try:
        offer = withdraw_offer(request.user, pk)
    except Offer.DoesNotExist:
        # Someone else's offer, or a missing one: a 404 either way.
        raise Http404("No such offer of yours.") from None
    except OfferRefused as refusal:
        messages.error(request, str(refusal))
        return redirect("trading:index")
    messages.success(
        request,
        f"Withdrew your offer of {offer.variant.name} ({offer.grade_label}) for "
        f"{offer.listing.variant.name} ({offer.listing.grade_label}).",
    )
    return redirect("trading:index")


@login_required
@require_http_methods(["POST"])
def decline(request, pk):
    try:
        offer = decline_offer(request.user, pk)
    except Offer.DoesNotExist:
        # Not an offer on one of your listings, or a missing one: a 404 either way.
        raise Http404("No such offer on your listings.") from None
    except OfferRefused as refusal:
        messages.error(request, str(refusal))
        return redirect("trading:index")
    messages.success(
        request,
        f"Declined {offer.maker.username}'s offer of {offer.variant.name} ({offer.grade_label}).",
    )
    return redirect("trading:detail", pk=offer.listing_id)


@login_required
@require_http_methods(["POST"])
def accept(request, pk):
    try:
        trade = accept_offer(request.user, pk)
    except Offer.DoesNotExist:
        # Not an offer on one of your listings, or a missing one: a 404 either way.
        raise Http404("No such offer on your listings.") from None
    except OfferRefused as refusal:
        messages.error(request, str(refusal))
        listing_pk = Offer.objects.filter(pk=pk).values_list("listing_id", flat=True).first()
        return redirect("trading:detail", pk=listing_pk)
    messages.success(
        request,
        f"Accepted {trade.maker.username}'s offer of {trade.maker_variant.name} "
        f"({trade.maker_grade_label}) for {trade.owner_variant.name} ({trade.owner_grade_label}).",
    )
    return redirect("trading:detail", pk=trade.listing_id)


@login_required
def detail(request, pk):
    # Open listings are visible to any signed-in collector. Any other status is
    # the owner's business only: everyone else gets a 404.
    listing = get_object_or_404(
        Listing.objects.select_related("variant", "owner").filter(
            Q(status=Listing.OPEN) | Q(owner=request.user)
        ),
        pk=pk,
    )
    is_owner = listing.owner_id == request.user.pk
    context = {"listing": listing, "is_owner": is_owner}
    if is_owner:
        # Only each offered card, its grade and the maker's username: never the
        # maker's collection.
        pending = listing.offers.filter(status=Offer.PENDING).select_related(
            "variant", "maker", "entry", "listing__entry"
        )
        context["pending_offers"] = _with_reservation_notes(pending)
        # The trade this listing is in, once an offer has been accepted.
        context["accepted_trade"] = (
            listing.trades.filter(status=Trade.ACCEPTED)
            .select_related("maker", "maker_variant")
            .first()
        )
        # The most recent cancelled trade, for the owner's note on a reopened listing.
        context["cancelled_trade"] = (
            listing.trades.filter(status=Trade.CANCELLED)
            .select_related("maker", "cancelled_by")
            .order_by("-cancelled_at", "-pk")
            .first()
        )
        # The trade that completed this listing, if any.
        context["completed_trade"] = (
            listing.trades.filter(status=Trade.COMPLETED)
            .select_related("maker", "maker_variant")
            .first()
        )
    else:
        # Only the signed-in collector's own offers on this listing, newest first.
        latest = (
            listing.offers.filter(maker=request.user)
            .select_related("variant", "entry", "listing__entry")
            .order_by("-created_at", "-pk")
            .first()
        )
        context["my_offer"] = latest if latest and latest.status == Offer.PENDING else None
        if context["my_offer"]:
            _with_reservation_notes([context["my_offer"]])
        if context["my_offer"] is None:
            # Their most recent offer was declined: tell them, and let them offer again.
            if latest and latest.status == Offer.DECLINED:
                context["declined_offer"] = latest
            context["picker"] = _offer_picker(request)
    return render(request, "trading/detail.html", context)


def _with_reservation_notes(offers):
    """Mark each pending offer that can't be accepted while a card is reserved.

    Sets `blocked` on every offer; only pending offers can be blocked. The
    note never says which card or which trade, so neither side learns about
    the other collector's trades.
    """
    offers = list(offers)
    for offer in offers:
        offer.blocked = offer.status == Offer.PENDING and is_blocked_by_reservation(offer)
    return offers


# How many search results the offer picker shows at once.
OFFER_RESULT_LIMIT = 8


def _offer_picker(request):
    """Search the signed-in collector's own cards with a free copy, and the chosen one.

    GET only: searching and choosing write nothing. `offer_q` filters by card
    name or number, ignoring case, and shows at most OFFER_RESULT_LIMIT results
    with the total, so the collector can refine. `pick` is the chosen entry; it
    is honoured only if it is one of the collector's own entries with a free
    copy, and otherwise ignored. Only Make offer (a POST) creates an offer.
    """
    user = request.user
    query = request.GET.get("offer_q", "").strip()[:100]
    picker = {
        "query": query,
        "has_any": bool(_offerable_entries(user, limit=1)),
        "results": [],
        "total": 0,
        "picked": None,
    }
    if query:
        matches = _offerable_entries(user, query=query)
        picker["results"] = matches[:OFFER_RESULT_LIMIT]
        picker["total"] = len(matches)
        picker["more"] = len(matches) > OFFER_RESULT_LIMIT
    try:
        pick = int(request.GET.get("pick", ""))
    except ValueError:
        pick = None
    if pick is not None:
        chosen = _offerable_entries(user, pk=pick)
        picker["picked"] = chosen[0] if chosen else None
    return picker


def _offerable_entries(user, query="", pk=None, limit=None):
    """The collector's own entries with at least one free copy, ordered by name and grade.

    Each entry gets a `free` attribute with its free-copy count.
    """
    entries = CollectionEntry.objects.filter(owner=user).select_related("variant")
    if query:
        entries = entries.filter(
            Q(variant__name__icontains=query) | Q(variant__number__icontains=query)
        )
    if pk is not None:
        entries = entries.filter(pk=pk)
    offerable = []
    for entry in entries.order_by("variant__name", "variant__number", "grading_company", "grade"):
        entry.free = free_copies(entry)
        if entry.free >= 1:
            offerable.append(entry)
            if limit and len(offerable) >= limit:
                break
    return offerable

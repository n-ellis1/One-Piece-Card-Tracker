from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from collection.availability import free_copies
from collection.models import CollectionEntry

from .models import Listing, Offer
from .services import (
    ListingRefused,
    OfferRefused,
    close_listing,
    create_listing,
    decline_offer,
    make_offer,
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
    listings = Listing.objects.filter(status=Listing.OPEN).select_related("variant", "owner")
    if query:
        listings = listings.filter(
            Q(variant__name__icontains=query) | Q(variant__number__icontains=query)
        )
    my_listings = (
        Listing.objects.filter(owner=request.user)
        .select_related("variant")
        .annotate(pending_count=Count("offers", filter=Q(offers__status=Offer.PENDING)))
    )
    my_offers = Offer.objects.filter(maker=request.user).select_related(
        "variant", "listing__variant", "listing__owner"
    )
    return render(
        request,
        "trading/index.html",
        {
            "listings": listings,
            "query": query,
            "my_listings": my_listings,
            "my_offers": my_offers,
        },
    )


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
        context["pending_offers"] = listing.offers.filter(status=Offer.PENDING).select_related(
            "variant", "maker"
        )
    else:
        # Only the signed-in collector's own offers on this listing, newest first.
        latest = (
            listing.offers.filter(maker=request.user)
            .select_related("variant")
            .order_by("-created_at", "-pk")
            .first()
        )
        context["my_offer"] = latest if latest and latest.status == Offer.PENDING else None
        if context["my_offer"] is None:
            # Their most recent offer was declined: tell them, and let them offer again.
            if latest and latest.status == Offer.DECLINED:
                context["declined_offer"] = latest
            context["picker"] = _offer_picker(request)
    return render(request, "trading/detail.html", context)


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

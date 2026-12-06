from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from collection.models import CollectionEntry

from .models import Listing
from .services import ListingRefused, close_listing, create_listing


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
    return render(
        request,
        "trading/index.html",
        {
            "listings": listings,
            "query": query,
            "my_listings": Listing.objects.filter(owner=request.user).select_related("variant"),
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
def detail(request, pk):
    # Open listings are visible to any signed-in collector. Any other status is
    # the owner's business only: everyone else gets a 404.
    listing = get_object_or_404(
        Listing.objects.select_related("variant", "owner").filter(
            Q(status=Listing.OPEN) | Q(owner=request.user)
        ),
        pk=pk,
    )
    return render(
        request,
        "trading/detail.html",
        {"listing": listing, "is_owner": listing.owner_id == request.user.pk},
    )

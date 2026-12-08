from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from catalog import demo_scans
from catalog.models import CardVariant
from catalog.pricing import attach_saved_estimates, refresh_if_due
from catalog.providers import (
    PROVIDER_LABELS,
    DemoCatalogProvider,
    ProviderError,
    ProviderNotConfigured,
    get_catalog_provider,
)
from catalog.uploads import inspect_image
from catalog.vision import UnrecognizedDemoImage, get_vision_provider
from trading.services import active_listings_by_entry

from .availability import free_copies
from .browse import SORT_CHOICES, clean_sort, search_entries, sort_entries
from .forms import GradeForm, RemoveCopiesForm, ScanUploadForm, SearchForm
from .grades import UNGRADED, grade_label
from .models import CollectionEntry
from .selection import (
    SelectionExpired,
    SelectionInvalid,
    make_scan_token,
    make_selection_token,
    read_scan_token,
    read_selection_token,
)
from .services import NotEnoughFreeCopies, add_confirmed_copy, remove_copies
from .totals import collection_totals
from .wear import poster_wear

EXPIRED_MESSAGE = (
    "That selection has expired. Search again and pick the printing. Nothing was added."
)
INVALID_MESSAGE = (
    "That selection isn't valid. Search again and pick the printing. Nothing was added."
)
COLLECTION_PAGE_SIZE = 12


def _page_number(request):
    """The requested page, or 1. Django's get_page() would send 0 or -1 to the last page."""
    try:
        return max(int(request.GET.get("page", "")), 1)
    except ValueError:
        return 1


@login_required
def my_collection(request):
    # Saved prices only: My Collection never calls a provider.
    entries = attach_saved_estimates(
        CollectionEntry.objects.filter(owner=request.user).select_related("variant")
    )
    # The total always covers the whole collection, whatever is searched or sorted.
    total, demo_total = collection_totals(entries)
    query = request.GET.get("q", "").strip()[:100]
    sort = clean_sort(request.GET.get("sort", ""))
    matching = sort_entries(search_entries(entries, query), sort)
    # Paged after search and sort. A missing, non-numeric or below-1 page shows
    # page 1; a page past the end shows the last page.
    page = Paginator(matching, COLLECTION_PAGE_SIZE).get_page(_page_number(request))
    shown = page.object_list
    listings = active_listings_by_entry(request.user)
    for entry in shown:
        # Wear is seeded from the entry itself, never from its place in the grid.
        entry.wear = poster_wear(entry)
        entry.free = free_copies(entry)
        entry.reserved = entry.quantity - entry.free
        entry.active_listing = listings.get(entry.pk)
    return render(
        request,
        "collection/index.html",
        {
            "has_entries": bool(entries),
            "entry_count": len(entries),
            "entries": shown,
            "page_obj": page,
            "match_count": len(matching),
            # Page links keep the search and sort; the page number is added in the template.
            "page_params": urlencode({"q": query, "sort": sort} if query else {"sort": sort}),
            "total": total,
            "demo_total": demo_total,
            "query": query,
            "sort": sort,
            "sort_choices": SORT_CHOICES,
        },
    )


@login_required
def search(request):
    form = SearchForm(request.GET or None)
    context = {"form": form, "results": None, "setup_error": None, "provider_error": None}
    if form.is_valid():
        query = form.cleaned_data["q"]
        try:
            provider = get_catalog_provider()
            cards = provider.search(query)
        except ProviderNotConfigured as error:
            context["setup_error"] = str(error)
        except ProviderError as error:
            context["provider_error"] = str(error)
            context["provider_error_retryable"] = error.retryable
        else:
            context["provider_label"] = PROVIDER_LABELS.get(provider.name, provider.name)
            context["results"] = [
                {"card": card, "token": make_selection_token(request.user, card)} for card in cards
            ]
    else:
        try:
            get_catalog_provider()
        except ProviderNotConfigured as error:
            context["setup_error"] = str(error)
    return render(request, "collection/search.html", context)


UNRECOGNIZED_DEMO_MESSAGE = (
    "Demo mode only recognizes the sample cards on this page. Try a sample, or use "
    "manual search to find your card."
)
NO_CODE_MESSAGE = (
    "The scan couldn't find a card number in that photo. Search by the card's name or "
    "number instead. Nothing was added."
)
SCAN_EXPIRED_MESSAGE = "That scan has expired. Scan the card again. Nothing was added."
SCAN_INVALID_MESSAGE = "That scan result isn't valid. Scan the card again. Nothing was added."


def _scan_page(request, form=None, status=200, **extra):
    context = {
        "form": form or ScanUploadForm(),
        "samples": demo_scans.SAMPLES,
        "setup_error": None,
        "demo_mode": False,
    }
    try:
        provider = get_vision_provider()
    except ProviderNotConfigured as error:
        context["setup_error"] = str(error)
    else:
        context["demo_mode"] = provider.name == "demo"
    context.update(extra)
    return render(request, "collection/scan.html", context, status=status)


@login_required
@require_http_methods(["GET", "POST"])
def scan(request):
    if request.method == "GET":
        return _scan_page(request)

    form = ScanUploadForm(request.POST, request.FILES)
    sample = demo_scans.SAMPLES_BY_KEY.get(request.POST.get("sample", ""))
    if sample is not None:
        # A sample goes through the same checks and provider as an upload.
        image = inspect_image(demo_scans.sample_bytes(sample))
    elif form.is_valid():
        image = form.cleaned_data["photo"]
    else:
        return _scan_page(request, form)

    try:
        provider = get_vision_provider()
        reading = provider.read(image)
    except ProviderNotConfigured as error:
        return _scan_page(request, setup_error=str(error))
    except UnrecognizedDemoImage:
        return _scan_page(request, scan_error=UNRECOGNIZED_DEMO_MESSAGE)
    except ProviderError as error:
        return _scan_page(request, scan_error=f"{error} Try again, or use manual search.")
    finally:
        # The photo is discarded as soon as it has been read.
        image = None

    return _route_scan(request, reading)


def _route_scan(request, reading):
    """Send the collector on from a reading, using its card codes only.

    No code (or an unreadable card) goes to manual search. Otherwise the results
    page searches the one code, or asks the collector to choose between several.
    Hints never decide anything here.
    """
    codes = reading.codes
    if not codes:
        messages.info(request, NO_CODE_MESSAGE)
        return redirect("collection:search")
    params = {"s": make_scan_token(request.user, reading)}
    if len(codes) == 1:
        params["code"] = codes[0]
    return redirect(f"{reverse('collection:scan_results')}?{urlencode(params)}")


def _scan_catalog(scan_data):
    """Demo scans always search the demo catalog, whatever CATALOG_PROVIDER says."""
    if scan_data["demo"]:
        return DemoCatalogProvider()
    return get_catalog_provider()


@login_required
def scan_results(request):
    token = request.GET.get("s", "")
    try:
        scan_data = read_scan_token(request.user, token)
    except SelectionExpired:
        messages.error(request, SCAN_EXPIRED_MESSAGE)
        return redirect("collection:scan")
    except SelectionInvalid:
        messages.error(request, SCAN_INVALID_MESSAGE)
        return redirect("collection:scan")

    codes = scan_data["codes"]
    code = request.GET.get("code", "")
    if code not in codes:
        code = codes[0] if len(codes) == 1 else ""

    context = {
        "scan": scan_data,
        "scan_token": token,
        "codes": codes,
        "code": code,
        "results": None,
        "setup_error": None,
        "provider_error": None,
    }
    if code:
        try:
            catalog = _scan_catalog(scan_data)
            cards = catalog.search(code)
        except ProviderNotConfigured as error:
            context["setup_error"] = str(error)
        except ProviderError as error:
            context["provider_error"] = str(error)
            context["provider_error_retryable"] = error.retryable
        else:
            # Every row for the code is shown. Scan hints never filter or hide a candidate.
            context["provider_label"] = PROVIDER_LABELS.get(catalog.name, catalog.name)
            context["results"] = [
                {"card": card, "token": make_selection_token(request.user, card)} for card in cards
            ]
    return render(request, "collection/scan_results.html", context)


@login_required
def card_detail(request, pk):
    # Owner-scoped: another collector's entry, or a missing one, is a 404.
    entry = get_object_or_404(
        CollectionEntry.objects.select_related("variant"), pk=pk, owner=request.user
    )
    refresh = refresh_if_due(entry)
    entry.free = free_copies(entry)
    entry.reserved = entry.quantity - entry.free
    entry.active_listing = active_listings_by_entry(request.user).get(entry.pk)
    return render(
        request,
        "collection/detail.html",
        {
            "entry": entry,
            "estimate": refresh.estimate,
            "refresh": refresh,
            "graded": entry.is_graded,
        },
    )


@login_required
@require_http_methods(["POST"])
def remove(request, pk):
    # Another collector's entry, or one that doesn't exist, is a 404 either way,
    # so the response never reveals what anyone else owns.
    if not CollectionEntry.objects.filter(pk=pk, owner=request.user).exists():
        raise Http404("No such entry in your collection.")
    form = RemoveCopiesForm(request.POST)
    if not form.is_valid():
        for error in form.errors.get("count", []):
            messages.error(request, f"{error} Nothing was removed.")
        return redirect("collection:index")

    count = form.cleaned_data["count"]
    try:
        entry, remaining, listings_closed, offers_closed = remove_copies(request.user, pk, count)
    except CollectionEntry.DoesNotExist:
        raise Http404("No such entry in your collection.") from None
    except NotEnoughFreeCopies as refusal:
        messages.error(request, _refusal_message(refusal))
        return redirect("collection:index")

    removed = f"Removed {_copies(count)} of {entry.variant.name} ({entry.grade_label})."
    if remaining:
        messages.success(request, f"{removed} You now have {remaining}.")
    else:
        gone = f"{removed} It's no longer in your collection."
        if listings_closed:
            # Only when a listing actually closed.
            gone += " Your listing for it has closed: card no longer available."
        if offers_closed == 1:
            # Only the collector's own offers made with this card.
            gone += " Your pending offer with it has closed: card no longer available."
        elif offers_closed:
            gone += (
                f" Your {offers_closed} pending offers with it have closed: "
                "card no longer available."
            )
        messages.success(request, gone)
    return redirect("collection:index")


def _copies(count):
    return f"{count} cop{'y' if count == 1 else 'ies'}"


def _refusal_message(refusal):
    entry = refusal.entry
    free = refusal.free
    return (
        f"You can't remove {_copies(refusal.requested)} of {entry.variant.name} "
        f"({entry.grade_label}). Only {free} {'is' if free == 1 else 'are'} free to remove. "
        "Nothing was removed."
    )


def _back_to_search(request, message, query=""):
    messages.error(request, message)
    url = reverse("collection:search")
    return redirect(f"{url}?{urlencode({'q': query})}" if query else url)


@login_required
@require_http_methods(["GET", "POST"])
def confirm(request):
    data = request.POST if request.method == "POST" else request.GET
    query = data.get("q", "")
    try:
        card = read_selection_token(request.user, data.get("t"))
    except SelectionExpired:
        return _back_to_search(request, EXPIRED_MESSAGE, query)
    except SelectionInvalid:
        return _back_to_search(request, INVALID_MESSAGE, query)

    has_grade = "grading_company" in data
    form = GradeForm(data if has_grade else {"grading_company": UNGRADED, "grade": ""})

    if request.method == "POST" and form.is_valid():
        company = form.cleaned_data["grading_company"]
        grade = form.cleaned_data["grade"]
        entry = add_confirmed_copy(request.user, card, company, grade)
        if entry is not None:
            messages.success(
                request,
                f"Added {card.name} ({entry.grade_label}). You now have {entry.quantity}.",
            )
        return redirect("collection:index")

    # What the collector already owns of this printing (their own entries only).
    owned = CollectionEntry.objects.none()
    variant = CardVariant.objects.filter(
        provider=card.provider, provider_id=card.provider_id
    ).first()
    if variant:
        owned = CollectionEntry.objects.filter(owner=request.user, variant=variant)

    projection = None
    if form.is_valid():
        company = form.cleaned_data["grading_company"]
        grade = form.cleaned_data["grade"]
        match = owned.filter(grading_company=company, grade=grade).first()
        current = match.quantity if match else 0
        projection = {
            "label": grade_label(company, grade),
            "company": company,
            "grade": grade,
            "current": current,
            "after": current + 1,
        }

    # Back returns to wherever the printing was chosen: scan results or manual search.
    scan_token = data.get("s", "")
    scan_code = data.get("code", "")
    if scan_token:
        back_params = {"s": scan_token, "code": scan_code}
        back_url = f"{reverse('collection:scan_results')}?{urlencode(back_params)}"
    else:
        back_url = reverse("collection:search") + (f"?{urlencode({'q': query})}" if query else "")

    return render(
        request,
        "collection/confirm.html",
        {
            "card": card,
            "token": data.get("t"),
            "query": query,
            "scan_token": scan_token,
            "scan_code": scan_code,
            "back_url": back_url,
            "form": form,
            "owned": owned,
            "projection": projection,
        },
    )

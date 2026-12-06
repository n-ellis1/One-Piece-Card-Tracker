from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from catalog.models import CardVariant
from catalog.providers import (
    PROVIDER_LABELS,
    ProviderError,
    ProviderNotConfigured,
    get_catalog_provider,
)

from .forms import GradeForm, SearchForm
from .grades import UNGRADED, grade_label
from .models import CollectionEntry
from .selection import (
    SelectionExpired,
    SelectionInvalid,
    make_selection_token,
    read_selection_token,
)
from .services import add_confirmed_copy

EXPIRED_MESSAGE = (
    "That selection has expired. Search again and pick the printing. Nothing was added."
)
INVALID_MESSAGE = (
    "That selection isn't valid. Search again and pick the printing. Nothing was added."
)


@login_required
def my_collection(request):
    entries = CollectionEntry.objects.filter(owner=request.user).select_related("variant")
    return render(request, "collection/index.html", {"entries": entries})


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

    return render(
        request,
        "collection/confirm.html",
        {
            "card": card,
            "token": data.get("t"),
            "query": query,
            "form": form,
            "owned": owned,
            "projection": projection,
        },
    )

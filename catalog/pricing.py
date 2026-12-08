"""Stored price estimates: saving, looking up and labelling them.

Only `market_price` is ever used, never `low_price` (PRD: low_price can be an
outlier). TCG API Free has no graded prices, so its price is saved only as the
variant's Ungraded estimate, and a graded entry uses only an estimate for its
own exact grade.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from collection.grades import UNGRADED

from . import demo_catalog
from .models import PriceEstimate
from .providers import DEMO, TCGAPI, ProviderError, ProviderNotConfigured, TcgApiCatalogProvider

CENT = Decimal("0.01")
FAILING = "failing"

# A price is refreshed when it hasn't been checked successfully for this long.
REFRESH_AFTER = timedelta(hours=24)
# After a failed refresh, that variant and grade waits this long (initial value).
RETRY_AFTER = timedelta(minutes=15)


@dataclass(frozen=True)
class PriceQuote:
    """One provider answer for a variant's Ungraded price. `price` may be None."""

    price: str | None
    as_of: str | None
    source: str
    is_demo: bool


class DemoPricingProvider:
    """Prices demo cards from the demo catalog. Never prices a live card."""

    name = DEMO

    def ungraded_price(self, variant):
        row = next((r for r in demo_catalog.CARDS if r["provider_id"] == variant.provider_id), None)
        if not variant.is_demo or row is None:
            raise ProviderError("Demo pricing only prices demo cards.")
        return PriceQuote(row["market_price"], row["market_price_as_of"], DEMO, True)


class TcgApiPricingProvider:
    """TCG API Free: searches the card number and reads the matching row's market_price."""

    name = TCGAPI

    def __init__(self, api_key):
        self.catalog = TcgApiCatalogProvider(api_key)

    def ungraded_price(self, variant):
        for card in self.catalog.search(variant.number):
            if card.provider_id == variant.provider_id:
                return PriceQuote(card.market_price, card.market_price_as_of, TCGAPI, False)
        # The printing wasn't in the results: a successful answer with no price.
        return PriceQuote(None, None, TCGAPI, False)


class FailingPricingProvider:
    """A local stub for checking outages in the browser. Never makes a network call."""

    name = FAILING

    def ungraded_price(self, variant):
        raise ProviderError("The pricing provider is unavailable (simulated failure).")


def get_pricing_provider(variant):
    """Pick the pricing provider for one variant, from PRICING_PROVIDER.

    `failing` applies to every card, demo cards included. Otherwise demo cards
    are always priced by demo pricing, and live cards need TCG API with its key.
    """
    choice = getattr(settings, "PRICING_PROVIDER", DEMO)
    if choice == FAILING:
        return FailingPricingProvider()
    if variant.is_demo:
        return DemoPricingProvider()
    if choice == TCGAPI:
        key = getattr(settings, "TCGAPI_KEY", "")
        if not key or key.startswith("your-"):
            raise ProviderNotConfigured(
                "TCG API pricing is selected (PRICING_PROVIDER=tcgapi), but TCGAPI_KEY isn't "
                "set. Add your key to .env to refresh live prices."
            )
        return TcgApiPricingProvider(key)
    if choice == DEMO:
        raise ProviderNotConfigured(
            "Demo pricing only prices demo cards. Set PRICING_PROVIDER=tcgapi and TCGAPI_KEY "
            "in .env to refresh live prices."
        )
    raise ProviderNotConfigured(
        f"PRICING_PROVIDER is set to {choice!r}. Use 'demo', 'tcgapi' or 'failing' in .env."
    )


def parse_price(value):
    if value is None or value == "":
        return None
    try:
        price = Decimal(str(value))
    except InvalidOperation:
        return None
    if not price.is_finite() or price < 0:
        return None
    return price.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_as_of(value):
    """Accepts a date or the date part of an ISO date-time string."""
    if not value:
        return None
    try:
        return parse_date(str(value)[:10])
    except ValueError:
        return None


@transaction.atomic
def record_ungraded_success(variant, *, price, as_of, source, is_demo, now):
    """Record a successful check of the variant's Ungraded price.

    A successful "no price" answer still counts as a check. It keeps any last
    known price and its original date rather than erasing them.
    """
    estimate, _ = PriceEstimate.objects.get_or_create(
        variant=variant, grading_company=UNGRADED, grade=""
    )
    price = parse_price(price)
    if price is not None:
        estimate.price = price
        estimate.as_of = parse_as_of(as_of)
        estimate.source = source
        estimate.is_demo = is_demo
    elif estimate.price is None:
        estimate.source = source
        estimate.is_demo = is_demo
    estimate.last_success_at = now
    estimate.last_attempt_at = now
    estimate.save()
    return estimate


def save_confirmed_price(variant, card, now):
    """Save the confirmed search row's market_price as the Ungraded estimate.

    Called whatever grade the collector confirms: the catalog's price is never
    stored against a graded copy.
    """
    return record_ungraded_success(
        variant,
        price=card.market_price,
        as_of=card.market_price_as_of,
        source=card.provider,
        is_demo=card.is_demo,
        now=now,
    )


def estimate_for(entry):
    """The estimate for this entry's exact printing and grade, or None."""
    return PriceEstimate.objects.filter(
        variant=entry.variant, grading_company=entry.grading_company, grade=entry.grade
    ).first()


@transaction.atomic
def record_failed_attempt(variant, now):
    """Record a failed refresh. Only the attempt time changes: the last known
    price, its date and the last successful check stay as they were."""
    estimate, _ = PriceEstimate.objects.get_or_create(
        variant=variant, grading_company=UNGRADED, grade=""
    )
    PriceEstimate.objects.filter(pk=estimate.pk).update(last_attempt_at=now)
    estimate.last_attempt_at = now
    return estimate


def _failed_message(estimate):
    if estimate is not None and estimate.price is not None:
        return (
            "The price couldn't be refreshed just now. Showing the last known price "
            "and its date. It will be checked again in a few minutes."
        )
    return "The price couldn't be refreshed just now. It will be checked again in a few minutes."


def attach_saved_estimates(entries):
    """Set `entry.estimate` from saved data only, in one query. Never calls a provider,
    so My Collection loads whatever state the providers are in."""
    entries = list(entries)
    estimates = {
        (e.variant_id, e.grading_company, e.grade): e
        for e in PriceEstimate.objects.filter(variant__in={entry.variant_id for entry in entries})
    }
    for entry in entries:
        entry.estimate = estimates.get((entry.variant_id, entry.grading_company, entry.grade))
    return entries


@dataclass(frozen=True)
class RefreshResult:
    estimate: PriceEstimate | None
    status: str
    message: str = ""


def refresh_if_due(entry, now=None):
    """Refresh the entry's price when it is due, and return what to show.

    Only Ungraded entries are refreshed: no permitted source has graded prices,
    so a graded entry never calls a provider. An Ungraded price is due when it
    has no successful check in the last 24 hours; a successful "no price" answer
    counts as a check. The provider is called outside any transaction, so no
    database lock is held during the network request.
    """
    now = now or timezone.now()
    estimate = estimate_for(entry)
    if entry.grading_company != UNGRADED:
        return RefreshResult(estimate, "graded")
    if estimate and estimate.last_success_at and now - estimate.last_success_at < REFRESH_AFTER:
        return RefreshResult(estimate, "fresh")

    # A due price that was attempted in the last 15 minutes failed then (a success
    # would have made it fresh), so it waits before the provider is called again.
    if estimate and estimate.last_attempt_at and now - estimate.last_attempt_at < RETRY_AFTER:
        return RefreshResult(estimate, "waiting", _failed_message(estimate))

    try:
        provider = get_pricing_provider(entry.variant)
    except ProviderNotConfigured as error:
        # Not an attempt: nothing was called. The stored price stays on screen.
        return RefreshResult(estimate, "not_configured", str(error))
    try:
        quote = provider.ungraded_price(entry.variant)
    except ProviderError as error:
        estimate = record_failed_attempt(entry.variant, now)
        message = _failed_message(estimate)
        if not error.retryable:
            # A refused request (401 or 403) says why, instead of only "just now".
            message = f"{error} {message}"
        return RefreshResult(estimate, "failed", message)

    estimate = record_ungraded_success(
        entry.variant,
        price=quote.price,
        as_of=quote.as_of,
        source=quote.source,
        is_demo=quote.is_demo,
        now=now,
    )
    return RefreshResult(estimate, "refreshed")

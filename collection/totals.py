"""The partial collection total (PRD stories 41–46, Q16).

Each copy is multiplied by the saved estimate for its exact printing and grade.
Copies without a usable estimate are left out and the coverage says so
("based on N of M copies"). Demo prices are totalled separately and never
mixed into the real total. Reserved copies still count: the total uses each
entry's full quantity. Works only on estimates already attached by
`catalog.pricing.attach_saved_estimates()`, so it never calls a provider.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Total:
    value: Decimal
    covered: int  # copies with a usable estimate
    copies: int  # every copy in the collection
    first_date: date | None
    last_date: date | None

    @property
    def has_estimate(self):
        return self.covered > 0

    @property
    def single_date(self):
        return self.first_date is not None and self.first_date == self.last_date


def _total(entries, copies, *, demo):
    value = Decimal("0.00")
    covered = 0
    dates = []
    for entry in entries:
        estimate = getattr(entry, "estimate", None)
        if estimate is None or estimate.price is None or estimate.is_demo != demo:
            continue
        value += estimate.price * entry.quantity
        covered += entry.quantity
        if estimate.as_of:
            dates.append(estimate.as_of)
    return Total(value, covered, copies, min(dates, default=None), max(dates, default=None))


def collection_totals(entries):
    """Return (real total, demo total) for the whole collection."""
    entries = list(entries)
    copies = sum(entry.quantity for entry in entries)
    return _total(entries, copies, demo=False), _total(entries, copies, demo=True)

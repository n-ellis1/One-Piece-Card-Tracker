"""Search and sort for My Collection (PRD stories 34–37).

Both work on entries whose saved estimates are already attached by
`catalog.pricing.attach_saved_estimates()`, so nothing here calls a provider.
Prices come from each entry's exact printing and grade: a graded entry with
only an Ungraded estimate is unpriced.
"""

NEWEST = "newest"
SORT_CHOICES = [
    (NEWEST, "Newest added"),
    ("oldest", "Oldest added"),
    ("price_high", "Price high to low"),
    ("price_low", "Price low to high"),
    ("name_az", "Name A–Z"),
    ("name_za", "Name Z–A"),
]
SORT_VALUES = {value for value, _ in SORT_CHOICES}


def clean_sort(value):
    """An unknown sort falls back to the default, Newest added."""
    return value if value in SORT_VALUES else NEWEST


def search_entries(entries, query):
    """Entries whose card name or number contains the query, ignoring case."""
    needle = query.strip().casefold()
    if not needle:
        return list(entries)
    return [
        entry
        for entry in entries
        if needle in entry.variant.name.casefold() or needle in entry.variant.number.casefold()
    ]


def _price(entry):
    estimate = getattr(entry, "estimate", None)
    return None if estimate is None else estimate.price


def _name_key(entry):
    return (entry.variant.name.casefold(), entry.variant.number, entry.grade_label, entry.pk)


def sort_entries(entries, sort):
    """Return the entries in the chosen order.

    In both price sorts, entries without a price at their own grade go last,
    and ties (unpriced entries included) are broken by name A–Z.
    """
    entries = list(entries)
    sort = clean_sort(sort)
    if sort == NEWEST:
        return sorted(entries, key=lambda e: (e.added_at, e.pk), reverse=True)
    if sort == "oldest":
        return sorted(entries, key=lambda e: (e.added_at, e.pk))
    if sort in ("price_high", "price_low"):
        sign = -1 if sort == "price_high" else 1

        def key(entry):
            price = _price(entry)
            return (price is None, 0 if price is None else sign * price, _name_key(entry))

        return sorted(entries, key=key)
    return sorted(entries, key=_name_key, reverse=(sort == "name_za"))

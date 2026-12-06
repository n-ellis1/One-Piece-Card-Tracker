"""The signed token that carries a chosen search result to the confirm step.

The token holds the candidate's catalog details, so picking a printing writes
nothing and costs no second provider request. It is signed (tamper-proof),
tied to the collector who searched, and expires after SELECTION_MAX_AGE.
"""

from django.core import signing

from catalog.providers import CatalogCard

SELECTION_SALT = "collection.selection"
SELECTION_MAX_AGE = 10 * 60  # seconds


class SelectionExpired(Exception):
    pass


class SelectionInvalid(Exception):
    pass


def make_selection_token(user, card):
    return signing.dumps({"user": user.pk, "card": card.to_dict()}, salt=SELECTION_SALT)


def read_selection_token(user, token):
    """Return the CatalogCard, or raise SelectionExpired / SelectionInvalid."""
    try:
        data = signing.loads(token or "", salt=SELECTION_SALT, max_age=SELECTION_MAX_AGE)
    except signing.SignatureExpired:
        raise SelectionExpired from None
    except signing.BadSignature:
        raise SelectionInvalid from None
    if data.get("user") != user.pk:
        raise SelectionInvalid
    try:
        return CatalogCard.from_dict(data["card"])
    except (KeyError, TypeError):
        raise SelectionInvalid from None

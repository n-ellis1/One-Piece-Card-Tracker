"""Catalog provider interface, with a demo catalog and the TCG API client.

The provider is chosen explicitly with the CATALOG_PROVIDER setting. A real
provider without its key raises ProviderNotConfigured; the app shows a setup
message and never falls back to demo data.
"""

import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass

from django.conf import settings

from . import demo_catalog
from .images import display_image_url, live_thumbnail_url
from .links import tcgplayer_product_url

DEMO = "demo"
TCGAPI = "tcgapi"

logger = logging.getLogger(__name__)

# Cloudflare in front of api.tcgapi.dev blocks urllib's default User-Agent
# ("Python-urllib/3.x") with error 1010 (LC-05). TCG API's docs set no format,
# and its official SDKs send whatever User-Agent the caller supplies, so this
# names the app as a product/version token (RFC 9110). It carries nothing
# personal.
USER_AGENT = "card-tracker/1.0"


class ProviderNotConfigured(Exception):
    """A real provider is selected but its key or setting is missing."""


class ProviderError(Exception):
    """The provider couldn't answer (network error, quota, bad response)."""

    # Whether trying again later might work. Pages add "Try again later" only then.
    retryable = True


class ProviderRejected(ProviderError):
    """The provider refused the request (HTTP 401 or 403). Retrying won't help."""

    retryable = False


def _rejection_detail(error):
    """Cloudflare's error code and ray ID from a refused response, if present.

    Only these two values are kept, each checked against a strict pattern; the
    raw body is never logged or shown, and the request's key is never read.
    """
    code = ray = None
    try:
        body = json.loads(error.read(4096).decode("utf-8", "replace"))
        if isinstance(body, dict):
            code = body.get("error_code")
            ray = body.get("ray_id")
    except (ValueError, OSError, AttributeError):
        pass
    if ray is None and error.headers is not None:
        ray = error.headers.get("CF-RAY")
    code = str(code) if code is not None and re.fullmatch(r"\d{1,5}", str(code)) else None
    ray = str(ray) if ray is not None and re.fullmatch(r"[A-Za-z0-9-]{1,40}", str(ray)) else None
    return code, ray


@dataclass(frozen=True)
class CatalogCard:
    """One exact printing as a provider returned it. Not saved until confirmed."""

    provider: str
    provider_id: str
    name: str
    number: str
    set_name: str = ""
    rarity: str = ""
    finish: str = ""
    image_url: str = ""
    tcgplayer_id: str = ""
    market_price: str | None = None
    market_price_as_of: str | None = None

    @property
    def is_demo(self):
        return self.provider == DEMO

    @property
    def display_image(self):
        return display_image_url(self.is_demo, self.image_url)

    @property
    def live_thumbnail(self):
        """This printing's own catalog image, when LIVE_CARD_THUMBNAILS is on."""
        return live_thumbnail_url(self.is_demo, self.image_url)

    @property
    def tcgplayer_url(self):
        return tcgplayer_product_url(self.is_demo, self.tcgplayer_id)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


class DemoCatalogProvider:
    """Fictional cards with self-made mock images. Serves demo data only."""

    name = DEMO

    def search(self, query):
        query = query.strip().lower()
        if not query:
            return []
        return [
            CatalogCard(provider=DEMO, **row)
            for row in demo_catalog.CARDS
            if query in row["number"].lower() or query in row["name"].lower()
        ]


class TcgApiCatalogProvider:
    """TCG API (tcgapi.dev) Free plan: English One Piece printings only."""

    name = TCGAPI
    base_url = "https://api.tcgapi.dev/v1/search"
    game = "one-piece-card-game"
    timeout_seconds = 10

    def __init__(self, api_key):
        self.api_key = api_key

    def search(self, query):
        query = query.strip()
        if not query:
            return []
        params = urllib.parse.urlencode({"q": query, "game": self.game, "page": 1})
        request = urllib.request.Request(
            f"{self.base_url}?{params}",
            headers={
                "X-API-Key": self.api_key,
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise ProviderError("The catalog's daily request limit has been reached.") from None
            if error.code in (401, 403):
                raise self._rejected(error) from None
            raise ProviderError(f"The catalog returned HTTP {error.code}.") from None
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise ProviderError("The catalog couldn't be reached.") from None
        return [self.map_row(row) for row in payload.get("data", [])]

    @staticmethod
    def _rejected(error):
        code, ray = _rejection_detail(error)
        logger.warning(
            "TCG API refused a request: HTTP %s, Cloudflare error %s, ray %s",
            error.code,
            code or "none",
            ray or "none",
        )
        if error.code == 401:
            return ProviderRejected(
                "TCG API rejected the API key (HTTP 401). Check TCGAPI_KEY in .env, "
                "then restart the server."
            )
        cloudflare = f", Cloudflare error {code}" if code else ""
        return ProviderRejected(
            f"TCG API refused the request (HTTP 403{cloudflare}). Trying again won't help. "
            "Check the TCG API setup; the server log has the provider's error code and ray ID."
        )

    @staticmethod
    def map_row(row):
        def text(key):
            value = row.get(key)
            return "" if value is None else str(value)

        price = row.get("market_price")
        return CatalogCard(
            provider=TCGAPI,
            provider_id=text("id"),
            tcgplayer_id=text("tcgplayer_id"),
            name=text("name"),
            number=text("number"),
            set_name=text("set_name"),
            rarity=text("rarity"),
            finish=text("printing"),
            image_url=text("image_url"),
            # Only market_price is used, never low_price (PRD: low_price can be an outlier).
            market_price=None if price is None else str(price),
            market_price_as_of=row.get("market_price_as_of"),
        )


PROVIDER_LABELS = {DEMO: "Demo catalog", TCGAPI: "TCG API"}


def get_catalog_provider():
    choice = getattr(settings, "CATALOG_PROVIDER", DEMO)
    if choice == DEMO:
        return DemoCatalogProvider()
    if choice == TCGAPI:
        key = getattr(settings, "TCGAPI_KEY", "")
        # The .env.example placeholder counts as missing.
        if not key or key.startswith("your-"):
            raise ProviderNotConfigured(
                "The TCG API catalog is selected (CATALOG_PROVIDER=tcgapi), but TCGAPI_KEY "
                "isn't set. Add your key to .env, or set CATALOG_PROVIDER=demo to use the "
                "demo catalog."
            )
        return TcgApiCatalogProvider(key)
    raise ProviderNotConfigured(
        f"CATALOG_PROVIDER is set to {choice!r}. Use 'demo' or 'tcgapi' in .env."
    )

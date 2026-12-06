"""Vision provider interface and card-code extraction for Scan Card.

The vision provider reads a card photo; the app pulls card codes out of what
it read and searches the catalog with them. Rarity, colour and parallel hints
never filter candidates (LC-03, LC-04a). The provider is chosen explicitly with
the VISION_PROVIDER setting. A real provider without its key raises
ProviderNotConfigured, and the app never falls back to demo data.

Photos are passed in memory and never logged: nothing in this module logs.
"""

import base64
import hashlib
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from django.conf import settings

from . import demo_scans
from .providers import ProviderError, ProviderNotConfigured

DEMO = "demo"
GROK = "grok"

# Real code prefixes (PRD scan flow). PRB is listed before P so it matches whole.
CARD_CODE_PATTERN = re.compile(r"\b(?:OP|ST|EB|PRB|P)\d{0,2}-\d{3}\b")


def extract_card_codes(text):
    """Return the card codes found in a reading's card_number, in order, without duplicates."""
    codes = []
    for code in CARD_CODE_PATTERN.findall((text or "").upper()):
        if code not in codes:
            codes.append(code)
    return codes


@dataclass(frozen=True)
class ScanReading:
    """What the vision provider read from a photo. Hints are kept but never filter."""

    readable: bool
    card_number: str | None = None
    name: str | None = None
    language: str | None = None
    rarity_mark: str | None = None
    colors: tuple = ()
    parallel_hints: tuple = ()
    unreadable_reason: str | None = None
    is_demo: bool = False

    @property
    def codes(self):
        return extract_card_codes(self.card_number) if self.readable else []

    @property
    def is_english(self):
        # A missing language isn't treated as non-English.
        return not self.language or self.language.strip().lower() in {"english", "en"}

    @classmethod
    def from_mapping(cls, data, is_demo=False):
        def text(key):
            value = data.get(key)
            return value.strip() or None if isinstance(value, str) else None

        def strings(key):
            value = data.get(key)
            return tuple(str(item) for item in value) if isinstance(value, list) else ()

        return cls(
            readable=bool(data.get("readable")),
            card_number=text("card_number"),
            name=text("name"),
            language=text("language"),
            rarity_mark=text("rarity_mark"),
            colors=strings("colors"),
            parallel_hints=strings("parallel_hints"),
            unreadable_reason=text("unreadable_reason"),
            is_demo=is_demo,
        )


class UnrecognizedDemoImage(Exception):
    """Demo mode was given a photo that isn't one of the bundled samples."""


class DemoVisionProvider:
    """Recognizes the bundled sample images by their content. Serves demo readings only."""

    name = DEMO

    def read(self, image):
        sample = demo_scans.sample_for_digest(hashlib.sha256(image.data).hexdigest())
        if sample is None:
            raise UnrecognizedDemoImage
        return ScanReading.from_mapping(sample["reading"], is_demo=True)


CONFIDENCE = {"type": "string", "enum": ["high", "medium", "low"]}
NULLABLE_TEXT = {"type": ["string", "null"]}
TEXT_LIST = {"type": "array", "items": {"type": "string"}}

# The LC-03 schema (research §3.4 plus unreadable_fields). Strict mode needs every
# property listed as required and no extra properties.
READING_SCHEMA = {
    "type": "object",
    "properties": {
        "readable": {"type": "boolean"},
        "unreadable_reason": NULLABLE_TEXT,
        "card_number": NULLABLE_TEXT,
        "card_number_confidence": CONFIDENCE,
        "name": NULLABLE_TEXT,
        "name_confidence": CONFIDENCE,
        "rarity_mark": NULLABLE_TEXT,
        "colors": TEXT_LIST,
        "parallel_hints": TEXT_LIST,
        "language": NULLABLE_TEXT,
        "in_sleeve_or_toploader": {"type": "boolean"},
        "unreadable_fields": TEXT_LIST,
    },
    "required": [
        "readable",
        "unreadable_reason",
        "card_number",
        "card_number_confidence",
        "name",
        "name_confidence",
        "rarity_mark",
        "colors",
        "parallel_hints",
        "language",
        "in_sleeve_or_toploader",
        "unreadable_fields",
    ],
    "additionalProperties": False,
}

READING_PROMPT = (
    "The photo should show one One Piece Card Game card. Report the card name and the "
    "card number exactly as printed (for example OP07-109). Report the language the card "
    "is printed in. If a field can't be read, return null with low confidence and list "
    "the field in unreadable_fields instead of guessing. If the photo doesn't show a "
    "readable card, set readable to false and give the reason."
)


class GrokVisionProvider:
    """xAI Grok grok-4.3: one stateless structured-output request per scan (LC-03)."""

    name = GROK
    url = "https://api.x.ai/v1/chat/completions"
    model = "grok-4.3"
    # Live reads took 8 to 16 seconds (LC-03, LC-04).
    timeout_seconds = 60

    def __init__(self, api_key):
        self.api_key = api_key

    def build_request_body(self, image):
        data_url = f"data:{image.mime_type};base64,{base64.b64encode(image.data).decode()}"
        return {
            "model": self.model,
            "store": False,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": READING_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
                        {"type": "text", "text": "Read this card."},
                    ],
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "card_reading", "strict": True, "schema": READING_SCHEMA},
            },
        }

    def read(self, image):
        request = urllib.request.Request(
            self.url,
            data=json.dumps(self.build_request_body(image)).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise ProviderError("The scan service is busy or over its limit.") from None
            raise ProviderError(f"The scan service returned HTTP {error.code}.") from None
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise ProviderError("The scan service couldn't be reached.") from None
        try:
            content = payload["choices"][0]["message"]["content"]
            reading = json.loads(content)
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("The scan service returned an unexpected response.") from None
        if not isinstance(reading, dict):
            raise ProviderError("The scan service returned an unexpected response.")
        return ScanReading.from_mapping(reading)


PROVIDER_LABELS = {DEMO: "Demo scan", GROK: "xAI Grok"}


def get_vision_provider():
    choice = getattr(settings, "VISION_PROVIDER", DEMO)
    if choice == DEMO:
        return DemoVisionProvider()
    if choice == GROK:
        key = getattr(settings, "XAI_API_KEY", "")
        # The .env.example placeholder counts as missing.
        if not key or key.startswith("your-"):
            raise ProviderNotConfigured(
                "Grok card scanning is selected (VISION_PROVIDER=grok), but XAI_API_KEY "
                "isn't set. Add your key to .env, or set VISION_PROVIDER=demo to use the "
                "demo scanner."
            )
        return GrokVisionProvider(key)
    raise ProviderNotConfigured(
        f"VISION_PROVIDER is set to {choice!r}. Use 'demo' or 'grok' in .env."
    )

import io
import json
import urllib.error
from unittest import mock

from django.test import SimpleTestCase, override_settings

from .providers import (
    DemoCatalogProvider,
    ProviderError,
    ProviderNotConfigured,
    TcgApiCatalogProvider,
    get_catalog_provider,
)

# Shaped like the LC-01 rows (docs/research/live-provider-checks.md), trimmed.
TCGAPI_RESPONSE = {
    "data": [
        {
            "id": 703552,
            "tcgplayer_id": 545907,
            "name": "Monkey.D.Luffy (109)",
            "number": "OP07-109",
            "set_name": "500 Years in the Future",
            "rarity": "SR",
            "printing": "Foil",
            "image_url": "https://product-images.tcgplayer.com/fit-in/400x400/545907.jpg",
            "market_price": 0.57,
            "market_price_as_of": "2026-12-03",
            "low_price": 0.34,
        },
        {
            "id": 703664,
            "tcgplayer_id": 545908,
            "name": "Monkey.D.Luffy (109) (Parallel)",
            "number": "OP07-109",
            "set_name": "500 Years in the Future",
            "rarity": "SR",
            "printing": "Foil",
            "image_url": "https://product-images.tcgplayer.com/fit-in/400x400/545908.jpg",
            "market_price": 15.36,
            "market_price_as_of": "2026-12-03",
        },
        {
            "id": 747759,
            "tcgplayer_id": 579983,
            "name": "Monkey.D.Luffy (CS 2024 Event Pack)",
            "number": "OP07-109",
            "set_name": "One Piece Promotion Cards",
            "rarity": "SR",
            "printing": "Foil",
            "image_url": "https://product-images.tcgplayer.com/fit-in/400x400/579983.jpg",
            "market_price": None,
            "market_price_as_of": None,
            "low_price": 30000.0,
        },
    ],
    "meta": {"total": 3, "per_page": 50, "has_more": False},
}


def fake_response(payload):
    return io.BytesIO(json.dumps(payload).encode())


@mock.patch("catalog.providers.urllib.request.urlopen")
class TcgApiClientTests(SimpleTestCase):
    def test_maps_rows_including_name_suffixes_and_null_prices(self, urlopen):
        urlopen.return_value = fake_response(TCGAPI_RESPONSE)

        cards = TcgApiCatalogProvider("test-key").search(" OP07-109 ")

        request = urlopen.call_args.args[0]
        self.assertTrue(request.full_url.startswith("https://api.tcgapi.dev/v1/search?"))
        self.assertIn("q=OP07-109", request.full_url)
        self.assertIn("game=one-piece-card-game", request.full_url)
        self.assertEqual(request.get_header("X-api-key"), "test-key")

        self.assertEqual(
            [card.name for card in cards],
            [
                "Monkey.D.Luffy (109)",
                "Monkey.D.Luffy (109) (Parallel)",
                "Monkey.D.Luffy (CS 2024 Event Pack)",
            ],
        )
        regular, parallel, promo = cards
        self.assertEqual(regular.provider, "tcgapi")
        self.assertEqual((regular.provider_id, regular.tcgplayer_id), ("703552", "545907"))
        self.assertEqual(regular.number, "OP07-109")
        self.assertEqual(regular.set_name, "500 Years in the Future")
        self.assertEqual((regular.rarity, regular.finish), ("SR", "Foil"))
        self.assertEqual((regular.market_price, regular.market_price_as_of), ("0.57", "2026-12-03"))
        self.assertFalse(regular.is_demo)
        # Live images stay behind a placeholder until PRD open decision 2 is settled.
        self.assertIsNone(regular.display_image)
        self.assertEqual(parallel.market_price, "15.36")
        # A null market_price stays null; low_price ($30,000 here) is never used.
        self.assertIsNone(promo.market_price)
        self.assertIsNone(promo.market_price_as_of)

    def test_empty_query_makes_no_request(self, urlopen):
        self.assertEqual(TcgApiCatalogProvider("test-key").search("   "), [])
        urlopen.assert_not_called()

    def test_quota_and_network_errors_become_provider_errors(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError("url", 429, "Too Many", {}, None)
        with self.assertRaisesRegex(ProviderError, "daily request limit"):
            TcgApiCatalogProvider("test-key").search("OP07-109")
        urlopen.side_effect = urllib.error.URLError("down")
        with self.assertRaisesRegex(ProviderError, "couldn't be reached"):
            TcgApiCatalogProvider("test-key").search("OP07-109")


class ProviderChoiceTests(SimpleTestCase):
    @override_settings(CATALOG_PROVIDER="demo", TCGAPI_KEY="")
    def test_demo_is_chosen_explicitly(self):
        self.assertIsInstance(get_catalog_provider(), DemoCatalogProvider)

    @override_settings(CATALOG_PROVIDER="tcgapi", TCGAPI_KEY="real-looking-key")
    def test_tcgapi_with_a_key(self):
        self.assertIsInstance(get_catalog_provider(), TcgApiCatalogProvider)

    def test_missing_placeholder_or_unknown_settings_never_fall_back_to_demo(self):
        for provider, key in [("tcgapi", ""), ("tcgapi", "your-tcgapi-key-here"), ("other", "k")]:
            with self.subTest(provider=provider, key=key):
                with override_settings(CATALOG_PROVIDER=provider, TCGAPI_KEY=key):
                    with self.assertRaises(ProviderNotConfigured):
                        get_catalog_provider()


class DemoCatalogTests(SimpleTestCase):
    def test_demo_cards_are_flagged_demo_and_use_bundled_mock_images(self):
        cards = DemoCatalogProvider().search("OP99")
        self.assertTrue(cards)
        for card in cards:
            self.assertTrue(card.is_demo)
            self.assertTrue(card.display_image.startswith("/static/catalog/demo/"))

import base64
import datetime
import io
import json
import os
import urllib.error
from decimal import Decimal
from unittest import mock

from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from config.settings import env_bool

from . import demo_scans
from .images import live_thumbnail_url
from .links import tcgplayer_product_url
from .models import CardVariant
from .pricing import (
    DemoPricingProvider,
    FailingPricingProvider,
    PriceQuote,
    TcgApiPricingProvider,
    get_pricing_provider,
    parse_as_of,
    parse_price,
)
from .providers import (
    USER_AGENT,
    DemoCatalogProvider,
    ProviderError,
    ProviderNotConfigured,
    ProviderRejected,
    TcgApiCatalogProvider,
    get_catalog_provider,
)
from .uploads import ScanImage, inspect_image
from .vision import (
    DemoVisionProvider,
    GrokVisionProvider,
    UnrecognizedDemoImage,
    extract_card_codes,
    get_vision_provider,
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


class TcgplayerProductUrlTests(SimpleTestCase):
    """LC-06: a link to the exact printing's product page, never for demo cards."""

    def test_a_live_printing_links_to_its_exact_product_page(self):
        self.assertEqual(
            tcgplayer_product_url(False, "564551"), "https://www.tcgplayer.com/product/564551"
        )
        self.assertEqual(
            tcgplayer_product_url(False, 545908), "https://www.tcgplayer.com/product/545908"
        )

    def test_demo_cards_and_missing_or_malformed_ids_get_no_link(self):
        self.assertIsNone(tcgplayer_product_url(True, "564551"))
        malformed = ["0", "-5", "12a", "1.5", " 564551", "564551/../x", "５６４", "1" * 13]
        for bad in [None, "", *malformed]:
            with self.subTest(tcgplayer_id=bad):
                self.assertIsNone(tcgplayer_product_url(False, bad))


TR_IMAGE = "https://product-images.tcgplayer.com/fit-in/400x400/564551.jpg"


class LiveThumbnailUrlTests(SimpleTestCase):
    """LC-07: a live printing's own image URL, only with LIVE_CARD_THUMBNAILS on."""

    @override_settings(LIVE_CARD_THUMBNAILS=True)
    def test_any_https_image_url_is_used_unchanged_when_thumbnails_are_on(self):
        self.assertEqual(live_thumbnail_url(False, TR_IMAGE), TR_IMAGE)
        # A host other than today's, such as the one in TCG API's docs, still works.
        other = "https://tcgplayer-cdn.tcgplayer.com/product/999999_in_1000x1000.jpg?v=2"
        self.assertEqual(live_thumbnail_url(False, other), other)

    @override_settings(LIVE_CARD_THUMBNAILS=False)
    def test_thumbnails_off_gives_no_url(self):
        self.assertIsNone(live_thumbnail_url(False, TR_IMAGE))

    def test_a_missing_setting_means_thumbnails_are_off(self):
        with self.settings():
            del django_settings.LIVE_CARD_THUMBNAILS
            self.assertIsNone(live_thumbnail_url(False, TR_IMAGE))

    def test_the_setting_is_off_unless_the_environment_turns_it_on(self):
        with mock.patch.dict(os.environ, clear=True):
            self.assertFalse(env_bool("LIVE_CARD_THUMBNAILS", False))
        with mock.patch.dict(os.environ, {"LIVE_CARD_THUMBNAILS": "True"}):
            self.assertTrue(env_bool("LIVE_CARD_THUMBNAILS", False))

    @override_settings(LIVE_CARD_THUMBNAILS=True)
    def test_demo_cards_and_unusable_urls_get_no_thumbnail(self):
        self.assertIsNone(live_thumbnail_url(True, TR_IMAGE))
        unusable = [
            None,
            "",
            "564551.jpg",
            "//product-images.tcgplayer.com/564551.jpg",
            "http://product-images.tcgplayer.com/564551.jpg",
            "javascript:alert(1)",
            "data:image/png;base64,AAAA",
            "https://",
            "https://user:pass@example.com/a.jpg",
            "https://example.com:notaport/a.jpg",
            " https://example.com/a.jpg",
            "https://example.com/a b.jpg",
            "https://example.com/a.jpg\n",
            "https://example.com/" + "a" * 500,
            123,
        ]
        for bad in unusable:
            with self.subTest(image_url=bad):
                self.assertIsNone(live_thumbnail_url(False, bad))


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
        with self.assertRaisesRegex(ProviderError, "daily request limit") as raised:
            TcgApiCatalogProvider("test-key").search("OP07-109")
        # The 429 behaviour is unchanged: worth trying again later.
        self.assertNotIsInstance(raised.exception, ProviderRejected)
        self.assertTrue(raised.exception.retryable)
        urlopen.side_effect = urllib.error.URLError("down")
        with self.assertRaisesRegex(ProviderError, "couldn't be reached"):
            TcgApiCatalogProvider("test-key").search("OP07-109")


SECRET_KEY_VALUE = "tcgapi-secret-for-tests"

# The body Cloudflare returned in LC-05 (shortened), with a made-up ray ID.
CLOUDFLARE_1010 = {
    "title": "Error 1010: Access denied",
    "status": 403,
    "detail": "The site owner has blocked access based on your browser's signature.",
    "error_code": 1010,
    "error_name": "browser_signature_banned",
    "ray_id": "0123abcd4567ef89",
    "retryable": False,
}


def refused(code, payload=None):
    body = io.BytesIO(json.dumps(payload).encode()) if payload is not None else io.BytesIO()
    return urllib.error.HTTPError("url", code, "Refused", {}, body)


def assert_key_only_in_x_api_key(test, request):
    """The key is sent once, in X-API-Key, and nowhere else in the request."""
    test.assertEqual(request.get_header("X-api-key"), SECRET_KEY_VALUE)
    test.assertNotIn(SECRET_KEY_VALUE, request.full_url)
    for name, value in request.header_items():
        if name.lower() != "x-api-key":
            test.assertNotIn(SECRET_KEY_VALUE, value, name)
    # An explicit, app-identifying User-Agent; never urllib's default, which
    # Cloudflare blocks (LC-05).
    test.assertEqual(request.get_header("User-agent"), USER_AGENT)
    test.assertNotIn("Python-urllib", request.get_header("User-agent"))


@mock.patch("catalog.providers.urllib.request.urlopen")
class TcgApiRequestHeaderTests(SimpleTestCase):
    def test_catalog_search_sends_the_user_agent_and_the_key_only_in_x_api_key(self, urlopen):
        urlopen.return_value = fake_response(TCGAPI_RESPONSE)
        TcgApiCatalogProvider(SECRET_KEY_VALUE).search("OP07-109")
        assert_key_only_in_x_api_key(self, urlopen.call_args.args[0])

    def test_pricing_refresh_sends_the_user_agent_and_the_key_only_in_x_api_key(self, urlopen):
        urlopen.return_value = fake_response(TCGAPI_RESPONSE)
        TcgApiPricingProvider(SECRET_KEY_VALUE).ungraded_price(unsaved_variant())
        assert_key_only_in_x_api_key(self, urlopen.call_args.args[0])


@mock.patch("catalog.providers.urllib.request.urlopen")
class TcgApiRefusalTests(SimpleTestCase):
    def test_a_cloudflare_403_is_not_retryable_and_names_its_error_code(self, urlopen):
        for search in (
            lambda: TcgApiCatalogProvider(SECRET_KEY_VALUE).search("OP07-109"),
            lambda: TcgApiPricingProvider(SECRET_KEY_VALUE).ungraded_price(unsaved_variant()),
        ):
            urlopen.side_effect = refused(403, CLOUDFLARE_1010)
            with self.assertLogs("catalog.providers", "WARNING") as logs:
                with self.assertRaises(ProviderRejected) as raised:
                    search()
            message = str(raised.exception)
            self.assertIn("HTTP 403, Cloudflare error 1010", message)
            self.assertIn("Trying again won't help", message)
            self.assertFalse(raised.exception.retryable)
            logged = "\n".join(logs.output)
            self.assertIn("HTTP 403, Cloudflare error 1010, ray 0123abcd4567ef89", logged)
            # Neither the key nor the raw response body reaches the logs or the message.
            for text in (logged, message):
                self.assertNotIn(SECRET_KEY_VALUE, text)
                self.assertNotIn("Access denied", text)
                self.assertNotIn("browser_signature_banned", text)

    def test_a_401_points_at_the_key_setting(self, urlopen):
        urlopen.side_effect = refused(401, {"error": "Invalid API key"})
        with self.assertLogs("catalog.providers", "WARNING") as logs:
            with self.assertRaisesRegex(ProviderRejected, "HTTP 401.*TCGAPI_KEY"):
                TcgApiCatalogProvider(SECRET_KEY_VALUE).search("OP07-109")
        self.assertIn("HTTP 401, Cloudflare error none, ray none", logs.output[0])
        self.assertNotIn("Invalid API key", logs.output[0])

    def test_an_unreadable_or_odd_error_body_logs_only_validated_values(self, urlopen):
        odd = {"error_code": "1010; rm -rf", "ray_id": "<script>"}
        for failure in (refused(403), refused(403, odd)):
            urlopen.side_effect = failure
            with self.assertLogs("catalog.providers", "WARNING") as logs:
                with self.assertRaisesRegex(ProviderRejected, r"HTTP 403\)"):
                    TcgApiCatalogProvider(SECRET_KEY_VALUE).search("OP07-109")
            self.assertIn("Cloudflare error none, ray none", logs.output[0])
            self.assertNotIn("script", logs.output[0])


@override_settings(CATALOG_PROVIDER="tcgapi", TCGAPI_KEY=SECRET_KEY_VALUE)
@mock.patch("catalog.providers.urllib.request.urlopen")
class TcgApiErrorPageTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="robin", password="x")
        self.client.force_login(user)

    def search_page(self):
        return self.client.get(reverse("collection:search"), {"q": "OP07-109"})

    def test_a_refused_search_doesnt_say_try_again_later(self, urlopen):
        urlopen.side_effect = refused(403, CLOUDFLARE_1010)
        with self.assertLogs("catalog.providers", "WARNING"):
            response = self.search_page()
        self.assertContains(
            response, "TCG API refused the request (HTTP 403, Cloudflare error 1010)"
        )
        self.assertNotContains(response, "Try again later")
        self.assertNotContains(response, SECRET_KEY_VALUE)

    def test_the_daily_limit_still_says_try_again_later(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError("url", 429, "Too Many", {}, None)
        response = self.search_page()
        self.assertContains(response, "daily request limit has been reached. Try again later.")


def unsaved_variant(**overrides):
    fields = {
        "provider": "tcgapi",
        "provider_id": "703664",
        "name": "Monkey.D.Luffy (109) (Parallel)",
        "number": "OP07-109",
        "is_demo": False,
    }
    fields.update(overrides)
    return CardVariant(**fields)


DEMO_VARIANT = {"provider": "demo", "provider_id": "demo-op99-001", "is_demo": True}


@mock.patch("catalog.providers.urllib.request.urlopen")
class TcgApiPricingTests(SimpleTestCase):
    def test_reads_market_price_for_the_exact_printing_and_never_low_price(self, urlopen):
        urlopen.side_effect = lambda *args, **kwargs: fake_response(TCGAPI_RESPONSE)
        provider = TcgApiPricingProvider("test-key")

        self.assertEqual(
            provider.ungraded_price(unsaved_variant()),
            PriceQuote("15.36", "2026-12-03", "tcgapi", False),
        )
        self.assertIn("q=OP07-109", urlopen.call_args.args[0].full_url)
        # Null market_price stays null, even with a $30,000 low_price on the row.
        self.assertEqual(
            provider.ungraded_price(unsaved_variant(provider_id="747759")),
            PriceQuote(None, None, "tcgapi", False),
        )
        # A printing missing from the results is a successful answer with no price.
        self.assertEqual(
            provider.ungraded_price(unsaved_variant(provider_id="999999")),
            PriceQuote(None, None, "tcgapi", False),
        )

    def test_quota_and_network_errors_become_provider_errors(self, urlopen):
        for failure in [
            urllib.error.HTTPError("url", 429, "Too Many", {}, None),
            urllib.error.HTTPError("url", 500, "Server Error", {}, None),
            urllib.error.URLError("down"),
        ]:
            with self.subTest(failure=failure):
                urlopen.side_effect = failure
                with self.assertRaises(ProviderError):
                    TcgApiPricingProvider("test-key").ungraded_price(unsaved_variant())

    def test_the_failing_stub_and_demo_pricing_never_make_a_network_call(self, urlopen):
        with self.assertRaisesRegex(ProviderError, "simulated failure"):
            FailingPricingProvider().ungraded_price(unsaved_variant(**DEMO_VARIANT))
        self.assertEqual(
            DemoPricingProvider().ungraded_price(unsaved_variant(**DEMO_VARIANT)),
            PriceQuote("1.25", "2026-12-01", "demo", True),
        )
        # Demo pricing never prices a live card.
        with self.assertRaises(ProviderError):
            DemoPricingProvider().ungraded_price(unsaved_variant())
        urlopen.assert_not_called()


class PricingProviderChoiceTests(SimpleTestCase):
    def test_demo_cards_use_demo_pricing_unless_the_failing_stub_is_selected(self):
        demo = unsaved_variant(**DEMO_VARIANT)
        for choice in ["demo", "tcgapi"]:
            with (
                self.subTest(choice=choice),
                override_settings(PRICING_PROVIDER=choice, TCGAPI_KEY=""),
            ):
                self.assertIsInstance(get_pricing_provider(demo), DemoPricingProvider)
        with override_settings(PRICING_PROVIDER="failing", TCGAPI_KEY=""):
            self.assertIsInstance(get_pricing_provider(demo), FailingPricingProvider)
            self.assertIsInstance(get_pricing_provider(unsaved_variant()), FailingPricingProvider)

    @override_settings(PRICING_PROVIDER="tcgapi", TCGAPI_KEY="real-looking-key")
    def test_live_cards_use_tcg_api_with_a_key(self):
        self.assertIsInstance(get_pricing_provider(unsaved_variant()), TcgApiPricingProvider)

    def test_live_cards_never_fall_back_to_demo_prices(self):
        for choice, key in [
            ("tcgapi", ""),
            ("tcgapi", "your-tcgapi-key-here"),
            ("demo", "real-looking-key"),
            ("other", "real-looking-key"),
        ]:
            with self.subTest(choice=choice, key=key):
                with override_settings(PRICING_PROVIDER=choice, TCGAPI_KEY=key):
                    with self.assertRaises(ProviderNotConfigured):
                        get_pricing_provider(unsaved_variant())


class PriceParsingTests(SimpleTestCase):
    def test_prices_and_dates_are_parsed_safely(self):
        self.assertEqual(parse_price("0.57"), Decimal("0.57"))
        self.assertEqual(parse_price(15.355), Decimal("15.36"))
        for bad in [None, "", "abc", "-1", "NaN", "Infinity"]:
            with self.subTest(price=bad):
                self.assertIsNone(parse_price(bad))
        self.assertEqual(parse_as_of("2026-12-03"), datetime.date(2026, 12, 3))
        self.assertEqual(parse_as_of("2026-12-03T10:00:00Z"), datetime.date(2026, 12, 3))
        for bad in [None, "", "not a date", "2026-13-45"]:
            with self.subTest(as_of=bad):
                self.assertIsNone(parse_as_of(bad))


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


class CardCodeExtractionTests(SimpleTestCase):
    """The scan searches only the card codes pulled from the reading (LC-04, LC-04a)."""

    def test_pulls_card_codes_out_of_what_the_scan_read(self):
        cases = [
            # Exactly one code, even with extra text around it (LC-04: P-02 and P-04).
            ("OP05-119 R2", ["OP05-119"]),
            ("OP01-016 R 1", ["OP01-016"]),
            ("OP07-109", ["OP07-109"]),
            # Other real prefixes, and lower case.
            ("st10-004", ["ST10-004"]),
            ("EB01-001", ["EB01-001"]),
            ("PRB01-001", ["PRB01-001"]),
            ("P-001", ["P-001"]),
            # Two different codes: both, in the order read, so the collector can choose.
            ("OP99-002 / ST99-001", ["OP99-002", "ST99-001"]),
            # The same code twice counts once.
            ("OP99-001 OP99-001", ["OP99-001"]),
            # No code at all.
            ("SR", []),
            ("", []),
            (None, []),
            # Near misses are not codes.
            ("OP05-1190", []),
            ("XOP05-119", []),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(extract_card_codes(text), expected)


# The LC-03 reading (P-01), as Grok's message content: a JSON string.
GROK_READING = {
    "readable": True,
    "unreadable_reason": None,
    "card_number": "OP07-109",
    "card_number_confidence": "high",
    "name": "Monkey.D.Luffy",
    "name_confidence": "high",
    "rarity_mark": None,
    "colors": ["Red"],
    "parallel_hints": [],
    "language": "English",
    "in_sleeve_or_toploader": False,
    "unreadable_fields": [],
}
PHOTO = ScanImage(data=b"\x89PNG\r\n\x1a\nnot-really-pixels", mime_type="image/png")


def grok_response(content):
    return fake_response({"choices": [{"message": {"role": "assistant", "content": content}}]})


@mock.patch("catalog.vision.urllib.request.urlopen")
class GrokClientTests(SimpleTestCase):
    def test_maps_a_structured_reading(self, urlopen):
        urlopen.return_value = grok_response(json.dumps(GROK_READING))

        reading = GrokVisionProvider("test-key").read(PHOTO)

        self.assertTrue(reading.readable)
        self.assertEqual(reading.card_number, "OP07-109")
        self.assertEqual(reading.codes, ["OP07-109"])
        self.assertEqual(reading.name, "Monkey.D.Luffy")
        self.assertEqual(reading.colors, ("Red",))
        self.assertIsNone(reading.rarity_mark)
        self.assertTrue(reading.is_english)
        self.assertFalse(reading.is_demo)

    def test_sends_one_stateless_structured_request_with_the_photo_inline(self, urlopen):
        urlopen.return_value = grok_response(json.dumps(GROK_READING))

        GrokVisionProvider("test-key").read(PHOTO)

        urlopen.assert_called_once()
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.x.ai/v1/chat/completions")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        body = json.loads(request.data)
        self.assertEqual(body["model"], "grok-4.3")
        self.assertIs(body["store"], False)
        self.assertEqual(body["response_format"]["type"], "json_schema")
        self.assertIs(body["response_format"]["json_schema"]["strict"], True)
        schema = body["response_format"]["json_schema"]["schema"]
        self.assertEqual(set(schema["required"]), set(GROK_READING))
        image_part = body["messages"][1]["content"][0]["image_url"]
        expected_url = "data:image/png;base64," + base64.b64encode(PHOTO.data).decode()
        self.assertEqual(image_part["url"], expected_url)

    def test_a_non_english_reading_is_flagged(self, urlopen):
        urlopen.return_value = grok_response(
            json.dumps(GROK_READING | {"card_number": "OP05-119 R2", "language": "Japanese"})
        )
        reading = GrokVisionProvider("test-key").read(PHOTO)
        self.assertEqual(reading.codes, ["OP05-119"])
        self.assertFalse(reading.is_english)

    def test_an_unreadable_photo_gives_no_codes(self, urlopen):
        urlopen.return_value = grok_response(
            json.dumps(GROK_READING | {"readable": False, "unreadable_reason": "Too blurry"})
        )
        reading = GrokVisionProvider("test-key").read(PHOTO)
        self.assertFalse(reading.readable)
        self.assertEqual(reading.codes, [])
        self.assertEqual(reading.unreadable_reason, "Too blurry")

    def test_http_network_and_malformed_responses_become_provider_errors(self, urlopen):
        failures = [
            urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None),
            urllib.error.HTTPError("u", 500, "Server Error", {}, None),
            urllib.error.URLError("down"),
            TimeoutError(),
        ]
        for failure in failures:
            with self.subTest(failure=repr(failure)):
                urlopen.side_effect = failure
                with self.assertRaises(ProviderError):
                    GrokVisionProvider("test-key").read(PHOTO)
        urlopen.side_effect = None
        for payload in [{"choices": []}, {"oops": 1}]:
            with self.subTest(payload=payload):
                urlopen.return_value = fake_response(payload)
                with self.assertRaises(ProviderError):
                    GrokVisionProvider("test-key").read(PHOTO)
        for content in ["not json", "[1, 2]"]:
            with self.subTest(content=content):
                urlopen.return_value = grok_response(content)
                with self.assertRaises(ProviderError):
                    GrokVisionProvider("test-key").read(PHOTO)


class VisionProviderChoiceTests(SimpleTestCase):
    @override_settings(VISION_PROVIDER="demo")
    def test_demo_is_chosen_explicitly(self):
        self.assertIsInstance(get_vision_provider(), DemoVisionProvider)

    @override_settings(VISION_PROVIDER="grok", XAI_API_KEY="xai-real-looking-key")
    def test_grok_with_a_key(self):
        self.assertIsInstance(get_vision_provider(), GrokVisionProvider)

    def test_missing_placeholder_or_unknown_settings_never_fall_back_to_demo(self):
        for settings in [
            {"VISION_PROVIDER": "grok", "XAI_API_KEY": ""},
            {"VISION_PROVIDER": "grok", "XAI_API_KEY": "your-xai-api-key-here"},
            {"VISION_PROVIDER": "claude", "XAI_API_KEY": "xai-key"},
        ]:
            with self.subTest(**settings), override_settings(**settings):
                with self.assertRaises(ProviderNotConfigured):
                    get_vision_provider()


class DemoVisionTests(SimpleTestCase):
    def test_every_bundled_sample_is_a_valid_image_with_a_demo_reading(self):
        provider = DemoVisionProvider()
        for sample in demo_scans.SAMPLES:
            with self.subTest(sample=sample["key"]):
                image = inspect_image(demo_scans.sample_bytes(sample))
                self.assertEqual(image.mime_type, "image/png")
                reading = provider.read(image)
                self.assertTrue(reading.is_demo)

    def test_the_samples_cover_each_scan_route(self):
        provider = DemoVisionProvider()
        readings = {
            sample["key"]: provider.read(inspect_image(demo_scans.sample_bytes(sample)))
            for sample in demo_scans.SAMPLES
        }
        self.assertEqual(readings["op99-001-regular"].codes, ["OP99-001"])
        self.assertEqual(readings["op99-001-parallel"].codes, ["OP99-001"])
        self.assertEqual(readings["two-codes"].codes, ["OP99-002", "ST99-001"])
        self.assertEqual(readings["glare"].codes, [])
        self.assertEqual(readings["non-english"].codes, ["OP99-003"])
        self.assertFalse(readings["non-english"].is_english)

    def test_an_image_outside_the_sample_set_is_not_recognized(self):
        with self.assertRaises(UnrecognizedDemoImage):
            DemoVisionProvider().read(PHOTO)


class TestRunUsesDemoProvidersTests(SimpleTestCase):
    """A local .env in live mode must not reach automated tests (config/settings.py)."""

    def test_the_test_run_ignores_the_local_env_providers_and_keys(self):
        settings = django_settings
        self.assertTrue(settings.TESTING)
        self.assertEqual(
            (settings.CATALOG_PROVIDER, settings.PRICING_PROVIDER, settings.VISION_PROVIDER),
            ("demo", "demo", "demo"),
        )
        self.assertEqual((settings.TCGAPI_KEY, settings.XAI_API_KEY), ("", ""))
        self.assertFalse(settings.LIVE_CARD_THUMBNAILS)

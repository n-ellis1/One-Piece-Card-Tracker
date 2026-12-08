import base64
import datetime
import io
import logging
import re
import struct
import time
import urllib.error
import urllib.parse
import zlib
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from PIL import Image

from catalog import demo_scans
from catalog import tests as catalog_tests
from catalog.models import CardVariant, PriceEstimate
from catalog.pricing import PriceQuote
from catalog.providers import ProviderError, ProviderRejected
from catalog.uploads import MAX_SCAN_BYTES
from catalog.vision import ScanReading

from .availability import free_copies
from .forms import ScanUploadForm
from .grades import UNGRADED
from .models import CollectionEntry
from .selection import SELECTION_MAX_AGE
from .views import (
    EXPIRED_MESSAGE,
    INVALID_MESSAGE,
    NO_CODE_MESSAGE,
    SCAN_EXPIRED_MESSAGE,
    SCAN_INVALID_MESSAGE,
)

User = get_user_model()


class MyCollectionAccessTests(TestCase):
    def test_signed_out_visitor_is_redirected_to_sign_in(self):
        response = self.client.get(reverse("collection:index"))
        self.assertRedirects(response, "/accounts/login/?next=/collection/")


class MyCollectionPageTests(TestCase):
    def test_signed_in_user_sees_empty_collection_and_sign_out_form(self):
        user = User.objects.create_user(username="robin", password="x")
        self.client.force_login(user)

        response = self.client.get(reverse("collection:index"))

        self.assertContains(response, "<h1>My Collection</h1>", html=True)
        self.assertContains(response, "Your collection is empty")
        self.assertContains(response, "Signed in as")
        self.assertContains(response, "robin")
        # Sign-out is a CSRF-protected POST form, not a link.
        self.assertContains(response, f'action="{reverse("accounts:logout")}"')
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_site_root_goes_to_my_collection(self):
        self.assertRedirects(
            self.client.get("/"),
            reverse("collection:index"),
            target_status_code=302,
        )


def message_texts(response):
    return [str(message) for message in response.context["messages"]]


def select_token(client, query, name):
    """Search the catalog as the signed-in collector and return the Select token for `name`."""
    response = client.get(reverse("collection:search"), {"q": query})
    for result in response.context["results"]:
        if result["card"].name == name:
            return result["token"]
    raise AssertionError(f"{name!r} not in the results for {query!r}")


@override_settings(CATALOG_PROVIDER="demo")
class ConfirmAddsCopiesTests(TestCase):
    """TDD behavior 1: same printing and grade raises quantity; a new grade is a new entry."""

    def test_confirm_raises_quantity_for_same_grade_and_splits_by_grade(self):
        user = User.objects.create_user(username="nami", password="x")
        self.client.force_login(user)
        token = select_token(self.client, "OP99-001", "Captain Redbeard")

        def confirm(company, grade):
            return self.client.post(
                reverse("collection:confirm"),
                {"t": token, "q": "OP99-001", "grading_company": company, "grade": grade},
            )

        def holdings():
            return sorted(
                (e.variant.name, e.grading_company, e.grade, e.quantity)
                for e in CollectionEntry.objects.filter(owner=user)
            )

        # First confirm: a new Ungraded entry with one copy.
        self.assertRedirects(confirm(UNGRADED, ""), reverse("collection:index"))
        self.assertEqual(holdings(), [("Captain Redbeard", UNGRADED, "", 1)])

        # Same printing and grade again: the same entry goes to 2, no duplicate.
        confirm(UNGRADED, "")
        self.assertEqual(holdings(), [("Captain Redbeard", UNGRADED, "", 2)])

        # Same printing as PSA 10: a separate entry; the Ungraded one is untouched.
        confirm("PSA", "10")
        self.assertEqual(
            holdings(),
            [("Captain Redbeard", "PSA", "10", 1), ("Captain Redbeard", UNGRADED, "", 2)],
        )

        # The printing itself is saved once, as a demo variant.
        variant = CardVariant.objects.get()
        self.assertEqual((variant.provider_id, variant.is_demo), ("demo-op99-001", True))


@override_settings(CATALOG_PROVIDER="demo")
class GradeValidationTests(TestCase):
    """TDD behavior 2: Ungraded has no grade; graded copies need 1 to 10 in half steps."""

    ACCEPTED = [
        (UNGRADED, ""),
        ("PSA", "1"),
        ("PSA", "10"),
        ("BGS", "9.5"),
        ("CGC", "8"),
        ("OTHER", "7.5"),
    ]
    REJECTED = [
        (UNGRADED, "9"),  # Ungraded can't carry a grade
        ("PSA", ""),  # a grading company needs a grade
        ("BGS", ""),
        ("PSA", "0.5"),  # below 1
        ("PSA", "10.5"),  # above 10
        ("CGC", "9.25"),  # not a half step
        ("PSA", "abc"),
        ("XYZ", "9"),  # not a known company
    ]

    def setUp(self):
        self.user = User.objects.create_user(username="usopp", password="x")
        self.client.force_login(self.user)
        self.token = select_token(self.client, "OP99-002", "Navigator Mira")

    def confirm(self, company, grade):
        return self.client.post(
            reverse("collection:confirm"),
            {"t": self.token, "q": "OP99-002", "grading_company": company, "grade": grade},
        )

    def test_valid_grades_are_saved_and_invalid_ones_are_refused_without_writing(self):
        for company, grade in self.ACCEPTED:
            with self.subTest("accepted", company=company, grade=grade):
                self.assertRedirects(self.confirm(company, grade), reverse("collection:index"))
                self.assertTrue(
                    CollectionEntry.objects.filter(
                        owner=self.user, grading_company=company, grade=grade
                    ).exists()
                )

        for company, grade in self.REJECTED:
            with self.subTest("rejected", company=company, grade=grade):
                before = CollectionEntry.objects.count()
                response = self.confirm(company, grade)
                self.assertEqual(CollectionEntry.objects.count(), before, "nothing is written")
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Error:")


class EntryUniquenessTests(TestCase):
    """TDD behavior 3: the database itself allows one entry per owner, printing and grade,
    including Ungraded (stored as an explicit value, so NULLs can't slip past the rule)."""

    def test_database_refuses_a_second_ungraded_entry_for_the_same_owner_and_printing(self):
        owner = User.objects.create_user(username="franky", password="x")
        variant = CardVariant.objects.create(
            provider="demo",
            provider_id="demo-op99-001",
            name="Captain Redbeard",
            number="OP99-001",
            is_demo=True,
            provider_fetched_at=timezone.now(),
        )
        CollectionEntry.objects.create(
            owner=owner, variant=variant, grading_company=UNGRADED, grade="", quantity=1
        )

        # A graded entry of the same printing is a different entry, and is allowed.
        CollectionEntry.objects.create(
            owner=owner, variant=variant, grading_company="PSA", grade="10", quantity=1
        )

        # A second Ungraded entry for the same owner and printing is refused.
        with self.assertRaises(IntegrityError), transaction.atomic():
            CollectionEntry.objects.create(
                owner=owner, variant=variant, grading_company=UNGRADED, grade="", quantity=1
            )
        self.assertEqual(
            CollectionEntry.objects.filter(owner=owner, grading_company=UNGRADED).count(), 1
        )


def make_variant(**overrides):
    fields = {
        "provider": "demo",
        "provider_id": "demo-op99-001",
        "name": "Captain Redbeard",
        "number": "OP99-001",
        "is_demo": True,
        "provider_fetched_at": timezone.now(),
    }
    fields.update(overrides)
    return CardVariant.objects.create(**fields)


class EntryDatabaseRuleTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="jinbe", password="x")
        self.variant = make_variant()

    def create(self, **fields):
        return CollectionEntry.objects.create(owner=self.owner, variant=self.variant, **fields)

    def test_database_refuses_a_grade_that_does_not_match_the_company(self):
        for company, grade in [(UNGRADED, "9"), ("PSA", "")]:
            with self.subTest(company=company, grade=grade):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    self.create(grading_company=company, grade=grade, quantity=1)
        self.assertFalse(CollectionEntry.objects.exists())

    def test_database_refuses_a_negative_quantity(self):
        entry = self.create(grading_company=UNGRADED, grade="", quantity=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CollectionEntry.objects.filter(pk=entry.pk).update(quantity=-1)
        entry.refresh_from_db()
        self.assertEqual(entry.quantity, 1)

    def test_same_grade_for_two_owners_or_two_printings_is_allowed(self):
        other = User.objects.create_user(username="vivi", password="x")
        parallel = make_variant(provider_id="demo-op99-001-p", name="Captain Redbeard (Parallel)")
        self.create(grading_company=UNGRADED, grade="", quantity=1)
        CollectionEntry.objects.create(
            owner=other, variant=self.variant, grading_company=UNGRADED, grade="", quantity=1
        )
        CollectionEntry.objects.create(
            owner=self.owner, variant=parallel, grading_company=UNGRADED, grade="", quantity=1
        )
        self.assertEqual(CollectionEntry.objects.count(), 3)


class SignInRequiredTests(TestCase):
    def test_search_and_confirm_redirect_anonymous_visitors_to_sign_in(self):
        for name in ["collection:search", "collection:confirm"]:
            with self.subTest(name=name):
                url = reverse(name)
                self.assertRedirects(self.client.get(url), f"/accounts/login/?next={url}")
        url = reverse("collection:confirm")
        response = self.client.post(url, {"grading_company": UNGRADED, "grade": ""})
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        self.assertFalse(CollectionEntry.objects.exists())


@override_settings(CATALOG_PROVIDER="demo")
class ManualSearchTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user(username="chopper", password="x"))

    def names(self, query):
        response = self.client.get(reverse("collection:search"), {"q": query})
        return sorted(result["card"].name for result in response.context["results"])

    def test_search_by_number_returns_every_printing_with_that_number(self):
        expected = ["Captain Redbeard", "Captain Redbeard (Parallel)"]
        self.assertEqual(self.names("OP99-001"), expected)
        self.assertEqual(self.names("op99-001"), expected)

    def test_search_by_name_is_case_insensitive_and_partial(self):
        self.assertEqual(
            self.names("redbeard"), ["Captain Redbeard", "Captain Redbeard (Parallel)"]
        )
        self.assertEqual(self.names("Kaito"), ["Swordsman Kaito", "Swordsman Kaito (Reprint)"])

    def test_results_show_name_suffix_set_rarity_finish_image_and_demo_label(self):
        response = self.client.get(reverse("collection:search"), {"q": "OP99-001"})
        self.assertContains(response, "Captain Redbeard (Parallel)")
        self.assertContains(response, "Demo Set: Sea of Lanterns", count=2)
        self.assertContains(response, "<dd>SR</dd>", count=2, html=True)
        self.assertContains(response, "<dd>Foil</dd>", count=2, html=True)
        self.assertContains(response, "catalog/demo/op99-001-parallel.svg")
        self.assertContains(response, "Demo card")
        self.assertContains(response, "Select this printing", count=2)

    def test_no_match_says_so(self):
        response = self.client.get(reverse("collection:search"), {"q": "Nobody Atall"})
        self.assertEqual(response.context["results"], [])
        self.assertContains(response, "No printings matched")

    def test_searching_writes_nothing(self):
        self.client.get(reverse("collection:search"), {"q": "OP99-001"})
        self.assertFalse(CardVariant.objects.exists())
        self.assertFalse(CollectionEntry.objects.exists())


@override_settings(CATALOG_PROVIDER="demo")
class ConfirmStepTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="brook", password="x")
        self.client.force_login(self.user)
        self.token = select_token(self.client, "OP99-001", "Captain Redbeard")

    def open_confirm(self, **extra):
        params = {"t": self.token, "q": "OP99-001", **extra}
        return self.client.get(reverse("collection:confirm"), params)

    def post_confirm(self, company=UNGRADED, grade="", token=None):
        return self.client.post(
            reverse("collection:confirm"),
            {"t": token or self.token, "q": "OP99-001", "grading_company": company, "grade": grade},
        )

    def test_opening_confirm_changing_grade_and_cancel_or_back_write_nothing(self):
        response = self.open_confirm()
        self.assertContains(response, "Captain Redbeard")
        self.assertContains(response, "Confirming adds a new entry")
        self.assertContains(response, f'href="{reverse("collection:index")}"')  # Cancel
        self.assertContains(response, f'href="{reverse("collection:search")}?q=OP99-001"')  # Back
        self.open_confirm(grading_company="PSA", grade="10")
        self.open_confirm(grading_company="PSA", grade="")  # invalid, shown as an error
        # Cancel and Back are plain links back to these pages.
        self.client.get(reverse("collection:index"))
        self.client.get(reverse("collection:search"), {"q": "OP99-001"})
        self.assertFalse(CardVariant.objects.exists())
        self.assertFalse(CollectionEntry.objects.exists())

    def test_confirm_page_shows_what_you_own_and_what_the_quantity_will_become(self):
        self.post_confirm()
        response = self.open_confirm()
        self.assertContains(response, "Ungraded: 1 copy")
        self.assertContains(response, "You already own 1 at Ungraded")
        self.assertContains(response, "<strong>2</strong>", html=True)
        response = self.open_confirm(grading_company="PSA", grade="10")
        self.assertContains(response, "Confirming adds a new entry")
        self.assertContains(response, "PSA 10, quantity 1")

    def test_invalid_grade_on_the_confirm_page_hides_the_confirm_button(self):
        response = self.open_confirm(grading_company="PSA", grade="")
        self.assertContains(response, "Error:")
        self.assertNotContains(response, ">Confirm</button>")

    def test_confirm_shows_a_success_message(self):
        response = self.client.post(
            reverse("collection:confirm"),
            {"t": self.token, "q": "OP99-001", "grading_company": UNGRADED, "grade": ""},
            follow=True,
        )
        self.assertContains(response, "Added Captain Redbeard (Ungraded). You now have 1.")
        self.assertContains(response, "Captain Redbeard")
        self.assertContains(response, '<p class="poster-quantity">Quantity: 1</p>', html=True)

    def test_a_card_with_no_price_can_be_saved(self):
        token = select_token(self.client, "OP99-002", "Navigator Mira")
        self.assertRedirects(self.post_confirm(token=token), reverse("collection:index"))
        self.assertEqual(CollectionEntry.objects.get().variant.name, "Navigator Mira")

    def test_expired_selection_goes_back_to_search_and_writes_nothing(self):
        later = time.time() + SELECTION_MAX_AGE + 1
        with mock.patch("django.core.signing.time.time", return_value=later):
            post = self.post_confirm()
            get = self.open_confirm()
        search_url = f"{reverse('collection:search')}?q=OP99-001"
        self.assertRedirects(post, search_url, fetch_redirect_response=False)
        self.assertRedirects(get, search_url, fetch_redirect_response=False)
        response = self.client.get(search_url)
        self.assertIn(EXPIRED_MESSAGE, message_texts(response))
        self.assertFalse(CardVariant.objects.exists())
        self.assertFalse(CollectionEntry.objects.exists())

    def test_a_selection_within_its_time_limit_still_works(self):
        sooner = time.time() + SELECTION_MAX_AGE - 5
        with mock.patch("django.core.signing.time.time", return_value=sooner):
            self.assertRedirects(self.post_confirm(), reverse("collection:index"))
        self.assertEqual(CollectionEntry.objects.count(), 1)

    def test_tampered_or_missing_selection_is_refused_and_writes_nothing(self):
        for token in [self.token[:-2] + "xx", "not-a-token", ""]:
            with self.subTest(token=token[:12]):
                response = self.client.post(
                    reverse("collection:confirm"),
                    {"t": token, "grading_company": UNGRADED, "grade": ""},
                    follow=True,
                )
                self.assertIn(INVALID_MESSAGE, message_texts(response))
        self.assertFalse(CollectionEntry.objects.exists())

    def test_another_collectors_selection_is_refused_and_writes_nothing(self):
        thief = User.objects.create_user(username="buggy", password="x")
        self.client.force_login(thief)
        response = self.post_confirm()  # token was issued to brook
        search_url = f"{reverse('collection:search')}?q=OP99-001"
        self.assertRedirects(response, search_url, fetch_redirect_response=False)
        self.assertIn(INVALID_MESSAGE, message_texts(self.client.get(search_url)))
        self.assertFalse(CollectionEntry.objects.exists())


@override_settings(CATALOG_PROVIDER="demo")
class OwnerScopingTests(TestCase):
    def test_collectors_see_and_add_to_only_their_own_entries(self):
        alice = User.objects.create_user(username="alice", password="x")
        bob = User.objects.create_user(username="bob", password="x")

        self.client.force_login(alice)
        token = select_token(self.client, "OP99-001", "Captain Redbeard (Parallel)")
        for _ in range(2):
            self.client.post(
                reverse("collection:confirm"),
                {"t": token, "grading_company": UNGRADED, "grade": ""},
                follow=True,
            )

        self.client.force_login(bob)
        bob_page = self.client.get(reverse("collection:index"))
        self.assertEqual(list(bob_page.context["entries"]), [])
        self.assertNotContains(bob_page, "Redbeard")
        token = select_token(self.client, "OP99-001", "Captain Redbeard (Parallel)")
        confirm = self.client.get(reverse("collection:confirm"), {"t": token})
        self.assertContains(confirm, "You don't own this printing yet.")
        self.client.post(
            reverse("collection:confirm"), {"t": token, "grading_company": UNGRADED, "grade": ""}
        )

        self.assertEqual(CollectionEntry.objects.get(owner=alice).quantity, 2)
        self.assertEqual(CollectionEntry.objects.get(owner=bob).quantity, 1)
        self.assertEqual(CardVariant.objects.count(), 1)


class ProviderSetupMessageTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user(username="sanji", password="x"))

    def test_real_catalog_without_a_key_shows_setup_message_and_no_demo_data(self):
        for key in ["", "your-tcgapi-key-here"]:
            with (
                self.subTest(key=key),
                override_settings(CATALOG_PROVIDER="tcgapi", TCGAPI_KEY=key),
            ):
                with mock.patch("catalog.providers.urllib.request.urlopen") as urlopen:
                    response = self.client.get(reverse("collection:search"), {"q": "OP99-001"})
                    blank = self.client.get(reverse("collection:search"))
                urlopen.assert_not_called()
                for page in [response, blank]:
                    self.assertContains(page, "Catalog setup needed")
                    self.assertIn("TCGAPI_KEY isn't set", page.context["setup_error"])
                self.assertIsNone(response.context["results"])
                self.assertNotContains(response, "Captain Redbeard")

    @override_settings(CATALOG_PROVIDER="demo")
    def test_demo_catalog_shows_no_setup_message(self):
        self.assertNotContains(self.client.get(reverse("collection:search")), "setup needed")


def make_image(image_format):
    """A small, valid 48×64 image in the given Pillow format, with varied pixels."""
    image = Image.new("RGB", (48, 64))
    image.putdata(
        [((x * 5) % 256, (y * 4) % 256, (x * y) % 256) for y in range(64) for x in range(48)]
    )
    buffer = io.BytesIO()
    image.save(buffer, image_format)
    return buffer.getvalue()


def png_of_exact_size(size):
    """A valid PNG padded to exactly `size` bytes with a private ancillary chunk before IEND."""
    png = make_image("PNG")
    iend = png[-12:]
    body = b"\x00" * (size - len(png) - 12)
    padding = struct.pack(">I", len(body)) + b"paDg" + body
    padding += struct.pack(">I", zlib.crc32(b"paDg" + body))
    return png[:-12] + padding + iend


def upload(name, content, content_type):
    return ScanUploadForm(files={"photo": SimpleUploadedFile(name, content, content_type)})


UNSUPPORTED_MESSAGE = "That file isn't a supported image. Upload a JPEG, PNG or WebP photo."
DAMAGED_MESSAGE = (
    "That image couldn't be read. It may be damaged or incomplete. "
    "Upload a JPEG, PNG or WebP photo."
)
TOO_LARGE_MESSAGE = "That photo is larger than 5 MB. Upload a JPEG, PNG or WebP photo up to 5 MB."


class ScanUploadValidationTests(SimpleTestCase):
    def test_supported_images_are_identified_by_content_not_name_or_label(self):
        png, jpeg, webp = make_image("PNG"), make_image("JPEG"), make_image("WEBP")
        cases = [
            ("card.png", png, "image/png", "image/png"),
            ("card.jpeg", jpeg, "image/jpeg", "image/jpeg"),
            ("card.webp", webp, "image/webp", "image/webp"),
            # A PNG with a .jpg name and a JPEG label is still a PNG (LC-04's mislabelled file).
            ("card.jpg", png, "image/jpeg", "image/png"),
            ("photo", jpeg, "application/octet-stream", "image/jpeg"),
            ("card.png", webp, "image/png", "image/webp"),
        ]
        for name, content, label, expected in cases:
            with self.subTest(name=name, label=label):
                form = upload(name, content, label)
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["photo"].mime_type, expected)
                self.assertEqual(form.cleaned_data["photo"].data, content)

    def test_files_that_are_not_supported_images_are_refused_naming_the_formats(self):
        cases = [
            ("notes.txt", b"just some text", "text/plain"),
            # Named and labelled as images, but the content isn't one.
            ("card.png", b"%PDF-1.7 not an image", "image/png"),
            # A real, valid image, but not a supported format.
            ("card.jpg", make_image("GIF"), "image/jpeg"),
        ]
        for name, content, label in cases:
            with self.subTest(name=name):
                form = upload(name, content, label)
                self.assertFalse(form.is_valid())
                self.assertEqual(form.errors["photo"], [UNSUPPORTED_MESSAGE])

    def test_a_truncated_image_with_a_valid_signature_is_refused(self):
        cases = [("PNG", "card.png"), ("JPEG", "card.jpg"), ("WEBP", "card.webp")]
        for image_format, name in cases:
            with self.subTest(image_format=image_format):
                whole = make_image(image_format)
                # Cut through the pixel data: the signature and header are intact.
                form = upload(name, whole[: len(whole) // 2], "image/png")
                self.assertFalse(form.is_valid())
                self.assertEqual(form.errors["photo"], [DAMAGED_MESSAGE])


class ScanUploadSizeLimitTests(SimpleTestCase):
    def test_a_valid_photo_of_exactly_5_mb_is_accepted(self):
        at_limit = png_of_exact_size(MAX_SCAN_BYTES)
        self.assertEqual(len(at_limit), 5 * 1024 * 1024)
        form = upload("card.png", at_limit, "image/png")
        self.assertTrue(form.is_valid(), form.errors)

    def test_a_valid_photo_one_byte_over_5_mb_is_refused(self):
        over_limit = png_of_exact_size(MAX_SCAN_BYTES + 1)
        form = upload("card.png", over_limit, "image/png")
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["photo"], [TOO_LARGE_MESSAGE])


class FakeVision:
    """Stands in for the vision provider and returns a fixed reading. No external call."""

    name = "demo"

    def __init__(self, reading):
        self.reading = reading

    def read(self, image):
        return self.reading


class ScanRoutingTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user(username="nami", password="x"))

    def scan(self, reading):
        photo = SimpleUploadedFile("card.png", make_image("PNG"), "image/png")
        with mock.patch("collection.views.get_vision_provider", return_value=FakeVision(reading)):
            return self.client.post(reverse("collection:scan"), {"photo": photo})

    def candidate_names(self, response):
        return sorted(result["card"].name for result in response.context["results"])

    def test_one_code_lists_every_printing_with_that_number_whatever_the_hints_say(self):
        # Hints that point the wrong way, none at all, and ones that point at the parallel.
        hint_sets = [
            {"rarity_mark": "R", "colors": ("Blue",), "parallel_hints": ()},
            {"rarity_mark": None, "colors": (), "parallel_hints": ()},
            {"rarity_mark": "SR", "colors": ("Red",), "parallel_hints": ("textured foil",)},
        ]
        for hints in hint_sets:
            with self.subTest(**hints):
                reading = ScanReading(
                    readable=True,
                    card_number="OP99-001 SR",
                    name="Captain Redbeard",
                    language="English",
                    is_demo=True,
                    **hints,
                )
                response = self.scan(reading)

                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("collection:scan_results")))
                page = self.client.get(response.url)
                self.assertEqual(page.context["code"], "OP99-001")
                self.assertEqual(
                    self.candidate_names(page),
                    ["Captain Redbeard", "Captain Redbeard (Parallel)"],
                )
                self.assertNotContains(page, "more than one card number")
                # Each candidate opens the same confirm step as manual search.
                for result in page.context["results"]:
                    confirm = self.client.get(reverse("collection:confirm"), {"t": result["token"]})
                    self.assertContains(confirm, "Confirm this printing")

    def test_two_codes_ask_the_collector_to_choose_before_anything_is_searched(self):
        reading = ScanReading(
            readable=True,
            card_number="OP99-002 / ST99-001",
            language="English",
            is_demo=True,
        )
        response = self.scan(reading)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("collection:scan_results")))
        page = self.client.get(response.url)
        self.assertContains(page, "more than one card number")
        self.assertIsNone(page.context["results"])  # no code picked for the collector
        self.assertContains(page, "Search OP99-002")
        self.assertContains(page, "Search ST99-001")

        # Appended, because a data dict would replace the URL's query string (and the token).
        chosen = self.client.get(f"{response.url}&code=ST99-001")
        self.assertEqual(self.candidate_names(chosen), ["Shipwright Bram"])

    def test_no_code_or_an_unreadable_card_goes_to_manual_search(self):
        readings = [
            ScanReading(readable=True, card_number=None, is_demo=True),
            ScanReading(readable=True, card_number="SR", is_demo=True),
            # An unreadable card isn't searched, even if a code came back.
            ScanReading(readable=False, card_number="OP99-001", is_demo=True),
        ]
        for reading in readings:
            with self.subTest(readable=reading.readable, card_number=reading.card_number):
                response = self.scan(reading)

                # Don't let assertRedirects fetch the page: that would use up the message.
                self.assertRedirects(
                    response, reverse("collection:search"), fetch_redirect_response=False
                )
                page = self.client.get(response.url)
                self.assertIn(NO_CODE_MESSAGE, message_texts(page))

    def test_scanning_writes_nothing_to_the_database(self):
        self.scan(ScanReading(readable=True, card_number="OP99-001", is_demo=True))
        self.assertEqual(CardVariant.objects.count(), 0)
        self.assertEqual(CollectionEntry.objects.count(), 0)


class ScanPageTests(TestCase):
    """The scan page in demo mode, using the real demo vision provider and samples."""

    def setUp(self):
        self.user = User.objects.create_user(username="usopp", password="x")
        self.client.force_login(self.user)

    def scan_sample(self, key):
        return self.client.post(reverse("collection:scan"), {"sample": key}, follow=True)

    def test_scan_pages_require_sign_in(self):
        self.client.logout()
        for name in ["collection:scan", "collection:scan_results"]:
            with self.subTest(name=name):
                url = reverse(name)
                self.assertRedirects(self.client.get(url), f"/accounts/login/?next={url}")
        self.assertEqual(self.client.post(reverse("collection:scan")).status_code, 302)

    def test_page_names_the_formats_and_limit_and_offers_the_samples(self):
        response = self.client.get(reverse("collection:scan"))
        self.assertContains(response, "JPEG, PNG or WebP, up to 5 MB")
        self.assertContains(response, 'accept="image/jpeg,image/png,image/webp"')
        self.assertContains(response, 'enctype="multipart/form-data"')
        for sample in demo_scans.SAMPLES:
            self.assertContains(response, f'value="{sample["key"]}"')
        # The progress state is on the page, hidden until a scan is submitted.
        self.assertContains(response, "data-scan-progress hidden")
        self.assertContains(response, "Scanning your card")

    def test_regular_sample_lists_both_printings_labelled_as_a_demo_scan(self):
        response = self.scan_sample("op99-001-regular")
        names = [result["card"].name for result in response.context["results"]]
        self.assertEqual(sorted(names), ["Captain Redbeard", "Captain Redbeard (Parallel)"])
        self.assertContains(response, "Demo scan: a sample reading from a mock card")
        self.assertContains(response, "Demo card: sample data, not a real printing.")
        self.assertNotContains(response, "Only English printings are covered")

    def test_two_code_sample_asks_which_code_to_search(self):
        response = self.scan_sample("two-codes")
        self.assertContains(response, "more than one card number")
        self.assertIsNone(response.context["results"])

    def test_glare_sample_goes_to_manual_search(self):
        response = self.scan_sample("glare")
        self.assertEqual(response.resolver_match.view_name, "collection:search")
        self.assertIn(NO_CODE_MESSAGE, message_texts(response))

    def test_non_english_sample_explains_the_scope_and_labels_candidates_as_english(self):
        response = self.scan_sample("non-english")
        self.assertContains(response, "Only English printings are covered.")
        self.assertContains(response, "The scan read this card as Japanese.")
        self.assertContains(response, "Search manually for an English printing")
        self.assertContains(response, "English printings: 2 printings found for OP99-003")
        self.assertContains(response, "These are English printings,</strong> not the Japanese")
        names = sorted(result["card"].name for result in response.context["results"])
        self.assertEqual(names, ["Swordsman Kaito", "Swordsman Kaito (Reprint)"])

    def test_uploading_a_sample_file_works_like_choosing_it(self):
        sample = demo_scans.SAMPLES_BY_KEY["op99-001-parallel"]
        photo = SimpleUploadedFile("my-photo.jpg", demo_scans.sample_bytes(sample), "image/jpeg")
        response = self.client.post(reverse("collection:scan"), {"photo": photo}, follow=True)
        self.assertEqual(len(response.context["results"]), 2)

    def test_an_image_outside_the_demo_set_suggests_a_sample_or_manual_search(self):
        photo = SimpleUploadedFile("card.png", make_image("PNG"), "image/png")
        response = self.client.post(reverse("collection:scan"), {"photo": photo})
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Demo mode only recognizes the sample cards on this page. Try a sample, or use "
            "manual search to find your card.",
        )
        self.assertContains(response, "Use manual search")

    def test_a_bad_upload_shows_its_message_and_never_calls_the_vision_provider(self):
        whole = make_image("PNG")
        cases = [
            (SimpleUploadedFile("notes.txt", b"hello", "text/plain"), UNSUPPORTED_MESSAGE),
            (
                SimpleUploadedFile("card.png", whole[: len(whole) // 2], "image/png"),
                DAMAGED_MESSAGE,
            ),
        ]
        for photo, message in cases:
            with self.subTest(message=message):
                with mock.patch("collection.views.get_vision_provider") as get_provider:
                    response = self.client.post(reverse("collection:scan"), {"photo": photo})
                get_provider.return_value.read.assert_not_called()
                self.assertContains(response, escape(message))  # the page escapes apostrophes

    @override_settings(VISION_PROVIDER="demo", CATALOG_PROVIDER="tcgapi", TCGAPI_KEY="real-key")
    def test_demo_scans_search_the_demo_catalog_even_when_the_live_catalog_is_set(self):
        with mock.patch("catalog.providers.urllib.request.urlopen") as urlopen:
            response = self.scan_sample("op99-001-regular")
        urlopen.assert_not_called()
        self.assertEqual(len(response.context["results"]), 2)
        self.assertTrue(all(result["card"].is_demo for result in response.context["results"]))

    @override_settings(CATALOG_PROVIDER="tcgapi", TCGAPI_KEY="")
    def test_a_real_scan_uses_the_configured_catalog_and_never_falls_back_to_demo(self):
        reading = ScanReading(readable=True, card_number="OP99-001", language="English")
        with mock.patch("collection.views.get_vision_provider", return_value=FakeVision(reading)):
            photo = SimpleUploadedFile("card.png", make_image("PNG"), "image/png")
            response = self.client.post(reverse("collection:scan"), {"photo": photo}, follow=True)
        self.assertContains(response, "Catalog setup needed")
        self.assertNotContains(response, "Captain Redbeard")
        self.assertNotContains(response, "Demo scan")

    @override_settings(VISION_PROVIDER="grok", XAI_API_KEY="")
    def test_grok_without_a_key_shows_the_setup_message_and_no_demo_samples(self):
        response = self.client.get(reverse("collection:scan"))
        self.assertContains(response, "Scanner setup needed")
        self.assertContains(response, "XAI_API_KEY")
        self.assertNotContains(response, "Demo samples")

        response = self.client.post(reverse("collection:scan"), {"sample": "op99-001-regular"})
        self.assertContains(response, "Scanner setup needed")
        self.assertEqual(response.status_code, 200)

    def test_an_expired_or_another_collectors_scan_goes_back_to_scan(self):
        url = self.scan_sample("op99-001-regular").request["QUERY_STRING"]
        results_url = f"{reverse('collection:scan_results')}?{url}"

        with mock.patch("django.core.signing.time.time", return_value=time.time() + 11 * 60):
            response = self.client.get(results_url, follow=True)
        self.assertIn(SCAN_EXPIRED_MESSAGE, message_texts(response))

        other = User.objects.create_user(username="zoro", password="x")
        self.client.force_login(other)
        response = self.client.get(results_url, follow=True)
        self.assertIn(SCAN_INVALID_MESSAGE, message_texts(response))
        self.assertEqual(response.resolver_match.view_name, "collection:scan")


class ScanConfirmTests(TestCase):
    """Scan candidates reuse the Phase 2 confirm step: only Confirm saves."""

    def setUp(self):
        self.user = User.objects.create_user(username="franky", password="x")
        self.client.force_login(self.user)
        self.results = self.client.post(
            reverse("collection:scan"), {"sample": "op99-001-regular"}, follow=True
        )
        self.results_url = (
            f"{reverse('collection:scan_results')}?{self.results.request['QUERY_STRING']}"
        )
        self.regular = next(
            result
            for result in self.results.context["results"]
            if result["card"].name == "Captain Redbeard"
        )

    def test_opening_confirm_from_a_scan_saves_nothing_and_back_returns_to_the_scan(self):
        params = {"t": self.regular["token"], "s": self.results.context["scan_token"]}
        params["code"] = "OP99-001"
        confirm = self.client.get(reverse("collection:confirm"), params)
        self.assertContains(confirm, "Confirm this printing")
        self.assertEqual(confirm.context["back_url"], self.results_url)
        # Changing the grade reloads the page but still saves nothing.
        self.client.get(
            reverse("collection:confirm"), params | {"grading_company": "PSA", "grade": "10"}
        )
        self.assertEqual(CardVariant.objects.count(), 0)
        self.assertEqual(CollectionEntry.objects.count(), 0)
        self.assertEqual(self.client.get(confirm.context["back_url"]).status_code, 200)

    def test_confirm_saves_the_exact_printing_chosen_from_the_scan(self):
        self.client.post(
            reverse("collection:confirm"),
            {"t": self.regular["token"], "grading_company": UNGRADED, "grade": ""},
        )
        entry = CollectionEntry.objects.get(owner=self.user)
        self.assertEqual(entry.variant.name, "Captain Redbeard")
        self.assertEqual(entry.variant.provider_id, "demo-op99-001")
        self.assertTrue(entry.variant.is_demo)
        self.assertEqual(entry.quantity, 1)


class PhotoNeverStoredTests(TestCase):
    """Photos stay in memory: no temporary file, no database row, nothing in the logs."""

    def setUp(self):
        self.client.force_login(User.objects.create_user(username="brook", password="x"))

    def test_large_uploads_never_become_temporary_files(self):
        # Django's default handlers write anything over 2.5 MB to a temporary file.
        for size in [MAX_SCAN_BYTES, MAX_SCAN_BYTES + 1, MAX_SCAN_BYTES * 2]:
            with self.subTest(size=size):
                photo = SimpleUploadedFile("card.png", png_of_exact_size(size), "image/png")
                with mock.patch("django.core.files.temp.NamedTemporaryFile") as temp_file:
                    response = self.client.post(reverse("collection:scan"), {"photo": photo})
                temp_file.assert_not_called()
                if size > MAX_SCAN_BYTES:
                    self.assertContains(response, TOO_LARGE_MESSAGE)
                else:
                    self.assertContains(response, "Demo mode only recognizes")

    def test_nothing_from_the_photo_reaches_the_logs_or_the_database(self):
        image = make_image("PNG")
        root = logging.getLogger()
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        old_level = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        try:
            for vision in [None, FakeVision(ScanReading(readable=True, card_number="OP99-001"))]:
                photo = SimpleUploadedFile("secret-photo.png", image, "image/png")
                if vision is None:
                    self.client.post(reverse("collection:scan"), {"photo": photo})
                else:
                    with mock.patch("collection.views.get_vision_provider", return_value=vision):
                        self.client.post(reverse("collection:scan"), {"photo": photo})
            # A scan service error is shown, not logged with the photo.
            failing = mock.Mock(name="vision")
            failing.read.side_effect = ProviderError("The scan service couldn't be reached.")
            with mock.patch("collection.views.get_vision_provider", return_value=failing):
                photo = SimpleUploadedFile("secret-photo.png", image, "image/png")
                response = self.client.post(reverse("collection:scan"), {"photo": photo})
            self.assertContains(response, escape("The scan service couldn't be reached."))
        finally:
            root.removeHandler(handler)
            root.setLevel(old_level)

        logged = stream.getvalue()
        self.assertNotIn(base64.b64encode(image).decode()[:40], logged)
        self.assertNotIn(image[16:48].hex(), logged)
        self.assertNotIn("secret-photo", logged)
        self.assertEqual(CardVariant.objects.count(), 0)
        self.assertEqual(CollectionEntry.objects.count(), 0)


class RemoveCopiesTests(TestCase):
    """Phase 4: removing copies, checked against the shared free-copy rule."""

    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(self.owner)
        self.entry = CollectionEntry.objects.create(
            owner=self.owner,
            variant=make_variant(),
            grading_company=UNGRADED,
            grade="",
            quantity=2,
        )

    def remove(self, entry, count):
        return self.client.post(
            reverse("collection:remove", args=[entry.pk]), {"count": count}, follow=True
        )

    def test_removing_more_than_the_free_copies_is_refused_and_changes_nothing(self):
        """TDD behavior 1: a removal above the free copies is refused, with a clear message."""
        response = self.remove(self.entry, 3)

        self.assertRedirects(response, reverse("collection:index"))
        self.assertIn(
            "You can't remove 3 copies of Captain Redbeard (Ungraded). "
            "Only 2 are free to remove. Nothing was removed.",
            message_texts(response),
        )
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.quantity, 2)

    def test_removing_copies_lowers_the_quantity_and_the_last_copy_deletes_the_entry(self):
        """TDD behavior 2: each removal lowers the quantity; reaching 0 deletes the entry."""
        response = self.remove(self.entry, 1)

        self.assertIn(
            "Removed 1 copy of Captain Redbeard (Ungraded). You now have 1.",
            message_texts(response),
        )
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.quantity, 1)

        response = self.remove(self.entry, 1)

        self.assertIn(
            "Removed 1 copy of Captain Redbeard (Ungraded). It's no longer in your collection.",
            message_texts(response),
        )
        self.assertFalse(CollectionEntry.objects.filter(pk=self.entry.pk).exists())
        self.assertEqual(list(response.context["entries"]), [])

    def test_only_the_owner_can_remove_copies(self):
        """TDD behavior 3: another collector gets a 404 and the entry doesn't change."""
        other = User.objects.create_user(username="usopp", password="x")
        self.client.force_login(other)

        response = self.client.post(
            reverse("collection:remove", args=[self.entry.pk]), {"count": 1}
        )

        self.assertEqual(response.status_code, 404)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.quantity, 2)

    def test_free_copies_equal_the_quantity_when_there_are_no_trades(self):
        self.assertEqual(free_copies(self.entry), 2)

    def test_removing_exactly_the_free_copies_deletes_the_entry_in_one_step(self):
        response = self.remove(self.entry, 2)

        self.assertIn(
            "Removed 2 copies of Captain Redbeard (Ungraded). It's no longer in your collection.",
            message_texts(response),
        )
        self.assertFalse(CollectionEntry.objects.filter(pk=self.entry.pk).exists())

    def test_invalid_counts_are_refused_and_change_nothing(self):
        cases = {
            "0": "Remove at least 1 copy. Nothing was removed.",
            "-1": "Remove at least 1 copy. Nothing was removed.",
            "1.5": "Enter a whole number of copies to remove. Nothing was removed.",
            "two": "Enter a whole number of copies to remove. Nothing was removed.",
            "": "Enter how many copies to remove. Nothing was removed.",
        }
        for count, message in cases.items():
            with self.subTest(count=count):
                response = self.remove(self.entry, count)
                self.assertRedirects(response, reverse("collection:index"))
                self.assertIn(message, message_texts(response))
                self.entry.refresh_from_db()
                self.assertEqual(self.entry.quantity, 2)

    def test_a_missing_entry_is_a_404(self):
        response = self.client.post(reverse("collection:remove", args=[99999]), {"count": 1})
        self.assertEqual(response.status_code, 404)

    def test_signed_out_visitors_are_sent_to_sign_in_and_nothing_changes(self):
        self.client.logout()
        url = reverse("collection:remove", args=[self.entry.pk])

        response = self.client.post(url, {"count": 1})

        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.quantity, 2)

    def test_get_is_not_allowed_and_changes_nothing(self):
        response = self.client.get(reverse("collection:remove", args=[self.entry.pk]), {"count": 1})

        self.assertEqual(response.status_code, 405)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.quantity, 2)

    def test_removal_requires_a_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)

        response = client.post(reverse("collection:remove", args=[self.entry.pk]), {"count": 1})

        self.assertEqual(response.status_code, 403)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.quantity, 2)

    def test_each_entry_on_my_collection_has_a_remove_form(self):
        response = self.client.get(reverse("collection:index"))

        self.assertContains(
            response, f'action="{reverse("collection:remove", args=[self.entry.pk])}"'
        )
        self.assertContains(response, "Copies to remove")
        self.assertContains(response, "csrfmiddlewaretoken")


@override_settings(CATALOG_PROVIDER="demo", PRICING_PROVIDER="demo")
class GradedPriceTests(TestCase):
    """Phase 5, TDD behavior 1: graded copies never borrow the Ungraded price."""

    def test_confirmed_price_is_saved_only_as_ungraded_and_graded_entries_never_borrow_it(self):
        user = User.objects.create_user(username="nami", password="x")
        self.client.force_login(user)
        token = select_token(self.client, "OP99-001", "Captain Redbeard")

        def confirm(company, grade):
            self.client.post(
                reverse("collection:confirm"),
                {"t": token, "q": "OP99-001", "grading_company": company, "grade": grade},
            )

        def estimates():
            return list(
                PriceEstimate.objects.values_list(
                    "grading_company", "grade", "price", "as_of", "is_demo"
                )
            )

        # The demo row's market_price is 1.25, as of 2026-12-01, saved as demo data.
        only_ungraded = [(UNGRADED, "", Decimal("1.25"), datetime.date(2026, 12, 1), True)]

        # Confirming a graded copy saves the price only as the Ungraded estimate.
        confirm("PSA", "10")
        self.assertEqual(estimates(), only_ungraded)

        # Confirming an Ungraded copy afterwards still leaves just that one estimate.
        confirm(UNGRADED, "")
        self.assertEqual(estimates(), only_ungraded)

        psa = CollectionEntry.objects.get(owner=user, grading_company="PSA")
        ungraded = CollectionEntry.objects.get(owner=user, grading_company=UNGRADED)

        graded_page = self.client.get(reverse("collection:detail", args=[psa.pk]))
        self.assertContains(graded_page, "PSA 10")
        self.assertContains(graded_page, "No graded estimate available")
        self.assertNotContains(graded_page, "$1.25")

        ungraded_page = self.client.get(reverse("collection:detail", args=[ungraded.pk]))
        self.assertContains(ungraded_page, "$1.25")
        self.assertContains(ungraded_page, "Pricing data via demo prices, as of 2026-12-01")
        self.assertContains(ungraded_page, "Demo price: sample data, not market value.")
        self.assertNotContains(ungraded_page, "No graded estimate available")


class FakePricing:
    """A mocked pricing provider that records every call. Never touches the network."""

    def __init__(self, quote):
        self.quote = quote
        self.calls = []

    def ungraded_price(self, variant):
        self.calls.append(variant.provider_id)
        return self.quote


class PricingDetailTestCase(TestCase):
    """Card detail with a mocked pricing provider that returns $2.50 as of 2026-12-05."""

    fake_class = FakePricing

    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(self.owner)
        self.fake = self.fake_class(PriceQuote("2.50", "2026-12-05", "tcgapi", False))
        patcher = mock.patch("catalog.pricing.get_pricing_provider", return_value=self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def entry_with(self, provider_id, *, price=None, as_of=None, checked_ago=None):
        """A live Ungraded entry, with a stored estimate last checked `checked_ago` ago."""
        variant = make_variant(
            provider="tcgapi", provider_id=provider_id, name=f"Card {provider_id}", is_demo=False
        )
        if checked_ago is not None:
            checked_at = timezone.now() - checked_ago
            PriceEstimate.objects.create(
                variant=variant,
                price=price,
                as_of=as_of,
                source="tcgapi",
                last_success_at=checked_at,
                last_attempt_at=checked_at,
            )
        return CollectionEntry.objects.create(
            owner=self.owner, variant=variant, grading_company=UNGRADED, grade="", quantity=1
        )

    def open_detail(self, entry):
        return self.client.get(reverse("collection:detail", args=[entry.pk]))


class RefreshTimingTests(PricingDetailTestCase):
    """Phase 5, TDD behavior 2: refresh only when there's no successful check in 24 hours."""

    def test_refreshes_only_when_never_checked_or_last_checked_over_24_hours_ago(self):
        old = datetime.date(2026, 11, 1)

        # Never checked: refreshed, and the new price and date are shown.
        never = self.entry_with("never")
        page = self.open_detail(never)
        self.assertEqual(self.fake.calls, ["never"])
        self.assertContains(page, "$2.50")
        self.assertContains(page, "Pricing data via TCG API, as of 2026-12-05")

        # Checked 23 hours ago: not refreshed; the stored price and date stay.
        fresh = self.entry_with(
            "fresh", price=Decimal("1.00"), as_of=old, checked_ago=datetime.timedelta(hours=23)
        )
        page = self.open_detail(fresh)
        self.assertEqual(self.fake.calls, ["never"])
        self.assertContains(page, "$1.00")
        self.assertContains(page, "as of 2026-11-01")

        # A successful "no price" answer 23 hours ago also counts as a check.
        unpriced = self.entry_with("unpriced", checked_ago=datetime.timedelta(hours=23))
        page = self.open_detail(unpriced)
        self.assertEqual(self.fake.calls, ["never"])
        self.assertContains(page, "No price estimate available")

        # Checked 25 hours ago: refreshed; the new price and date replace the old ones.
        stale = self.entry_with(
            "stale", price=Decimal("1.00"), as_of=old, checked_ago=datetime.timedelta(hours=25)
        )
        page = self.open_detail(stale)
        self.assertEqual(self.fake.calls, ["never", "stale"])
        self.assertContains(page, "$2.50")
        self.assertContains(page, "as of 2026-12-05")
        estimate = PriceEstimate.objects.get(variant=stale.variant)
        self.assertLess(timezone.now() - estimate.last_success_at, datetime.timedelta(minutes=1))

        # Opening a just-refreshed card again makes no new call.
        self.open_detail(stale)
        self.open_detail(never)
        self.assertEqual(self.fake.calls, ["never", "stale"])


class FlakyPricing(FakePricing):
    """A mocked provider that fails while `failing` is True. Never touches the network."""

    failing = True

    def ungraded_price(self, variant):
        self.calls.append(variant.provider_id)
        if self.failing:
            raise ProviderError("The catalog's daily request limit has been reached.")
        return self.quote


class FailedRefreshTests(PricingDetailTestCase):
    """Phase 5, TDD behavior 3: a failed refresh keeps the last price and waits 15 minutes."""

    fake_class = FlakyPricing

    def test_failed_refresh_keeps_the_last_price_and_retries_only_after_15_minutes(self):
        stale_at = timezone.now() - datetime.timedelta(hours=25)
        entry = self.entry_with(
            "stale",
            price=Decimal("1.00"),
            as_of=datetime.date(2026, 11, 1),
            checked_ago=datetime.timedelta(hours=25),
        )
        estimate = PriceEstimate.objects.get(variant=entry.variant)

        # The refresh fails: the last price and its original date stay on screen,
        # with a notice, and the attempt is recorded. The last success is unchanged.
        page = self.open_detail(entry)
        self.assertEqual(self.fake.calls, ["stale"])
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "$1.00")
        self.assertContains(page, "Pricing data via TCG API, as of 2026-11-01")
        self.assertContains(page, escape("The price couldn't be refreshed just now."))
        estimate.refresh_from_db()
        self.assertEqual(estimate.price, Decimal("1.00"))
        self.assertEqual(estimate.as_of, datetime.date(2026, 11, 1))
        self.assertLess(abs(estimate.last_success_at - stale_at), datetime.timedelta(seconds=5))
        self.assertLess(timezone.now() - estimate.last_attempt_at, datetime.timedelta(minutes=1))

        # Reopening within 15 minutes makes no new call, even once the provider is back.
        self.fake.failing = False
        PriceEstimate.objects.filter(pk=estimate.pk).update(
            last_attempt_at=timezone.now() - datetime.timedelta(minutes=14)
        )
        page = self.open_detail(entry)
        self.assertEqual(self.fake.calls, ["stale"])
        self.assertContains(page, "$1.00")

        # After 15 minutes the retry is allowed, and its new price replaces the old one.
        PriceEstimate.objects.filter(pk=estimate.pk).update(
            last_attempt_at=timezone.now() - datetime.timedelta(minutes=16)
        )
        page = self.open_detail(entry)
        self.assertEqual(self.fake.calls, ["stale", "stale"])
        self.assertContains(page, "$2.50")
        self.assertContains(page, "as of 2026-12-05")
        self.assertNotContains(page, escape("The price couldn't be refreshed just now."))

    def test_a_failed_first_check_shows_no_price_and_also_waits_15_minutes(self):
        entry = self.entry_with("never")

        page = self.open_detail(entry)
        self.assertEqual(self.fake.calls, ["never"])
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "No price estimate available")
        self.assertContains(page, escape("The price couldn't be refreshed just now."))
        estimate = PriceEstimate.objects.get(variant=entry.variant)
        self.assertIsNone(estimate.price)
        self.assertIsNone(estimate.last_success_at)
        self.assertIsNotNone(estimate.last_attempt_at)

        self.open_detail(entry)
        self.assertEqual(self.fake.calls, ["never"])

    def test_a_refused_refresh_says_why_and_keeps_the_last_price(self):
        entry = self.entry_with(
            "refused",
            price=Decimal("1.00"),
            as_of=datetime.date(2026, 11, 1),
            checked_ago=datetime.timedelta(hours=25),
        )
        self.fake.ungraded_price = mock.Mock(
            side_effect=ProviderRejected("TCG API refused the request (HTTP 403).")
        )

        page = self.open_detail(entry)

        self.assertContains(page, "TCG API refused the request (HTTP 403).")
        self.assertContains(page, "$1.00")
        self.assertContains(page, "Pricing data via TCG API, as of 2026-11-01")
        estimate = PriceEstimate.objects.get(variant=entry.variant)
        self.assertIsNotNone(estimate.last_attempt_at)  # the 15-minute wait still applies


class GradedEntriesNeverRefreshTests(PricingDetailTestCase):
    def test_a_graded_entry_never_calls_a_provider_or_borrows_the_ungraded_price(self):
        ungraded = self.entry_with(
            "luffy", price=Decimal("15.36"), checked_ago=datetime.timedelta(days=3)
        )
        graded = CollectionEntry.objects.create(
            owner=self.owner,
            variant=ungraded.variant,
            grading_company="PSA",
            grade="10",
            quantity=1,
        )

        page = self.open_detail(graded)

        self.assertEqual(self.fake.calls, [])
        self.assertContains(page, "PSA 10")
        self.assertContains(page, "No graded estimate available")
        self.assertNotContains(page, "$15.36")


def tcgapi_urlopen(*args, **kwargs):
    return catalog_tests.fake_response(catalog_tests.TCGAPI_RESPONSE)


# The LC-01 rows plus one with no tcgplayer_id, which must get no link.
NO_TCGPLAYER_ID_ROW = {
    "id": 999001,
    "tcgplayer_id": None,
    "name": "Monkey.D.Luffy (No Product Page)",
    "number": "OP07-109",
    "set_name": "One Piece Promotion Cards",
    "rarity": "SR",
    "printing": "Foil",
    "image_url": "",
    "market_price": None,
    "market_price_as_of": None,
}


def tcgapi_urlopen_with_missing_id(*args, **kwargs):
    payload = dict(catalog_tests.TCGAPI_RESPONSE)
    payload["data"] = [*payload["data"], NO_TCGPLAYER_ID_ROW]
    return catalog_tests.fake_response(payload)


def tcgplayer_link(product_id):
    return (
        f'<a href="https://www.tcgplayer.com/product/{product_id}" target="_blank" '
        'rel="noopener noreferrer">View on TCGplayer'
        '<span class="visually-hidden"> (opens in a new tab)</span>'
        '<span aria-hidden="true"> ↗</span></a>'
    )


@override_settings(
    CATALOG_PROVIDER="tcgapi",
    PRICING_PROVIDER="tcgapi",
    TCGAPI_KEY="test-key",
    LIVE_CARD_THUMBNAILS=False,
)
@mock.patch("catalog.providers.urllib.request.urlopen", side_effect=tcgapi_urlopen_with_missing_id)
class TcgplayerLinkTests(TestCase):
    """LC-06: live results and the confirm page link to the exact TCGplayer product page."""

    def setUp(self):
        self.client.force_login(User.objects.create_user(username="usopp", password="x"))

    def test_each_live_result_links_to_its_own_product_page_in_a_new_tab(self, _):
        page = self.client.get(reverse("collection:search"), {"q": "OP07-109"})

        for product_id in ("545907", "545908", "579983"):
            self.assertContains(page, tcgplayer_link(product_id), count=1, html=True)
        self.assertContains(page, "View on TCGplayer", count=3)
        # The row without a tcgplayer_id is listed, with no link and the placeholder.
        self.assertContains(page, "Monkey.D.Luffy (No Product Page)")
        self.assertContains(page, "Image not shown", count=4)

    def test_the_confirm_page_links_to_the_selected_printing_only(self, _):
        token = select_token(self.client, "OP07-109", "Monkey.D.Luffy (109) (Parallel)")

        page = self.client.get(reverse("collection:confirm"), {"t": token, "q": "OP07-109"})

        self.assertContains(page, tcgplayer_link("545908"), count=1, html=True)
        self.assertContains(page, "View on TCGplayer", count=1)
        self.assertContains(page, "Image not shown")

    def test_a_printing_without_a_tcgplayer_id_confirms_without_a_link(self, _):
        token = select_token(self.client, "OP07-109", "Monkey.D.Luffy (No Product Page)")

        page = self.client.get(reverse("collection:confirm"), {"t": token, "q": "OP07-109"})

        self.assertContains(page, "Confirm this printing")
        self.assertNotContains(page, "View on TCGplayer")
        self.assertNotContains(page, "tcgplayer.com")


@override_settings(CATALOG_PROVIDER="demo")
class DemoCardsHaveNoTcgplayerLinkTests(TestCase):
    def test_demo_results_and_confirm_page_have_no_tcgplayer_link(self):
        self.client.force_login(User.objects.create_user(username="franky", password="x"))
        results = self.client.get(reverse("collection:search"), {"q": "OP99-001"})
        token = select_token(self.client, "OP99-001", "Captain Redbeard")
        confirm = self.client.get(reverse("collection:confirm"), {"t": token, "q": "OP99-001"})

        for page in (results, confirm):
            self.assertNotContains(page, "View on TCGplayer")
            self.assertNotContains(page, "tcgplayer.com")


def tcgplayer_image(product_id):
    return f"https://product-images.tcgplayer.com/fit-in/400x400/{product_id}.jpg"


# OP07-109 adds two rows the thumbnail must skip: no image URL, and a plain-http one.
HTTP_IMAGE_ROW = {
    **NO_TCGPLAYER_ID_ROW,
    "id": 999002,
    "tcgplayer_id": 999002,
    "name": "Monkey.D.Luffy (Plain HTTP Image)",
    "image_url": "http://product-images.tcgplayer.com/fit-in/400x400/999002.jpg",
}
NO_IMAGE_ROW = {
    **NO_TCGPLAYER_ID_ROW,
    "id": 999003,
    "tcgplayer_id": 999003,
    "name": "Monkey.D.Luffy (No Image)",
    "image_url": None,
}
# A different card number, on an image host the app has never seen.
ZORO_ROW = {
    "id": 888001,
    "tcgplayer_id": 888001,
    "name": "Roronoa Zoro",
    "number": "ST01-013",
    "set_name": "Starter Deck 1: Straw Hat Crew",
    "rarity": "SR",
    "printing": "Normal",
    "image_url": "https://tcgplayer-cdn.tcgplayer.com/product/888001_in_1000x1000.jpg",
    "market_price": 1.25,
    "market_price_as_of": "2026-12-03",
}


def tcgapi_urlopen_by_query(request, *args, **kwargs):
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)["q"][0]
    if query == "ST01-013":
        return catalog_tests.fake_response({"data": [ZORO_ROW]})
    payload = dict(catalog_tests.TCGAPI_RESPONSE)
    payload["data"] = [*payload["data"], HTTP_IMAGE_ROW, NO_IMAGE_ROW]
    return catalog_tests.fake_response(payload)


@override_settings(
    CATALOG_PROVIDER="tcgapi",
    PRICING_PROVIDER="tcgapi",
    TCGAPI_KEY="test-key",
    LIVE_CARD_THUMBNAILS=True,
)
@mock.patch("catalog.providers.urllib.request.urlopen", side_effect=tcgapi_urlopen_by_query)
class LiveThumbnailTests(TestCase):
    """LC-07: with LIVE_CARD_THUMBNAILS on, each printing shows its own catalog image."""

    def setUp(self):
        self.client.force_login(User.objects.create_user(username="robin", password="x"))

    def thumbnails(self, page):
        return re.findall(r'<img class="live-thumbnail" src="([^"]*)"', page.content.decode())

    def test_each_live_result_shows_its_own_image_from_the_original_host(self, _):
        page = self.client.get(reverse("collection:search"), {"q": "OP07-109"})

        self.assertEqual(
            self.thumbnails(page),
            [tcgplayer_image("545907"), tcgplayer_image("545908"), tcgplayer_image("579983")],
        )
        self.assertContains(page, 'referrerpolicy="no-referrer"', count=3)
        self.assertContains(page, "data-live-thumbnail", count=3)
        self.assertContains(
            page, 'alt="Catalog image of Monkey.D.Luffy (109) (Parallel), OP07-109"'
        )
        self.assertContains(page, "js/thumbnails.js")

    def test_a_different_card_number_and_image_host_also_get_a_thumbnail(self, _):
        page = self.client.get(reverse("collection:search"), {"q": "ST01-013"})

        self.assertEqual(self.thumbnails(page), [ZORO_ROW["image_url"]])
        self.assertContains(page, "Roronoa Zoro")

    def test_a_shown_thumbnail_keeps_its_placeholder_and_link_hidden_as_the_fallback(self, _):
        page = self.client.get(reverse("collection:search"), {"q": "ST01-013"})

        self.assertContains(
            page,
            '<div class="card-placeholder thumbnail-fallback" role="img" '
            'aria-label="Card image not shown" hidden>Image not shown</div>',
            html=True,
        )
        self.assertContains(page, '<p class="tcgplayer-link thumbnail-fallback" hidden>')
        self.assertContains(page, "https://www.tcgplayer.com/product/888001", count=1)

    def test_missing_or_unusable_images_keep_the_visible_placeholder_and_link(self, _):
        page = self.client.get(reverse("collection:search"), {"q": "OP07-109"})
        html = page.content.decode()

        self.assertNotIn("http://product-images", html)
        for product_id in ("999002", "999003"):
            self.assertContains(page, tcgplayer_link(product_id), count=1, html=True)
        # Three hidden fallbacks behind the thumbnails, plus two visible placeholders.
        self.assertContains(page, "Image not shown", count=5)
        self.assertContains(
            page, 'aria-label="Card image not shown">Image not shown</div>', count=2
        )
        self.assertContains(page, '<p class="tcgplayer-link">', count=2)

    def test_the_confirm_page_shows_only_the_selected_printings_image(self, _):
        token = select_token(self.client, "OP07-109", "Monkey.D.Luffy (109) (Parallel)")

        page = self.client.get(reverse("collection:confirm"), {"t": token, "q": "OP07-109"})

        self.assertEqual(self.thumbnails(page), [tcgplayer_image("545908")])
        self.assertContains(page, "https://www.tcgplayer.com/product/545908", count=1)
        self.assertContains(page, '<p class="tcgplayer-link thumbnail-fallback" hidden>')

    def test_the_confirm_page_for_another_card_number_uses_that_printings_image(self, _):
        token = select_token(self.client, "ST01-013", "Roronoa Zoro")

        page = self.client.get(reverse("collection:confirm"), {"t": token, "q": "ST01-013"})

        self.assertEqual(self.thumbnails(page), [ZORO_ROW["image_url"]])

    def test_a_printing_without_an_image_confirms_with_its_placeholder_and_link(self, _):
        token = select_token(self.client, "OP07-109", "Monkey.D.Luffy (No Image)")

        page = self.client.get(reverse("collection:confirm"), {"t": token, "q": "OP07-109"})

        self.assertEqual(self.thumbnails(page), [])
        self.assertContains(page, "Image not shown")
        self.assertContains(page, tcgplayer_link("999003"), count=1, html=True)

    def test_no_image_is_downloaded_or_stored(self, urlopen):
        token = select_token(self.client, "ST01-013", "Roronoa Zoro")
        self.client.get(reverse("collection:confirm"), {"t": token, "q": "ST01-013"})
        self.client.post(
            reverse("collection:confirm"),
            {"t": token, "q": "ST01-013", "grading_company": UNGRADED, "grade": ""},
        )

        # The server only ever called the catalog search; the browser loads the image.
        for call in urlopen.call_args_list:
            self.assertTrue(call.args[0].full_url.startswith("https://api.tcgapi.dev/"))
        variant = CardVariant.objects.get(provider_id="888001")
        self.assertEqual(variant.image_url, ZORO_ROW["image_url"])


def live_thumbnails(page):
    return re.findall(r'<img class="live-thumbnail" src="([^"]*)"', page.content.decode())


HIDDEN_LINK = 'class="tcgplayer-link poster-tcgplayer thumbnail-fallback" hidden>'
VISIBLE_POSTER_LINK = '<p class="tcgplayer-link poster-tcgplayer">'


@override_settings(CATALOG_PROVIDER="demo", PRICING_PROVIDER="demo")
class SavedCardThumbnailTests(TestCase):
    """LC-07: My Collection and card detail use the saved image URL of the exact printing.

    The entries are created directly, like cards saved before thumbnails existed,
    and demo pricing keeps the detail page from calling a provider.
    """

    def setUp(self):
        self.owner = User.objects.create_user(username="chopper", password="x")
        self.client.force_login(self.owner)
        self.tr = self.entry(
            provider_id="704647",
            tcgplayer_id="564551",
            name="Monkey.D.Luffy (TR)",
            image_url=tcgplayer_image("564551"),
        )
        # An older entry saved without an image URL.
        self.old = self.entry(
            provider_id="703552", tcgplayer_id="545907", name="Monkey.D.Luffy (109)", image_url=""
        )

    def entry(self, **fields):
        variant = make_variant(provider="tcgapi", number="OP07-109", is_demo=False, **fields)
        return CollectionEntry.objects.create(owner=self.owner, variant=variant, quantity=1)

    def detail(self, entry):
        return self.client.get(reverse("collection:detail", args=[entry.pk]))

    @override_settings(LIVE_CARD_THUMBNAILS=True)
    def test_my_collection_shows_the_saved_image_of_each_exact_printing(self):
        page = self.client.get(reverse("collection:index"))

        self.assertEqual(live_thumbnails(page), [tcgplayer_image("564551")])
        self.assertContains(page, 'alt="Catalog image of Monkey.D.Luffy (TR), OP07-109"')
        self.assertContains(page, 'referrerpolicy="no-referrer"', count=1)
        self.assertContains(page, "data-thumbnail-scope", count=2)
        # The TR's placeholder and link are in the page, hidden, as its fallback.
        self.assertContains(
            page, 'class="poster-placeholder thumbnail-fallback" role="img"', count=1
        )
        self.assertContains(page, HIDDEN_LINK, count=1)
        self.assertContains(page, "https://www.tcgplayer.com/product/564551", count=1)

    @override_settings(LIVE_CARD_THUMBNAILS=True)
    def test_an_older_entry_without_an_image_url_keeps_the_placeholder_and_link(self):
        page = self.client.get(reverse("collection:index"))

        self.assertContains(
            page,
            '<div class="poster-placeholder" role="img" aria-label="Card image not shown">'
            "Image not shown</div>",
            count=1,
            html=True,
        )
        self.assertContains(page, VISIBLE_POSTER_LINK, count=1)
        self.assertContains(page, "https://www.tcgplayer.com/product/545907", count=1)
        self.assertContains(
            page,
            'View on TCGplayer<span class="visually-hidden"> for '
            "Monkey.D.Luffy (109) (opens in a new tab)</span>",
        )

    @override_settings(LIVE_CARD_THUMBNAILS=True)
    def test_card_detail_shows_the_saved_image_with_its_hidden_fallback(self):
        page = self.detail(self.tr)

        self.assertEqual(live_thumbnails(page), [tcgplayer_image("564551")])
        self.assertContains(page, '<p class="tcgplayer-link thumbnail-fallback" hidden>')
        self.assertContains(page, "https://www.tcgplayer.com/product/564551", count=1)

    @override_settings(LIVE_CARD_THUMBNAILS=True)
    def test_card_detail_for_an_older_entry_shows_the_placeholder_and_link(self):
        page = self.detail(self.old)

        self.assertEqual(live_thumbnails(page), [])
        self.assertContains(page, "Image not shown")
        self.assertContains(page, tcgplayer_link("545907"), count=1, html=True)
        self.assertContains(page, '<p class="tcgplayer-link">')

    @override_settings(LIVE_CARD_THUMBNAILS=False)
    def test_with_thumbnails_off_both_pages_show_placeholders_and_visible_links(self):
        collection = self.client.get(reverse("collection:index"))
        self.assertEqual(live_thumbnails(collection), [])
        self.assertNotContains(collection, tcgplayer_image("564551"))
        self.assertContains(collection, "Image not shown", count=2)
        self.assertContains(collection, VISIBLE_POSTER_LINK, count=2)
        self.assertNotContains(collection, 'thumbnail-fallback" ')  # no hidden fallbacks

        for entry, product_id in ((self.tr, "564551"), (self.old, "545907")):
            page = self.detail(entry)
            self.assertEqual(live_thumbnails(page), [])
            self.assertContains(page, "Image not shown")
            self.assertContains(page, tcgplayer_link(product_id), count=1, html=True)

    @override_settings(LIVE_CARD_THUMBNAILS=True)
    def test_the_card_summary_without_its_flags_keeps_the_placeholder(self):
        # Thumbnails and links are opt-in per include. Trading turns them on (story 94);
        # trading/tests.py covers those pages.
        html = render_to_string("collection/includes/card_summary.html", {"card": self.tr.variant})

        self.assertNotIn("live-thumbnail", html)
        self.assertNotIn("tcgplayer.com", html)
        self.assertIn("Image not shown", html)


@override_settings(LIVE_CARD_THUMBNAILS=True, CATALOG_PROVIDER="demo")
class DemoCardsKeepTheirMockImagesTests(TestCase):
    def test_demo_cards_show_their_mock_image_and_no_live_thumbnail(self):
        self.client.force_login(User.objects.create_user(username="brook", password="x"))
        results = self.client.get(reverse("collection:search"), {"q": "OP99-001"})

        self.assertContains(results, "Mock image of Captain Redbeard")
        self.assertNotContains(results, 'class="live-thumbnail"')


@override_settings(CATALOG_PROVIDER="tcgapi", PRICING_PROVIDER="tcgapi", TCGAPI_KEY="test-key")
@mock.patch("catalog.providers.urllib.request.urlopen", side_effect=tcgapi_urlopen)
class TcgApiPricingFlowTests(TestCase):
    """The real TCG API clients end to end, with every HTTP call mocked."""

    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(self.owner)

    def confirm(self, name, company, grade):
        token = select_token(self.client, "OP07-109", name)
        self.client.post(
            reverse("collection:confirm"),
            {"t": token, "q": "OP07-109", "grading_company": company, "grade": grade},
        )
        return CollectionEntry.objects.get(
            owner=self.owner, variant__name=name, grading_company=company, grade=grade
        )

    def test_confirming_a_graded_copy_saves_market_price_only_as_the_ungraded_estimate(self, _):
        graded = self.confirm("Monkey.D.Luffy (109) (Parallel)", "BGS", "9.5")

        self.assertEqual(
            list(
                PriceEstimate.objects.values_list(
                    "grading_company", "grade", "price", "as_of", "source", "is_demo"
                )
            ),
            [(UNGRADED, "", Decimal("15.36"), datetime.date(2026, 12, 3), "tcgapi", False)],
        )
        page = self.client.get(reverse("collection:detail", args=[graded.pk]))
        self.assertContains(page, "No graded estimate available")
        self.assertNotContains(page, "15.36")

    def test_ungraded_detail_shows_the_tcg_api_source_and_date(self, urlopen):
        entry = self.confirm("Monkey.D.Luffy (109)", UNGRADED, "")
        calls = urlopen.call_count

        page = self.client.get(reverse("collection:detail", args=[entry.pk]))

        self.assertContains(page, "$0.57")
        self.assertContains(page, "Pricing data via TCG API, as of 2026-12-03")
        self.assertNotContains(page, "Demo price")
        # Checked when confirmed, so opening it makes no new request.
        self.assertEqual(urlopen.call_count, calls)

    def test_a_null_market_price_never_falls_back_to_low_price(self, urlopen):
        entry = self.confirm("Monkey.D.Luffy (CS 2024 Event Pack)", UNGRADED, "")
        # Make it due, so the detail page asks the provider again.
        PriceEstimate.objects.update(
            last_success_at=timezone.now() - datetime.timedelta(days=2),
            last_attempt_at=timezone.now() - datetime.timedelta(days=2),
        )
        calls = urlopen.call_count

        page = self.client.get(reverse("collection:detail", args=[entry.pk]))

        self.assertEqual(urlopen.call_count, calls + 1)
        self.assertContains(page, "No price estimate available")
        self.assertNotContains(page, "30000")
        self.assertNotContains(page, "30,000")
        estimate = PriceEstimate.objects.get()
        self.assertIsNone(estimate.price)
        self.assertLess(timezone.now() - estimate.last_success_at, datetime.timedelta(minutes=1))

    def test_http_429_and_other_errors_still_render_the_page_with_the_last_price(self, urlopen):
        entry = self.confirm("Monkey.D.Luffy (109)", UNGRADED, "")
        for failure in [
            urllib.error.HTTPError("url", 429, "Too Many Requests", {}, None),
            urllib.error.HTTPError("url", 500, "Server Error", {}, None),
            urllib.error.URLError("down"),
        ]:
            with self.subTest(failure=failure):
                PriceEstimate.objects.update(
                    last_success_at=timezone.now() - datetime.timedelta(days=2),
                    last_attempt_at=timezone.now() - datetime.timedelta(days=2),
                )
                urlopen.side_effect = failure

                page = self.client.get(reverse("collection:detail", args=[entry.pk]))

                self.assertEqual(page.status_code, 200)
                self.assertContains(page, "$0.57")
                self.assertContains(page, "as of 2026-12-03")
                self.assertContains(page, escape("The price couldn't be refreshed just now."))
                self.assertEqual(PriceEstimate.objects.get().price, Decimal("0.57"))


class DemoPricingTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(self.owner)
        self.entry = CollectionEntry.objects.create(
            owner=self.owner,
            variant=make_variant(),
            grading_company=UNGRADED,
            grade="",
            quantity=1,
        )

    def open_detail(self):
        return self.client.get(reverse("collection:detail", args=[self.entry.pk]))

    @override_settings(PRICING_PROVIDER="demo")
    def test_a_refreshed_demo_price_keeps_its_demo_label(self):
        page = self.open_detail()

        self.assertContains(page, "$1.25")
        self.assertContains(page, "Pricing data via demo prices, as of 2026-12-01")
        self.assertContains(page, "Demo price: sample data, not market value.")
        self.assertTrue(PriceEstimate.objects.get().is_demo)

        page = self.client.get(reverse("collection:index"))
        self.assertContains(page, "Demo price: sample data, not market value.")

    @override_settings(PRICING_PROVIDER="failing", TCGAPI_KEY="")
    @mock.patch("catalog.providers.urllib.request.urlopen")
    def test_the_failing_stub_simulates_an_outage_on_a_demo_card_without_a_network_call(
        self, urlopen
    ):
        two_days_ago = timezone.now() - datetime.timedelta(days=2)
        PriceEstimate.objects.create(
            variant=self.entry.variant,
            price=Decimal("1.25"),
            as_of=datetime.date(2026, 12, 1),
            source="demo",
            is_demo=True,
            last_success_at=two_days_ago,
            last_attempt_at=two_days_ago,
        )

        page = self.open_detail()

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "$1.25")
        self.assertContains(page, "as of 2026-12-01")
        self.assertContains(page, "Demo price: sample data, not market value.")
        self.assertContains(page, escape("The price couldn't be refreshed just now."))
        urlopen.assert_not_called()
        self.assertContains(self.client.get(reverse("collection:index")), "$1.25")


class LiveCardWithoutPricingTests(TestCase):
    @override_settings(PRICING_PROVIDER="demo")
    @mock.patch("catalog.providers.urllib.request.urlopen")
    def test_a_live_card_in_demo_pricing_keeps_its_saved_price_and_records_no_attempt(
        self, urlopen
    ):
        owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(owner)
        variant = make_variant(provider="tcgapi", provider_id="live", is_demo=False)
        two_days_ago = timezone.now() - datetime.timedelta(days=2)
        PriceEstimate.objects.create(
            variant=variant,
            price=Decimal("3.00"),
            as_of=datetime.date(2026, 11, 1),
            source="tcgapi",
            last_success_at=two_days_ago,
            last_attempt_at=two_days_ago,
        )
        entry = CollectionEntry.objects.create(
            owner=owner, variant=variant, grading_company=UNGRADED, grade="", quantity=1
        )

        page = self.client.get(reverse("collection:detail", args=[entry.pk]))

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "$3.00")
        self.assertContains(page, "as of 2026-11-01")
        self.assertContains(page, "Demo pricing only prices demo cards.")
        self.assertEqual(PriceEstimate.objects.get().last_attempt_at, two_days_ago)
        urlopen.assert_not_called()


class CardDetailAccessTests(PricingDetailTestCase):
    def test_only_the_owner_can_open_a_card_and_others_never_trigger_a_refresh(self):
        entry = self.entry_with("mine")
        url = reverse("collection:detail", args=[entry.pk])

        self.client.force_login(User.objects.create_user(username="usopp", password="x"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.get(reverse("collection:detail", args=[99999])).status_code, 404
        )

        self.client.logout()
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

        self.assertEqual(self.fake.calls, [])
        self.assertFalse(PriceEstimate.objects.exists())


class MyCollectionSavedPricesTests(PricingDetailTestCase):
    def test_my_collection_shows_saved_prices_only_and_never_calls_a_provider(self):
        priced = self.entry_with(
            "priced",
            price=Decimal("4.20"),
            as_of=datetime.date(2026, 11, 1),
            checked_ago=datetime.timedelta(days=5),
        )
        self.entry_with("unpriced")
        CollectionEntry.objects.create(
            owner=self.owner,
            variant=priced.variant,
            grading_company="CGC",
            grade="9",
            quantity=1,
        )

        page = self.client.get(reverse("collection:index"))

        self.assertEqual(self.fake.calls, [])
        # Once on the tiles: the CGC 9 entry never borrows it. (The total also shows $4.20.)
        self.assertContains(page, "<strong>Price estimate:</strong> $4.20", count=1)
        self.assertContains(page, "Pricing data via TCG API, as of 2026-11-01")
        self.assertContains(page, "No price estimate available", count=1)
        self.assertContains(page, "No graded estimate available", count=1)
        self.assertContains(page, f'href="{reverse("collection:detail", args=[priced.pk])}"')


class TotalTestCase(TestCase):
    """Helpers for building priced collections for `nami`."""

    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(self.owner)

    def variant(self, provider_id, name, *, is_demo=False):
        return make_variant(
            provider="demo" if is_demo else "tcgapi",
            provider_id=provider_id,
            name=name,
            number=f"OP98-{provider_id[-3:]}",
            is_demo=is_demo,
        )

    def price(self, variant, price, as_of, *, company=UNGRADED, grade="", is_demo=False):
        PriceEstimate.objects.create(
            variant=variant,
            grading_company=company,
            grade=grade,
            price=price,
            as_of=as_of,
            source="demo" if is_demo else "tcgapi",
            is_demo=is_demo,
        )

    def entry(self, variant, quantity, *, company=UNGRADED, grade="", owner=None):
        return CollectionEntry.objects.create(
            owner=owner or self.owner,
            variant=variant,
            grading_company=company,
            grade=grade,
            quantity=quantity,
        )


class PartialTotalTests(TotalTestCase):
    """Phase 6, TDD behavior 1: the partial collection total."""

    def test_total_uses_exact_grade_estimates_counts_coverage_and_shows_date_range(self):
        alpha = self.variant("tcg-001", "Alpha")
        bravo = self.variant("tcg-002", "Bravo")
        charlie = self.variant("tcg-003", "Charlie")
        demo = self.variant("demo-004", "Demo Dan", is_demo=True)

        self.price(alpha, Decimal("2.50"), datetime.date(2026, 11, 20))
        self.price(bravo, Decimal("40.00"), datetime.date(2026, 12, 2), company="PSA", grade="10")
        self.price(charlie, None, None)  # checked, but no price
        self.price(demo, Decimal("18.40"), datetime.date(2026, 10, 1), is_demo=True)

        self.entry(alpha, 3)  # 3 × $2.50 = $7.50
        self.entry(bravo, 1, company="PSA", grade="10")  # 1 × $40.00 = $40.00
        self.entry(alpha, 2, company="CGC", grade="9")  # no CGC 9 estimate: left out
        self.entry(charlie, 1)  # no price: left out
        self.entry(demo, 2)  # demo price: never in the real total
        # Another collector's copies never count.
        other = User.objects.create_user(username="usopp", password="x")
        self.entry(bravo, 5, company="PSA", grade="10", owner=other)

        # The total covers the whole collection, so search and sort don't change it.
        for params in [{}, {"q": "alpha", "sort": "price_high"}, {"sort": "name_za"}]:
            with self.subTest(params=params):
                page = self.client.get(reverse("collection:index"), params)
                self.assertContains(
                    page, "Estimated collection value: $47.50 based on 4 of 9 copies"
                )
                self.assertContains(page, "Price dates: 2026-11-20 to 2026-12-02")
                # $84.30 would mean the demo copies were counted.
                self.assertNotContains(page, "$84.30")


def shown_names(page):
    """The card names on My Collection, in the order they are shown."""
    return re.findall(r'class="card-name">([^<]+)<', page.content.decode())


class FiveEntryCollectionTestCase(TestCase):
    """Five live entries for `nami`, one copy each, added in this order:
    Cheap Cora $1.00, Unpriced Uma (no price), Pricey Pell $9.00,
    Graded Gus PSA 9 (only an Ungraded $50.00, so unpriced), Middle Mo $5.00."""

    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(self.owner)

        def add(provider_id, name, number, price, *, company=UNGRADED, grade=""):
            variant = make_variant(
                provider="tcgapi", provider_id=provider_id, name=name, number=number, is_demo=False
            )
            if price is not None:
                PriceEstimate.objects.create(variant=variant, price=Decimal(price), source="tcgapi")
            CollectionEntry.objects.create(
                owner=self.owner, variant=variant, grading_company=company, grade=grade, quantity=1
            )

        add("t1", "Cheap Cora", "OP97-001", "1.00")
        add("t2", "Unpriced Uma", "OP97-004", None)
        add("t3", "Pricey Pell", "OP97-002", "9.00")
        # Graded with only an Ungraded $50.00 estimate: unpriced at its own grade.
        add("t4", "Graded Gus", "OP97-005", "50.00", company="PSA", grade="9")
        add("t5", "Middle Mo", "ST97-003", "5.00")

    def get(self, **params):
        return self.client.get(reverse("collection:index"), params)


class PriceSortWithSearchTests(FiveEntryCollectionTestCase):
    """Phase 6, TDD behavior 2: price sorts keep unpriced entries last, and combine with search."""

    def test_price_sorts_put_unpriced_last_and_keep_the_search(self):
        # Unpriced entries go last in both directions, A–Z among themselves.
        self.assertEqual(
            shown_names(self.get(sort="price_high")),
            ["Pricey Pell", "Middle Mo", "Cheap Cora", "Graded Gus", "Unpriced Uma"],
        )
        self.assertEqual(
            shown_names(self.get(sort="price_low")),
            ["Cheap Cora", "Middle Mo", "Pricey Pell", "Graded Gus", "Unpriced Uma"],
        )

        # Search by number, then sort: the filter stays, and the form keeps both choices.
        page = self.get(q="op97", sort="price_low")
        self.assertEqual(
            shown_names(page), ["Cheap Cora", "Pricey Pell", "Graded Gus", "Unpriced Uma"]
        )
        self.assertContains(page, 'name="q" value="op97"')
        self.assertContains(page, '<option value="price_low" selected>')

        # Search by name, case-insensitive.
        self.assertEqual(shown_names(self.get(q="PELL", sort="price_high")), ["Pricey Pell"])


def wear_by_entry(page):
    """Each poster's wear styles, keyed by entry pk: every style attribute in its tile."""
    tiles = re.findall(
        r'<li class="poster-wrap" id="entry-(\d+)"(.*?)</li>', page.content.decode(), re.S
    )
    return {int(pk): tuple(re.findall(r'style="([^"]*)"', tile)) for pk, tile in tiles}


class PosterWearTests(FiveEntryCollectionTestCase):
    """Phase 6, TDD behavior 3: each poster's wear follows its entry around the grid."""

    def test_wear_stays_with_each_entry_across_search_sort_and_new_cards(self):
        default = wear_by_entry(self.get())
        self.assertEqual(len(default), 5)
        # Every poster has a worn edge, and no two posters wear the same way.
        for wear in default.values():
            self.assertRegex(wear[0], r"^--edge: \S")
        self.assertEqual(len(set(default.values())), 5)

        # Sorting and searching move posters around, but each keeps its wear.
        for params in [
            {"sort": "price_high"},
            {"sort": "name_za"},
            {"sort": "oldest"},
            {"q": "op97", "sort": "price_low"},
        ]:
            with self.subTest(params=params):
                shown = wear_by_entry(self.get(**params))
                self.assertTrue(shown)
                for pk, wear in shown.items():
                    self.assertEqual(wear, default[pk])

        # Adding a card doesn't change the wear of the posters already there.
        newcomer = make_variant(
            provider="tcgapi", provider_id="t6", name="Aaron Newcomer", number="OP97-006"
        )
        CollectionEntry.objects.create(owner=self.owner, variant=newcomer, quantity=1)
        after = wear_by_entry(self.get())
        self.assertEqual({pk: after[pk] for pk in default}, default)


class OtherSortsAndSearchTests(FiveEntryCollectionTestCase):
    def test_each_remaining_sort_option_and_the_default(self):
        newest = ["Middle Mo", "Graded Gus", "Pricey Pell", "Unpriced Uma", "Cheap Cora"]
        name_az = ["Cheap Cora", "Graded Gus", "Middle Mo", "Pricey Pell", "Unpriced Uma"]
        cases = {
            "": newest,  # Newest added is the default
            "newest": newest,
            "oldest": list(reversed(newest)),
            "name_az": name_az,
            "name_za": list(reversed(name_az)),
            "nonsense": newest,  # an unknown sort falls back to the default
        }
        for sort, expected in cases.items():
            with self.subTest(sort=sort):
                page = self.get(sort=sort)
                self.assertEqual(shown_names(page), expected)
        self.assertContains(self.get(sort="nonsense"), '<option value="newest" selected>')

    def test_search_by_number_and_a_search_with_no_matches(self):
        page = self.get(q="st97-003")
        self.assertEqual(shown_names(page), ["Middle Mo"])
        self.assertContains(page, "Showing 1 of 5 entries")

        page = self.get(q="zzz", sort="name_az")
        self.assertEqual(shown_names(page), [])
        self.assertContains(page, "No cards in your collection match “zzz”.")
        self.assertContains(page, 'href="/collection/?sort=name_az"')
        # The total and the controls still show, because the collection isn't empty.
        self.assertContains(page, "Estimated collection value: $15.00 based on 3 of 5 copies")
        self.assertContains(page, 'name="q" value="zzz"')

    def test_search_text_is_escaped_and_never_shows_other_collectors_cards(self):
        other = User.objects.create_user(username="usopp", password="x")
        variant = make_variant(provider="tcgapi", provider_id="o1", name="Cheap Cousin")
        CollectionEntry.objects.create(owner=other, variant=variant, quantity=1)

        self.assertEqual(shown_names(self.get(q="cheap")), ["Cheap Cora"])
        page = self.get(q="<b>x</b>")
        self.assertNotContains(page, "<b>x</b>")
        self.assertContains(page, escape("<b>x</b>"))


def page_links(page):
    """The query string of each link in the pagination nav, keyed by its text."""
    nav = re.search(r'<nav class="pagination".*?</nav>', page.content.decode(), re.S)
    if nav is None:
        return {}
    return {
        text.strip(): urllib.parse.parse_qs(query.replace("&amp;", "&"))
        for query, text in re.findall(r'<a href="\?([^"]*)"[^>]*>([^<]+)</a>', nav.group(0))
    }


class PaginationTests(TotalTestCase):
    """My Collection shows 12 entries a page, after search and sort."""

    def setUp(self):
        super().setUp()
        # 13 "Crew" entries, $1.00 each, added Crew 01 first, plus one Zoro that
        # a "crew" search leaves out: 14 entries and 14 priced copies in all.
        for n in range(1, 14):
            variant = self.variant(f"tcg-{n:03}", f"Crew {n:02}")
            self.price(variant, Decimal("1.00"), datetime.date(2026, 12, 1))
            self.entry(variant, 1)
        zoro = self.variant("tcg-099", "Zoro")
        self.price(zoro, Decimal("10.00"), datetime.date(2026, 12, 1))
        self.entry(zoro, 1)

    def get(self, **params):
        return self.client.get(reverse("collection:index"), params)

    def test_pages_hold_twelve_entries_in_the_searched_and_sorted_order(self):
        crew_az = [f"Crew {n:02}" for n in range(1, 14)]

        page = self.get(q="crew", sort="name_az")
        self.assertEqual(shown_names(page), crew_az[:12])
        self.assertContains(page, "Showing 1–12 of 13 matching entries · 14 in your collection")
        self.assertContains(page, "Page 1 of 2")

        page = self.get(q="crew", sort="name_az", page=2)
        self.assertEqual(shown_names(page), crew_az[12:])
        self.assertContains(page, "Page 2 of 2")

        # Sort applies to the whole match list before it's split into pages.
        page = self.get(q="crew", sort="name_za", page=2)
        self.assertEqual(shown_names(page), ["Crew 01"])

        # Without a search, all 14 entries are paged, newest first.
        page = self.get()
        self.assertEqual(shown_names(page)[:2], ["Zoro", "Crew 13"])
        self.assertEqual(len(shown_names(page)), 12)
        self.assertContains(page, "Showing 1–12 of 14 entries")
        self.assertEqual(shown_names(self.get(page=2)), ["Crew 02", "Crew 01"])

    def test_page_links_keep_the_search_and_sort(self):
        first = page_links(self.get(q="crew", sort="name_za"))
        self.assertEqual(
            first,
            {
                "Next": {"q": ["crew"], "sort": ["name_za"], "page": ["2"]},
                "Last": {"q": ["crew"], "sort": ["name_za"], "page": ["2"]},
            },
        )
        second = page_links(self.get(q="crew", sort="name_za", page=2))
        self.assertEqual(
            second,
            {
                "First": {"q": ["crew"], "sort": ["name_za"], "page": ["1"]},
                "Previous": {"q": ["crew"], "sort": ["name_za"], "page": ["1"]},
            },
        )
        # No search: the links carry only the sort.
        self.assertEqual(
            page_links(self.get(sort="oldest"))["Next"], {"sort": ["oldest"], "page": ["2"]}
        )

    def test_changing_search_or_sort_starts_on_page_one(self):
        page = self.get(q="crew", sort="name_az", page=2)
        # The search and sort form has no page field, so submitting it starts again
        # on page 1; the Clear search link drops the page too.
        form = re.search(
            r'<form method="get"[^>]*class="collection-controls".*?</form>',
            page.content.decode(),
            re.S,
        ).group(0)
        self.assertNotIn('name="page"', form)
        self.assertIn('href="/collection/?sort=name_az"', form)
        # What the form submits after a new sort: no page, so page 1 of the new order.
        self.assertEqual(
            shown_names(self.get(q="crew", sort="name_za")),
            [f"Crew {n:02}" for n in range(13, 1, -1)],
        )

    def test_totals_cover_the_whole_collection_on_every_page(self):
        # 13 × $1.00 + $10.00, whatever page, search or sort is shown.
        for params in [{}, {"page": 2}, {"q": "crew", "sort": "price_low", "page": 2}]:
            with self.subTest(params=params):
                self.assertContains(
                    self.get(**params),
                    "Estimated collection value: $23.00 based on 14 of 14 copies",
                )

    def test_a_page_out_of_range_or_not_a_number_shows_a_real_page(self):
        self.assertEqual(shown_names(self.get(page=99)), ["Crew 02", "Crew 01"])
        for bad in ["abc", "0", "-1", ""]:
            with self.subTest(page=bad):
                self.assertEqual(len(shown_names(self.get(page=bad))), 12)

    def test_one_page_has_no_page_nav(self):
        page = self.get(q="zoro")
        self.assertEqual(shown_names(page), ["Zoro"])
        self.assertNotContains(page, 'class="pagination"')
        self.assertContains(page, "Showing 1 of 14 entries")


class PosterTileTests(TestCase):
    def test_tile_shows_printing_grade_quantity_and_availability_in_words(self):
        owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(owner)
        variant = make_variant(
            provider="tcgapi",
            provider_id="p1",
            name="Captain Redbeard (Parallel)",
            set_name="Sea of Lanterns",
            rarity="SR",
            finish="Foil",
            is_demo=False,
        )
        CollectionEntry.objects.create(
            owner=owner, variant=variant, grading_company="PSA", grade="9.5", quantity=3
        )

        page = self.client.get(reverse("collection:index"))

        self.assertEqual(shown_names(page), ["Captain Redbeard (Parallel)"])
        self.assertContains(page, '<p class="poster-number">OP99-001</p>', html=True)
        self.assertContains(page, "Sea of Lanterns · SR · Foil")
        self.assertContains(page, '<p class="poster-grade">Grade: PSA 9.5</p>', html=True)
        self.assertContains(page, '<p class="poster-quantity">Quantity: 3</p>', html=True)
        # No trades yet (Phase 9), so every copy is free. Statuses are words, not colours.
        self.assertContains(page, '<span class="badge">0 reserved</span>', html=True)
        self.assertContains(page, '<span class="badge">3 available</span>', html=True)
        self.assertContains(page, "No graded estimate available")
        self.assertContains(page, 'aria-label="Card image not shown"')


class TotalWordingTests(TotalTestCase):
    def assertTotal(self, page, real, demo=None):
        self.assertContains(page, real)
        if demo is None:
            self.assertNotContains(page, "Demo estimate")
        else:
            self.assertContains(page, demo)

    def test_one_price_date_when_every_price_shares_it(self):
        card = self.variant("tcg-001", "Alpha")
        self.price(card, Decimal("1234.50"), datetime.date(2026, 12, 1))
        self.entry(card, 2)
        page = self.client.get(reverse("collection:index"))
        self.assertTotal(page, "Estimated collection value: $2,469.00 based on 2 of 2 copies")
        self.assertContains(page, "Price date: 2026-12-01")
        self.assertNotContains(page, "Price dates:")

    def test_no_estimate_available_when_no_copy_has_a_price(self):
        card = self.variant("tcg-001", "Alpha")
        self.price(card, None, None)
        self.entry(card, 1)
        self.entry(card, 1, company="BGS", grade="8")
        page = self.client.get(reverse("collection:index"))
        self.assertTotal(page, "Estimated collection value: No estimate available")
        self.assertNotContains(page, "$0.00")

    def test_demo_prices_get_their_own_labelled_total(self):
        demo = self.variant("demo-001", "Demo Dan", is_demo=True)
        self.price(demo, Decimal("18.40"), datetime.date(2026, 12, 1), is_demo=True)
        self.entry(demo, 2)

        # Demo only: no real estimate, and the demo total carries its label.
        page = self.client.get(reverse("collection:index"))
        self.assertTotal(
            page,
            "Estimated collection value: No estimate available",
            "Demo estimate (sample data, not market value): $36.80 based on 2 of 2 copies",
        )

        # Mixed: the real total and the demo total stay separate.
        real = self.variant("tcg-002", "Real Rita")
        self.price(real, Decimal("3.00"), datetime.date(2026, 11, 30))
        self.entry(real, 1)
        page = self.client.get(reverse("collection:index"))
        self.assertTotal(
            page,
            "Estimated collection value: $3.00 based on 1 of 3 copies",
            "Demo estimate (sample data, not market value): $36.80 based on 2 of 3 copies",
        )
        self.assertContains(page, "Price date: 2026-11-30")
        self.assertContains(page, "Price date: 2026-12-01")
        self.assertNotContains(page, "$39.80")


class MyCollectionNeverCallsProvidersTests(PricingDetailTestCase):
    def test_search_and_sort_read_saved_prices_only(self):
        self.entry_with(
            "old", price=Decimal("1.00"), checked_ago=datetime.timedelta(days=30)
        )  # long due for a refresh, which only card detail may do
        self.entry_with("unchecked")
        with mock.patch("catalog.providers.urllib.request.urlopen") as urlopen:
            for params in [{}, {"sort": "price_high"}, {"q": "old", "sort": "name_za"}]:
                self.assertEqual(
                    self.client.get(reverse("collection:index"), params).status_code, 200
                )
        self.assertEqual(self.fake.calls, [])
        urlopen.assert_not_called()

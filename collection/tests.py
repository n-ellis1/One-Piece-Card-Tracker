import base64
import datetime
import io
import logging
import struct
import time
import urllib.error
import zlib
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from PIL import Image

from catalog import demo_scans
from catalog import tests as catalog_tests
from catalog.models import CardVariant, PriceEstimate
from catalog.pricing import PriceQuote
from catalog.providers import ProviderError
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
        self.assertContains(response, "<strong>Quantity:</strong> 1", html=True)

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
        self.assertContains(page, "$4.20", count=1)
        self.assertContains(page, "Pricing data via TCG API, as of 2026-11-01")
        self.assertContains(page, "No price estimate available", count=1)
        self.assertContains(page, "No graded estimate available", count=1)
        self.assertContains(page, f'href="{reverse("collection:detail", args=[priced.pk])}"')

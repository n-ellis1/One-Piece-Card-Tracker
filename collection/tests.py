import time
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalog.models import CardVariant

from .grades import UNGRADED
from .models import CollectionEntry
from .selection import SELECTION_MAX_AGE
from .views import EXPIRED_MESSAGE, INVALID_MESSAGE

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

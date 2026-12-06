from unittest import mock

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from collection.grades import UNGRADED
from collection.models import CollectionEntry
from collection.tests import make_variant, message_texts

from .models import Listing

User = get_user_model()


class ListingTestCase(TestCase):
    """Shared setup for listing tests. It has no tests of its own."""

    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.client.force_login(self.owner)
        self.variant = make_variant()

    def make_entry(self, quantity=1, owner=None, company=UNGRADED, grade=""):
        return CollectionEntry.objects.create(
            owner=owner or self.owner,
            variant=self.variant,
            grading_company=company,
            grade=grade,
            quantity=quantity,
        )

    def list_entry(self, entry):
        return self.client.post(reverse("trading:create"), {"entry": entry.pk}, follow=True)


class CreateListingTests(ListingTestCase):
    def test_a_listing_needs_a_free_copy_and_an_entry_has_at_most_one_open_listing(self):
        """Phase 7, TDD behavior 1."""
        only_copy = self.make_entry(quantity=1)

        # Listing your only copy works, and the listing keeps its own printing and grade.
        response = self.list_entry(only_copy)

        self.assertIn("Listed Captain Redbeard (Ungraded) for trade.", message_texts(response))
        listing = Listing.objects.get()
        self.assertEqual(
            (listing.owner, listing.variant, listing.grading_company, listing.grade),
            (self.owner, self.variant, UNGRADED, ""),
        )
        self.assertEqual((listing.entry, listing.status), (only_copy, Listing.OPEN))

        # A second listing of the same entry is refused and writes nothing.
        response = self.list_entry(only_copy)

        self.assertIn(
            "Captain Redbeard (Ungraded) already has an open listing. Nothing was listed.",
            message_texts(response),
        )
        self.assertEqual(Listing.objects.count(), 1)

        # An entry with zero free copies (all reserved, once trades exist in
        # Phase 9) can't be listed, and nothing is written.
        reserved = self.make_entry(quantity=1, company="PSA", grade="10")
        with mock.patch("trading.services.free_copies", return_value=0):
            response = self.list_entry(reserved)

        self.assertIn(
            "Captain Redbeard (PSA 10) has no free copy to list. Nothing was listed.",
            message_texts(response),
        )
        self.assertFalse(Listing.objects.filter(entry=reserved).exists())
        self.assertEqual(Listing.objects.count(), 1)


class CloseListingTests(ListingTestCase):
    def close(self, listing):
        return self.client.post(reverse("trading:close", args=[listing.pk]), follow=True)

    def test_only_the_owner_can_close_a_listing_and_a_closed_listing_stays_closed(self):
        """Phase 7, TDD behavior 2."""
        entry = self.make_entry(quantity=1)
        self.list_entry(entry)
        listing = Listing.objects.get()

        # Another collector can't close it: a 404, and the listing stays open.
        other = User.objects.create_user(username="usopp", password="x")
        self.client.force_login(other)
        response = self.client.post(reverse("trading:close", args=[listing.pk]))

        self.assertEqual(response.status_code, 404)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.OPEN)

        # The owner closes it: open to closed, recorded as closed by the owner.
        self.client.force_login(self.owner)
        response = self.close(listing)

        self.assertIn(
            "Closed your listing for Captain Redbeard (Ungraded).", message_texts(response)
        )
        listing.refresh_from_db()
        self.assertEqual(
            (listing.status, listing.closed_reason), (Listing.CLOSED, Listing.OWNER_CLOSED)
        )
        self.assertIsNotNone(listing.closed_at)
        closed_at = listing.closed_at

        # Closing it again is refused and changes nothing.
        response = self.close(listing)

        self.assertIn("That listing is already closed. Nothing changed.", message_texts(response))
        listing.refresh_from_db()
        self.assertEqual(
            (listing.status, listing.closed_reason, listing.closed_at),
            (Listing.CLOSED, Listing.OWNER_CLOSED, closed_at),
        )

        # With a free copy, the owner can list the card again. That makes a new
        # listing; the closed one stays closed.
        self.list_entry(entry)

        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.CLOSED)
        new_listing = Listing.objects.exclude(pk=listing.pk).get()
        self.assertEqual((new_listing.entry, new_listing.status), (entry, Listing.OPEN))


class LastCopyRemovalTests(ListingTestCase):
    def remove(self, entry, count=1):
        return self.client.post(
            reverse("collection:remove", args=[entry.pk]), {"count": count}, follow=True
        )

    def test_removing_the_last_copy_closes_the_open_listing_but_one_of_several_does_not(self):
        """Phase 7, TDD behavior 3."""
        entry = self.make_entry(quantity=2)
        self.list_entry(entry)
        listing = Listing.objects.get()

        # One of two copies removed: the listing stays open and still points at the entry.
        response = self.remove(entry)

        self.assertIn(
            "Removed 1 copy of Captain Redbeard (Ungraded). You now have 1.",
            message_texts(response),
        )
        listing.refresh_from_db()
        self.assertEqual((listing.status, listing.entry), (Listing.OPEN, entry))

        # The last copy removed: the entry is deleted and the listing closes as
        # "card no longer available", keeping its own printing and grade.
        response = self.remove(entry)

        self.assertIn(
            "Removed 1 copy of Captain Redbeard (Ungraded). It's no longer in your "
            "collection. Your listing for it has closed: card no longer available.",
            message_texts(response),
        )
        self.assertFalse(CollectionEntry.objects.filter(pk=entry.pk).exists())
        listing.refresh_from_db()
        self.assertEqual(
            (listing.status, listing.closed_reason), (Listing.CLOSED, Listing.UNAVAILABLE)
        )
        self.assertIsNotNone(listing.closed_at)
        self.assertEqual(
            (listing.entry, listing.variant, listing.grading_company, listing.grade),
            (None, self.variant, UNGRADED, ""),
        )

        # The owner's listing page says why it closed.
        response = self.client.get(reverse("trading:detail", args=[listing.pk]))

        self.assertContains(response, "Closed: card no longer available")
        self.assertContains(response, "Captain Redbeard")

    def test_removing_the_last_copy_of_an_unlisted_entry_adds_no_listing_sentence(self):
        entry = self.make_entry(quantity=1)

        response = self.remove(entry)

        self.assertIn(
            "Removed 1 copy of Captain Redbeard (Ungraded). It's no longer in your collection.",
            message_texts(response),
        )

    def test_a_listing_closed_by_the_owner_stays_owner_closed_when_the_last_copy_goes(self):
        entry = self.make_entry(quantity=1)
        self.list_entry(entry)
        listing = Listing.objects.get()
        self.client.post(reverse("trading:close", args=[listing.pk]))

        response = self.remove(entry)

        self.assertIn(
            "Removed 1 copy of Captain Redbeard (Ungraded). It's no longer in your collection.",
            message_texts(response),
        )
        listing.refresh_from_db()
        self.assertEqual(
            (listing.status, listing.closed_reason), (Listing.CLOSED, Listing.OWNER_CLOSED)
        )


class ListingDatabaseRuleTests(ListingTestCase):
    def listing(self, entry, status=Listing.OPEN, **fields):
        return Listing.objects.create(
            owner=self.owner,
            variant=self.variant,
            grading_company=entry.grading_company,
            grade=entry.grade,
            entry=entry,
            status=status,
            **fields,
        )

    def test_the_database_allows_one_open_or_in_trade_listing_per_entry(self):
        entry = self.make_entry()
        self.listing(entry, status=Listing.CLOSED, closed_reason=Listing.OWNER_CLOSED)
        self.listing(entry)  # a closed listing doesn't hold the slot

        for status in (Listing.OPEN, Listing.IN_TRADE):
            with self.subTest(status=status), self.assertRaises(IntegrityError):
                with transaction.atomic():
                    self.listing(entry, status=status)

    def test_the_database_refuses_a_grade_that_does_not_match_the_company(self):
        entry = self.make_entry()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Listing.objects.create(
                owner=self.owner, variant=self.variant, grading_company="PSA", grade="", entry=entry
            )

    def test_closing_an_in_trade_listing_is_refused_and_changes_nothing(self):
        listing = self.listing(self.make_entry(), status=Listing.IN_TRADE)

        response = self.client.post(reverse("trading:close", args=[listing.pk]), follow=True)

        self.assertIn(
            "That listing is in trade and can't be closed. Nothing changed.",
            message_texts(response),
        )
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.IN_TRADE)


class CreateListingAccessTests(ListingTestCase):
    def test_another_collectors_entry_or_a_missing_one_is_a_404_and_writes_nothing(self):
        other = User.objects.create_user(username="usopp", password="x")
        theirs = self.make_entry(owner=other)

        for value in (theirs.pk, 99999, "abc", ""):
            with self.subTest(entry=value):
                response = self.client.post(reverse("trading:create"), {"entry": value})
                self.assertEqual(response.status_code, 404)
        self.assertFalse(Listing.objects.exists())

    def test_a_graded_entry_is_listed_at_its_grade(self):
        self.list_entry(self.make_entry(company="PSA", grade="9.5"))

        listing = Listing.objects.get()
        self.assertEqual((listing.grading_company, listing.grade), ("PSA", "9.5"))
        self.assertEqual(listing.grade_label, "PSA 9.5")

    def test_create_and_close_are_post_only_csrf_protected_and_need_sign_in(self):
        entry = self.make_entry()
        self.list_entry(entry)
        listing = Listing.objects.get()
        create_url = reverse("trading:create")
        close_url = reverse("trading:close", args=[listing.pk])

        self.assertEqual(self.client.get(create_url, {"entry": entry.pk}).status_code, 405)
        self.assertEqual(self.client.get(close_url).status_code, 405)

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.post(close_url).status_code, 403)

        self.client.logout()
        for url in (create_url, close_url):
            with self.subTest(url=url):
                response = self.client.post(url, {"entry": entry.pk})
                self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

        listing.refresh_from_db()
        self.assertEqual((listing.status, Listing.objects.count()), (Listing.OPEN, 1))


class BrowseListingsTests(ListingTestCase):
    def setUp(self):
        super().setUp()
        self.other = User.objects.create_user(username="usopp", password="x")
        self.parallel = make_variant(
            provider_id="demo-op99-001-p", name="Captain Redbeard (Parallel)"
        )
        self.sniper = make_variant(
            provider_id="demo-st99-001", name="Sniper King", number="ST99-001"
        )
        # Nami lists two cards and keeps a third private.
        for variant, company, grade in [
            (self.variant, UNGRADED, ""),
            (self.parallel, "PSA", "10"),
        ]:
            entry = CollectionEntry.objects.create(
                owner=self.owner, variant=variant, grading_company=company, grade=grade, quantity=3
            )
            self.list_entry(entry)
        CollectionEntry.objects.create(
            owner=self.owner, variant=self.sniper, grading_company=UNGRADED, grade="", quantity=7
        )
        # A closed listing never shows up in the browse list.
        closed_entry = CollectionEntry.objects.create(
            owner=self.owner, variant=self.sniper, grading_company="CGC", grade="8", quantity=1
        )
        self.list_entry(closed_entry)
        self.closed = Listing.objects.get(entry=closed_entry)
        self.client.post(reverse("trading:close", args=[self.closed.pk]))
        # A fresh client, so Nami's pending messages can't leak into Usopp's pages.
        self.client = Client()
        self.client.force_login(self.other)

    def browse(self, query=None):
        params = {"q": query} if query is not None else {}
        return self.client.get(reverse("trading:index"), params)

    def shown(self, response):
        return [(item.variant.name, item.grade_label) for item in response.context["listings"]]

    def test_browse_and_detail_need_sign_in(self):
        self.client.logout()
        listing = Listing.objects.filter(status=Listing.OPEN).first()
        for url in (reverse("trading:index"), reverse("trading:detail", args=[listing.pk])):
            with self.subTest(url=url):
                self.assertRedirects(
                    self.client.get(url), f"{reverse('accounts:login')}?next={url}"
                )

    def test_browse_shows_open_listings_with_printing_grade_and_username_only(self):
        response = self.browse()

        self.assertCountEqual(
            self.shown(response),
            [("Captain Redbeard", "Ungraded"), ("Captain Redbeard (Parallel)", "PSA 10")],
        )
        self.assertContains(response, "Listed by:</strong> nami", count=2)
        # Nothing else from Nami's collection: not the unlisted card, the closed
        # listing or any quantity.
        self.assertNotContains(response, "Sniper King")
        self.assertNotContains(response, "Quantity")

    def test_search_by_name_or_number_ignoring_case(self):
        self.assertEqual(
            self.shown(self.browse("parallel")), [("Captain Redbeard (Parallel)", "PSA 10")]
        )
        self.assertCountEqual(
            self.shown(self.browse("op99-001")),
            [("Captain Redbeard", "Ungraded"), ("Captain Redbeard (Parallel)", "PSA 10")],
        )
        response = self.browse("ST99")
        self.assertEqual(self.shown(response), [])
        self.assertContains(response, "No open listings match")

    def test_another_collector_sees_an_open_listing_without_a_close_button(self):
        listing = Listing.objects.get(variant=self.parallel)

        response = self.client.get(reverse("trading:detail", args=[listing.pk]))

        self.assertContains(response, "Captain Redbeard (Parallel)")
        self.assertContains(response, "PSA 10")
        self.assertContains(response, "nami")
        self.assertNotContains(response, "Close this listing")
        self.assertNotContains(response, "Quantity")
        self.assertNotContains(response, "Sniper King")

    def test_a_closed_listing_is_a_404_for_others_but_the_owner_still_sees_it(self):
        url = reverse("trading:detail", args=[self.closed.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(reverse("trading:detail", args=[99999])).status_code, 404)

        self.client.force_login(self.owner)
        response = self.client.get(url)

        self.assertContains(response, "Closed by the owner")
        self.assertNotContains(response, "Close this listing")

    def test_your_listings_shows_only_your_own_listings_with_their_status(self):
        response = self.browse()
        self.assertEqual(list(response.context["my_listings"]), [])
        self.assertContains(response, "You haven't listed any cards.")

        self.client.force_login(self.owner)
        response = self.browse()

        self.assertEqual(len(response.context["my_listings"]), 3)
        self.assertContains(response, "Closed by the owner")


class ListingControlTests(ListingTestCase):
    """The List for trade control on My Collection tiles and card detail."""

    def pages(self, entry):
        return [
            self.client.get(reverse("collection:index")),
            self.client.get(reverse("collection:detail", args=[entry.pk])),
        ]

    def test_an_entry_with_a_free_copy_and_no_listing_offers_list_for_trade(self):
        entry = self.make_entry()
        for response in self.pages(entry):
            self.assertContains(response, f'action="{reverse("trading:create")}"')
            self.assertContains(response, f'name="entry" value="{entry.pk}"')

    def test_an_entry_with_an_active_listing_links_to_it_instead(self):
        entry = self.make_entry()
        self.list_entry(entry)
        listing = Listing.objects.get()

        for response in self.pages(entry):
            self.assertContains(response, reverse("trading:detail", args=[listing.pk]))
            self.assertContains(response, "Listed for trade (open)")
            self.assertNotContains(response, f'action="{reverse("trading:create")}"')

    def test_no_free_copy_and_no_listing_hides_the_button(self):
        entry = self.make_entry()
        with mock.patch("collection.views.free_copies", return_value=0):
            for response in self.pages(entry):
                self.assertNotContains(response, f'action="{reverse("trading:create")}"')
                self.assertNotContains(response, "Listed for trade")

    def test_a_closed_listing_no_longer_counts_so_the_button_returns(self):
        entry = self.make_entry()
        self.list_entry(entry)
        self.client.post(reverse("trading:close", args=[Listing.objects.get().pk]))

        for response in self.pages(entry):
            self.assertContains(response, f'action="{reverse("trading:create")}"')
            self.assertNotContains(response, "Listed for trade")

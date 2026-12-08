import contextlib
import datetime
import logging
import threading
import time
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalog.models import PriceEstimate
from collection.availability import free_copies
from collection.grades import UNGRADED
from collection.models import CollectionEntry
from collection.tests import (
    live_thumbnails,
    make_variant,
    message_texts,
    tcgplayer_image,
    tcgplayer_link,
)

from .models import Listing, Offer, Trade, TradeMessage
from .services import (
    OfferRefused,
    accept_offer,
    confirm_receipt,
    make_offer,
    mark_sent,
    participant_trades,
)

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

    def test_your_own_listings_show_only_under_your_listings_not_under_browse(self):
        usopps = CollectionEntry.objects.create(owner=self.other, variant=self.sniper, quantity=1)
        self.list_entry(usopps)
        self.client.force_login(self.owner)

        response = self.browse()

        # Browse holds only other collectors' open listings.
        self.assertEqual(self.shown(response), [("Sniper King", "Ungraded")])
        browse = section(response, "open-heading")
        self.assertIn("Browse other collectors' listings", browse)
        self.assertIn("Listed by:</strong> usopp", browse)
        self.assertNotIn("Captain Redbeard", browse)
        # Nami's own listings are under Your listings, which comes first.
        mine = section(response, "mine-heading")
        self.assertIn("Captain Redbeard (Parallel)", mine)
        html = response.content.decode()
        self.assertLess(html.index("mine-heading"), html.index("open-heading"))
        # Searching never brings her own listings back into Browse.
        self.assertEqual(self.shown(self.browse("redbeard")), [])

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


class OfferTestCase(TestCase):
    """Shared setup for offer tests. It has no tests of its own.

    Nami lists one Ungraded Captain Redbeard. Usopp owns one Ungraded Sniper
    King to offer. Each collector has their own client, so messages never
    carry over between them.
    """

    def setUp(self):
        self.owner = User.objects.create_user(username="nami", password="x")
        self.maker = User.objects.create_user(username="usopp", password="x")
        self.variant = make_variant()
        self.sniper = make_variant(
            provider_id="demo-st99-001", name="Sniper King", number="ST99-001"
        )
        self.owner_client = Client()
        self.owner_client.force_login(self.owner)
        self.maker_client = Client()
        self.maker_client.force_login(self.maker)
        self.listed_entry = self.make_entry(self.owner, self.variant)
        self.listing = self.make_listing(self.listed_entry)
        self.offered_entry = self.make_entry(self.maker, self.sniper)

    def make_entry(self, owner, variant, quantity=1, company=UNGRADED, grade=""):
        return CollectionEntry.objects.create(
            owner=owner, variant=variant, grading_company=company, grade=grade, quantity=quantity
        )

    def make_listing(self, entry):
        return Listing.objects.create(
            owner=entry.owner,
            variant=entry.variant,
            grading_company=entry.grading_company,
            grade=entry.grade,
            entry=entry,
        )

    def offer(self, client, listing, entry):
        return client.post(
            reverse("trading:make_offer", args=[listing.pk]), {"entry": entry.pk}, follow=True
        )


class MakeOfferTests(OfferTestCase):
    def test_an_offer_needs_a_free_copy_of_your_own_card_on_someone_elses_listing_once(self):
        """Phase 8, TDD behaviour 1."""
        # Usopp offers his only Sniper King on Nami's listing. The offer keeps
        # its own printing, grade and maker, and is pending.
        response = self.offer(self.maker_client, self.listing, self.offered_entry)

        self.assertIn(
            "Offered Sniper King (Ungraded) for Captain Redbeard (Ungraded).",
            message_texts(response),
        )
        offer = Offer.objects.get()
        self.assertEqual(
            (offer.listing, offer.maker, offer.variant, offer.grading_company, offer.grade),
            (self.listing, self.maker, self.sniper, UNGRADED, ""),
        )
        self.assertEqual((offer.entry, offer.status), (self.offered_entry, Offer.PENDING))

        # A second pending offer on the same listing is refused, even with a
        # different card, and nothing is written.
        other_card = self.make_entry(self.maker, self.sniper, company="PSA", grade="9")
        response = self.offer(self.maker_client, self.listing, other_card)

        self.assertIn(
            "You already have a pending offer on this listing. Withdraw it to make a "
            "different offer. Nothing was offered.",
            message_texts(response),
        )
        self.assertEqual(Offer.objects.count(), 1)

        # Nami can't offer on her own listing.
        own_card = self.make_entry(self.owner, self.sniper)
        response = self.offer(self.owner_client, self.listing, own_card)

        self.assertIn(
            "You can't make an offer on your own listing. Nothing was offered.",
            message_texts(response),
        )
        self.assertEqual(Offer.objects.count(), 1)

        # An entry with zero free copies (all reserved, once trades exist in
        # Phase 9) can't be offered, even on a different listing.
        second_listing = self.make_listing(
            self.make_entry(self.owner, self.variant, company="CGC", grade="8")
        )
        with mock.patch("trading.services.free_copies", return_value=0):
            response = self.offer(self.maker_client, second_listing, other_card)

        self.assertIn(
            "Sniper King (PSA 9) has no free copy to offer. Nothing was offered.",
            message_texts(response),
        )
        self.assertFalse(Offer.objects.filter(listing=second_listing).exists())
        self.assertEqual(Offer.objects.count(), 1)


class MakeOfferAccessTests(OfferTestCase):
    def test_offering_someone_elses_entry_or_a_missing_one_is_a_404_and_creates_nothing(self):
        # Nami's own Captain Redbeard entry, offered by Usopp on a third collector's listing.
        zoro = User.objects.create_user(username="zoro", password="x")
        zoro_listing = self.make_listing(self.make_entry(zoro, self.sniper))
        url = reverse("trading:make_offer", args=[zoro_listing.pk])

        for value in (self.listed_entry.pk, 99999, "abc", ""):
            with self.subTest(entry=value):
                response = self.maker_client.post(url, {"entry": value})
                self.assertEqual(response.status_code, 404)
        self.assertFalse(Offer.objects.exists())

    def test_offering_on_a_missing_listing_is_a_404_and_creates_nothing(self):
        url = reverse("trading:make_offer", args=[99999])

        response = self.maker_client.post(url, {"entry": self.offered_entry.pk})

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Offer.objects.exists())

    def test_offering_on_a_closed_listing_is_refused_and_creates_nothing(self):
        self.owner_client.post(reverse("trading:close", args=[self.listing.pk]))

        response = self.offer(self.maker_client, self.listing, self.offered_entry)

        self.assertIn(
            "That listing is no longer open. Nothing was offered.", message_texts(response)
        )
        self.assertFalse(Offer.objects.exists())

    def test_making_an_offer_is_post_only_csrf_protected_and_needs_sign_in(self):
        url = reverse("trading:make_offer", args=[self.listing.pk])
        data = {"entry": self.offered_entry.pk}

        self.assertEqual(self.maker_client.get(url, data).status_code, 405)

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.maker)
        self.assertEqual(client.post(url, data).status_code, 403)

        response = Client().post(url, data)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")
        self.assertFalse(Offer.objects.exists())

    def test_a_graded_entry_is_offered_at_its_grade(self):
        graded = self.make_entry(self.maker, self.sniper, company="BGS", grade="9.5")

        self.offer(self.maker_client, self.listing, graded)

        offer = Offer.objects.get()
        self.assertEqual(
            (offer.grading_company, offer.grade, offer.grade_label), ("BGS", "9.5", "BGS 9.5")
        )


class WithdrawAndDeclineTests(OfferTestCase):
    def withdraw(self, client, offer):
        return client.post(reverse("trading:withdraw_offer", args=[offer.pk]), follow=True)

    def decline(self, client, offer):
        return client.post(reverse("trading:decline_offer", args=[offer.pk]), follow=True)

    def assert_status(self, offer, status, reason=""):
        offer.refresh_from_db()
        self.assertEqual((offer.status, offer.decline_reason), (status, reason))

    def test_only_the_maker_withdraws_only_the_owner_declines_and_only_from_pending(self):
        """Phase 8, TDD behaviour 2."""
        self.offer(self.maker_client, self.listing, self.offered_entry)
        offer = Offer.objects.get()
        zoro = Client()
        zoro.force_login(User.objects.create_user(username="zoro", password="x"))

        # The wrong roles get a 404, and the offer stays pending: the owner
        # can't withdraw, the maker can't decline, and a third collector can do neither.
        for client, action in [
            (self.owner_client, "trading:withdraw_offer"),
            (self.maker_client, "trading:decline_offer"),
            (zoro, "trading:withdraw_offer"),
            (zoro, "trading:decline_offer"),
        ]:
            with self.subTest(action=action):
                response = client.post(reverse(action, args=[offer.pk]))
                self.assertEqual(response.status_code, 404)
        self.assert_status(offer, Offer.PENDING)

        # The listing owner declines: pending to declined, by the owner.
        response = self.decline(self.owner_client, offer)

        self.assertIn("Declined usopp's offer of Sniper King (Ungraded).", message_texts(response))
        self.assert_status(offer, Offer.DECLINED, Offer.OWNER_DECLINED)
        self.assertIsNotNone(offer.resolved_at)
        resolved_at = offer.resolved_at

        # Neither a repeat decline nor a late withdraw changes a declined offer.
        response = self.decline(self.owner_client, offer)
        self.assertIn("That offer is no longer pending. Nothing changed.", message_texts(response))
        response = self.withdraw(self.maker_client, offer)
        self.assertIn("That offer is no longer pending. Nothing changed.", message_texts(response))
        self.assert_status(offer, Offer.DECLINED, Offer.OWNER_DECLINED)
        self.assertEqual(offer.resolved_at, resolved_at)

        # With no pending offer left, the maker can offer again, then withdraw it.
        self.offer(self.maker_client, self.listing, self.offered_entry)
        second = Offer.objects.get(status=Offer.PENDING)

        response = self.withdraw(self.maker_client, second)

        self.assertIn(
            "Withdrew your offer of Sniper King (Ungraded) for Captain Redbeard (Ungraded).",
            message_texts(response),
        )
        self.assert_status(second, Offer.WITHDRAWN)
        self.assertIsNotNone(second.resolved_at)

        # The owner can't decline a withdrawn offer.
        response = self.decline(self.owner_client, second)
        self.assertIn("That offer is no longer pending. Nothing changed.", message_texts(response))
        self.assert_status(second, Offer.WITHDRAWN)


class LastCopyOfferTests(OfferTestCase):
    def remove(self, entry):
        return self.maker_client.post(
            reverse("collection:remove", args=[entry.pk]), {"count": 1}, follow=True
        )

    def test_the_last_copy_closes_the_listing_and_every_pending_offer_that_needs_it(self):
        """Phase 8, TDD behaviour 3."""
        # Usopp's Sniper King (2 copies) is both listed by him and offered on
        # Nami's listing. Zoro has offered on Usopp's listing. Usopp has also
        # offered a different card on a second listing of Nami's.
        sniper = self.offered_entry
        CollectionEntry.objects.filter(pk=sniper.pk).update(quantity=2)
        usopp_listing = self.make_listing(sniper)
        self.offer(self.maker_client, self.listing, sniper)
        offer_out = Offer.objects.get(listing=self.listing)

        zoro = Client()
        zoro.force_login(User.objects.create_user(username="zoro", password="x"))
        zoro_card = self.make_entry(User.objects.get(username="zoro"), self.variant)
        self.offer(zoro, usopp_listing, zoro_card)
        offer_in = Offer.objects.get(listing=usopp_listing)

        nami_second = self.make_listing(
            self.make_entry(self.owner, self.variant, company="PSA", grade="10")
        )
        other_card = self.make_entry(self.maker, self.variant)
        self.offer(self.maker_client, nami_second, other_card)
        unrelated = Offer.objects.get(listing=nami_second)

        def statuses():
            for item in (usopp_listing, offer_out, offer_in, unrelated, self.listing):
                item.refresh_from_db()
            return [
                usopp_listing.status,
                offer_out.status,
                offer_in.status,
                unrelated.status,
                self.listing.status,
            ]

        # One of two copies removed: the listing and every offer are left alone.
        response = self.remove(sniper)

        self.assertIn(
            "Removed 1 copy of Sniper King (Ungraded). You now have 1.", message_texts(response)
        )
        self.assertEqual(
            statuses(),
            [Listing.OPEN, Offer.PENDING, Offer.PENDING, Offer.PENDING, Listing.OPEN],
        )

        # The last copy removed: Usopp's listing, his offer with this card, and
        # Zoro's offer on that listing all close as "card no longer available".
        # His offer with another card, and Nami's listing, are untouched.
        response = self.remove(sniper)

        self.assertFalse(CollectionEntry.objects.filter(pk=sniper.pk).exists())
        self.assertEqual(
            statuses(),
            [Listing.CLOSED, Offer.CLOSED, Offer.CLOSED, Offer.PENDING, Listing.OPEN],
        )
        self.assertEqual(usopp_listing.closed_reason, Listing.UNAVAILABLE)
        for offer in (offer_out, offer_in):
            with self.subTest(offer=offer.pk):
                self.assertEqual(offer.status_label, "Closed: card no longer available")
                self.assertIsNotNone(offer.resolved_at)
        # Usopp's closed offer keeps its own printing and grade after the entry is gone.
        self.assertEqual(
            (offer_out.entry, offer_out.variant, offer_out.grading_company, offer_out.grade),
            (None, self.sniper, UNGRADED, ""),
        )
        self.assertIn(
            "Removed 1 copy of Sniper King (Ungraded). It's no longer in your collection. "
            "Your listing for it has closed: card no longer available. "
            "Your pending offer with it has closed: card no longer available.",
            message_texts(response),
        )


class CloseListingDeclinesOffersTests(OfferTestCase):
    def test_closing_a_listing_declines_its_pending_offers_with_the_note(self):
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.offer(zoro, self.listing, self.make_entry(zoro_user, self.sniper))
        # Zoro withdraws, then offers again; the withdrawn offer must stay withdrawn.
        first_zoro = Offer.objects.get(maker=zoro_user)
        zoro.post(reverse("trading:withdraw_offer", args=[first_zoro.pk]))
        self.offer(zoro, self.listing, self.make_entry(zoro_user, self.variant))

        self.owner_client.post(reverse("trading:close", args=[self.listing.pk]))

        first_zoro.refresh_from_db()
        self.assertEqual(first_zoro.status, Offer.WITHDRAWN)
        declined = Offer.objects.filter(status=Offer.DECLINED)
        self.assertEqual(declined.count(), 2)
        for offer in declined:
            with self.subTest(maker=offer.maker.username):
                self.assertEqual(offer.decline_reason, Offer.LISTING_CLOSED)
                self.assertEqual(offer.status_label, "Declined: the owner closed this listing")
                self.assertIsNotNone(offer.resolved_at)
        self.assertFalse(Offer.objects.filter(status=Offer.PENDING).exists())

        # Usopp sees the note in Your offers; the listing is no longer a link.
        response = self.maker_client.get(reverse("trading:index"))
        self.assertContains(response, "Declined: the owner closed this listing")
        self.assertNotContains(response, reverse("trading:detail", args=[self.listing.pk]))

    def test_a_refused_close_declines_nothing(self):
        self.offer(self.maker_client, self.listing, self.offered_entry)
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.IN_TRADE)

        self.owner_client.post(reverse("trading:close", args=[self.listing.pk]))

        self.assertEqual(Offer.objects.get().status, Offer.PENDING)


class LastCopyOfferMessageTests(OfferTestCase):
    def remove(self, client, entry):
        return client.post(reverse("collection:remove", args=[entry.pk]), {"count": 1}, follow=True)

    def test_several_outgoing_offers_closed_are_counted_in_the_message(self):
        second = self.make_listing(self.make_entry(self.owner, self.sniper))
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.offer(self.maker_client, second, self.offered_entry)

        response = self.remove(self.maker_client, self.offered_entry)

        self.assertIn(
            "Removed 1 copy of Sniper King (Ungraded). It's no longer in your collection. "
            "Your 2 pending offers with it have closed: card no longer available.",
            message_texts(response),
        )
        self.assertEqual(Offer.objects.filter(status=Offer.CLOSED).count(), 2)

    def test_incoming_offers_close_but_are_not_counted_as_the_owners_offers(self):
        self.offer(self.maker_client, self.listing, self.offered_entry)

        response = self.remove(self.owner_client, self.listed_entry)

        self.assertIn(
            "Removed 1 copy of Captain Redbeard (Ungraded). It's no longer in your collection. "
            "Your listing for it has closed: card no longer available.",
            message_texts(response),
        )
        offer = Offer.objects.get()
        self.assertEqual(offer.status, Offer.CLOSED)
        # Usopp's offer still names his card, and Usopp still has it.
        self.assertEqual(offer.entry, self.offered_entry)

        response = self.maker_client.get(reverse("trading:index"))
        self.assertContains(response, "Closed: card no longer available")

    def test_a_withdrawn_or_declined_offer_is_not_closed_by_the_last_copy(self):
        self.offer(self.maker_client, self.listing, self.offered_entry)
        offer = Offer.objects.get()
        self.owner_client.post(reverse("trading:decline_offer", args=[offer.pk]))

        response = self.remove(self.maker_client, self.offered_entry)

        self.assertIn(
            "Removed 1 copy of Sniper King (Ungraded). It's no longer in your collection.",
            message_texts(response),
        )
        offer.refresh_from_db()
        self.assertEqual(
            (offer.status, offer.decline_reason), (Offer.DECLINED, Offer.OWNER_DECLINED)
        )


class PendingOffersReserveNothingTests(OfferTestCase):
    def test_one_copy_can_be_offered_on_two_listings_and_still_removed(self):
        second = self.make_listing(self.make_entry(self.owner, self.sniper))
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.offer(self.maker_client, second, self.offered_entry)

        self.assertEqual(Offer.objects.filter(status=Offer.PENDING).count(), 2)
        self.offered_entry.refresh_from_db()
        self.assertEqual(free_copies(self.offered_entry), 1)

        response = self.maker_client.post(
            reverse("collection:remove", args=[self.offered_entry.pk]), {"count": 1}, follow=True
        )
        self.assertFalse(CollectionEntry.objects.filter(pk=self.offered_entry.pk).exists())
        self.assertIn("Your 2 pending offers with it have closed", message_texts(response)[0])


class OfferPrivacyTests(OfferTestCase):
    def setUp(self):
        super().setUp()
        # Usopp owns more than he offers; none of it may reach Nami.
        CollectionEntry.objects.filter(pk=self.offered_entry.pk).update(quantity=4)
        self.hidden = make_variant(provider_id="demo-op99-003", name="Hidden Treasure")
        self.make_entry(self.maker, self.hidden, quantity=3)
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.pending = Offer.objects.get()

    def test_the_owner_sees_only_the_offered_card_its_grade_and_the_makers_username(self):
        response = self.owner_client.get(reverse("trading:detail", args=[self.listing.pk]))

        self.assertEqual(list(response.context["pending_offers"]), [self.pending])
        self.assertContains(response, "Sniper King")
        self.assertContains(response, "Offered by:</strong> usopp")
        self.assertContains(response, reverse("trading:decline_offer", args=[self.pending.pk]))
        self.assertNotContains(response, "Hidden Treasure")
        self.assertNotContains(response, "free)")
        self.assertNotContains(response, "Quantity")
        self.assertNotContains(response, 'name="entry"')

    def test_the_maker_sees_their_pending_offer_with_withdraw_instead_of_the_form(self):
        response = self.maker_client.get(reverse("trading:detail", args=[self.listing.pk]))

        self.assertEqual(response.context["my_offer"], self.pending)
        self.assertContains(response, reverse("trading:withdraw_offer", args=[self.pending.pk]))
        self.assertNotContains(response, reverse("trading:make_offer", args=[self.listing.pk]))
        self.assertNotContains(response, "Pending offers")

    def test_a_third_collector_sees_no_offers_only_their_own_cards_in_the_form(self):
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        zoro_entry = self.make_entry(zoro_user, self.variant, quantity=2)
        url = reverse("trading:detail", args=[self.listing.pk])

        # "e" matches Captain Redbeard, Sniper King and Hidden Treasure, but only
        # Zoro's own card comes back.
        response = zoro.get(url, {"offer_q": "e"})

        self.assertEqual(response.context["picker"]["results"], [zoro_entry])
        self.assertContains(response, "<strong>Ungraded</strong> · 2 free")
        self.assertNotContains(response, "usopp")
        self.assertNotContains(response, "Sniper King")
        self.assertNotContains(response, "Hidden Treasure")

        # Choosing Usopp's entry by its id shows nothing of it.
        response = zoro.get(url, {"offer_q": "e", "pick": self.offered_entry.pk})

        self.assertIsNone(response.context["picker"]["picked"])
        self.assertNotContains(response, "Sniper King")
        self.assertNotContains(response, 'name="entry"')

    def test_entries_without_a_free_copy_are_left_out_of_the_form(self):
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        self.make_entry(zoro_user, self.variant)

        with mock.patch("trading.views.free_copies", return_value=0):
            response = zoro.get(
                reverse("trading:detail", args=[self.listing.pk]), {"offer_q": "redbeard"}
            )

        self.assertFalse(response.context["picker"]["has_any"])
        self.assertEqual(response.context["picker"]["results"], [])
        self.assertContains(response, "You have no card with a free copy to offer.")
        self.assertNotContains(response, 'name="offer_q"')

    def test_your_offers_lists_only_your_own_with_withdraw_only_while_pending(self):
        response = self.maker_client.get(reverse("trading:index"))
        self.assertEqual(list(response.context["my_offers"]), [self.pending])
        self.assertContains(response, reverse("trading:withdraw_offer", args=[self.pending.pk]))
        self.assertContains(response, "from nami")

        self.owner_client.post(reverse("trading:decline_offer", args=[self.pending.pk]))
        response = self.maker_client.get(reverse("trading:index"))
        self.assertContains(response, "Declined by the owner")
        self.assertNotContains(response, reverse("trading:withdraw_offer", args=[self.pending.pk]))

        response = self.owner_client.get(reverse("trading:index"))
        self.assertEqual(list(response.context["my_offers"]), [])

    def test_your_listings_shows_the_pending_offer_count(self):
        response = self.owner_client.get(reverse("trading:index"))
        self.assertContains(response, "1 pending offer")


class OfferDatabaseRuleTests(OfferTestCase):
    def create(self, status=Offer.PENDING, **fields):
        values = {
            "listing": self.listing,
            "maker": self.maker,
            "variant": self.sniper,
            "entry": self.offered_entry,
            "status": status,
        }
        values.update(fields)
        return Offer.objects.create(**values)

    def test_the_database_allows_one_pending_offer_per_maker_per_listing(self):
        self.create(status=Offer.WITHDRAWN)
        self.create(status=Offer.DECLINED, decline_reason=Offer.OWNER_DECLINED)
        self.create()  # finished offers don't hold the slot

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create()

    def test_the_database_refuses_a_grade_that_does_not_match_the_company(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create(grading_company="PSA", grade="")


class WithdrawDeclineAccessTests(OfferTestCase):
    def test_withdraw_and_decline_are_post_only_csrf_protected_and_need_sign_in(self):
        self.offer(self.maker_client, self.listing, self.offered_entry)
        offer = Offer.objects.get()
        cases = [
            (reverse("trading:withdraw_offer", args=[offer.pk]), self.maker),
            (reverse("trading:decline_offer", args=[offer.pk]), self.owner),
        ]
        for url, user in cases:
            with self.subTest(url=url):
                client = Client()
                client.force_login(user)
                self.assertEqual(client.get(url).status_code, 405)

                csrf_client = Client(enforce_csrf_checks=True)
                csrf_client.force_login(user)
                self.assertEqual(csrf_client.post(url).status_code, 403)

                response = Client().post(url)
                self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")
        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.PENDING)

    def test_a_missing_offer_is_a_404(self):
        for name in ("trading:withdraw_offer", "trading:decline_offer"):
            with self.subTest(action=name):
                response = self.maker_client.post(reverse(name, args=[99999]))
                self.assertEqual(response.status_code, 404)


class DeclineNoticeTests(OfferTestCase):
    NOTICE = "nami declined your offer of Sniper King (Ungraded)."

    def setUp(self):
        super().setUp()
        self.url = reverse("trading:detail", args=[self.listing.pk])
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.first = Offer.objects.get()

    def decline(self):
        self.owner_client.post(reverse("trading:decline_offer", args=[self.first.pk]))

    def test_the_maker_sees_the_decline_notice_and_can_offer_again(self):
        self.decline()

        # On every later visit, not just once.
        for _ in range(2):
            response = self.maker_client.get(self.url)
            self.assertContains(response, self.NOTICE)
            self.assertContains(response, "You can make a new offer below.")
            self.assertContains(response, 'name="offer_q"')
        # Your offers keeps the status too.
        response = self.maker_client.get(reverse("trading:index"))
        self.assertContains(response, "Declined by the owner")

        # A new offer replaces the notice with the pending offer.
        self.offer(self.maker_client, self.listing, self.offered_entry)
        response = self.maker_client.get(self.url)
        self.assertNotContains(response, "declined your offer")
        self.assertIsNotNone(response.context["my_offer"])

    def test_only_the_maker_sees_the_decline_notice(self):
        self.decline()
        zoro = Client()
        zoro.force_login(User.objects.create_user(username="zoro", password="x"))
        self.make_entry(User.objects.get(username="zoro"), self.sniper)

        for name, client in (("owner", self.owner_client), ("third collector", zoro)):
            with self.subTest(viewer=name):
                response = client.get(self.url)
                self.assertNotContains(response, "declined your offer")
        # The third collector learns nothing about Usopp's offer. (The owner's own
        # "Declined usopp's offer" message names him, so this check is Zoro's only.)
        self.assertNotContains(zoro.get(self.url), "usopp")

    def test_a_withdrawn_offer_shows_no_decline_notice(self):
        self.maker_client.post(reverse("trading:withdraw_offer", args=[self.first.pk]))

        response = self.maker_client.get(self.url)

        self.assertNotContains(response, "declined your offer")
        self.assertContains(response, 'name="offer_q"')

    def test_an_older_decline_is_not_shown_after_a_later_withdrawn_offer(self):
        self.decline()
        self.offer(self.maker_client, self.listing, self.offered_entry)
        second = Offer.objects.get(status=Offer.PENDING)
        self.maker_client.post(reverse("trading:withdraw_offer", args=[second.pk]))

        response = self.maker_client.get(self.url)

        self.assertNotContains(response, "declined your offer")


class OfferPreviewTests(OfferTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("trading:detail", args=[self.listing.pk])
        # Usopp's two cards: a different printing and grade each.
        self.parallel = make_variant(
            provider_id="demo-op99-001-p",
            name="Captain Redbeard (Parallel)",
            set_name="Demo Seas",
            rarity="Super Rare",
            finish="Foil",
        )
        CollectionEntry.objects.filter(pk=self.offered_entry.pk).delete()
        self.sniper.set_name, self.sniper.rarity, self.sniper.finish = (
            "Starter Demo",
            "Common",
            "Normal",
        )
        self.sniper.save()
        self.parallel_psa = self.make_entry(self.maker, self.parallel, company="PSA", grade="10")
        self.sniper_raw = self.make_entry(self.maker, self.sniper)

    def assert_card(self, block, name, number, set_name, rarity, finish, grade):
        for text in (
            f'class="card-name">{name}</dd>',
            f"<dt>Number</dt><dd>{number}</dd>",
            f"<dt>Set</dt><dd>{set_name}</dd>",
            f"<dt>Rarity</dt><dd>{rarity}</dd>",
            f"<dt>Finish</dt><dd>{finish}</dd>",
            f"<strong>Grade:</strong> {grade}</p>",
        ):
            self.assertIn(text, block)

    def chosen_preview(self, response):
        html = response.content.decode()
        return html[html.index('id="offer-preview"') : html.index("Make offer</button>")]

    def test_choosing_a_result_previews_its_printing_and_grade_and_writes_nothing(self):
        # Nothing chosen yet: no preview and no Make offer form.
        response = self.maker_client.get(self.url, {"offer_q": "e"})
        self.assertNotContains(response, 'id="offer-preview"')
        self.assertNotContains(response, 'name="entry"')

        response = self.maker_client.get(self.url, {"offer_q": "e", "pick": self.parallel_psa.pk})

        block = self.chosen_preview(response)
        self.assert_card(
            block,
            "Captain Redbeard (Parallel)",
            "OP99-001",
            "Demo Seas",
            "Super Rare",
            "Foil",
            "PSA 10",
        )
        self.assertNotIn("Sniper King", block)
        self.assertContains(response, f'name="entry" value="{self.parallel_psa.pk}"')
        self.assertContains(response, "Chosen")

        # Changing the choice changes the preview; still nothing is written.
        response = self.maker_client.get(self.url, {"offer_q": "e", "pick": self.sniper_raw.pk})

        block = self.chosen_preview(response)
        self.assert_card(
            block, "Sniper King", "ST99-001", "Starter Demo", "Common", "Normal", "Ungraded"
        )
        self.assertNotIn("Parallel", block)
        self.assertFalse(Offer.objects.exists())

    def test_the_pending_offer_shows_the_same_card_preview_after_submitting(self):
        self.offer(self.maker_client, self.listing, self.sniper_raw)

        response = self.maker_client.get(self.url)
        html = response.content.decode()

        self.assertNotIn('id="offer-preview"', html)
        self.assertNotIn('name="offer_q"', html)
        block = html[html.index('id="my-pending-offer"') : html.index("Withdraw your offer")]
        self.assert_card(
            block, "Sniper King", "ST99-001", "Starter Demo", "Common", "Normal", "Ungraded"
        )
        self.assertNotIn("Parallel", block)

    def test_the_owner_sees_the_same_printing_and_grade_that_was_previewed(self):
        self.offer(self.maker_client, self.listing, self.parallel_psa)

        response = self.owner_client.get(self.url)
        html = response.content.decode()

        block = html[html.index("offer-card") : html.index("Offered by:")]
        self.assert_card(
            block,
            "Captain Redbeard (Parallel)",
            "OP99-001",
            "Demo Seas",
            "Super Rare",
            "Foil",
            "PSA 10",
        )


class AcceptOfferTests(OfferTestCase):
    def accept(self, client, offer):
        return client.post(reverse("trading:accept_offer", args=[offer.pk]), follow=True)

    def test_accepting_creates_the_trade_puts_the_listing_in_trade_and_declines_the_rest(self):
        """Phase 9, TDD behaviour 1."""
        # Usopp and Zoro both offer on Nami's listing.
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.offer(
            zoro, self.listing, self.make_entry(zoro_user, self.sniper, company="PSA", grade="9")
        )
        usopp_offer = Offer.objects.get(maker=self.maker)
        zoro_offer = Offer.objects.get(maker=zoro_user)

        # Only the listing owner can accept: the maker and a third collector get
        # a 404, and nothing changes.
        for client in (self.maker_client, zoro):
            with self.subTest(client=client):
                response = client.post(reverse("trading:accept_offer", args=[usopp_offer.pk]))
                self.assertEqual(response.status_code, 404)
        self.assertFalse(Trade.objects.exists())
        self.assertEqual(Offer.objects.filter(status=Offer.PENDING).count(), 2)

        # Nami accepts Usopp's offer and lands back on her listing.
        response = self.accept(self.owner_client, usopp_offer)

        self.assertRedirects(response, reverse("trading:detail", args=[self.listing.pk]))
        self.assertIn(
            "Accepted usopp's offer of Sniper King (Ungraded) for Captain Redbeard (Ungraded).",
            message_texts(response),
        )
        # One trade with both collectors and both cards at their grades.
        trade = Trade.objects.get()
        self.assertEqual(
            (trade.offer, trade.listing, trade.status),
            (usopp_offer, self.listing, Trade.ACCEPTED),
        )
        self.assertEqual(
            (trade.owner, trade.owner_variant, trade.owner_grade_label, trade.owner_entry),
            (self.owner, self.variant, "Ungraded", self.listed_entry),
        )
        self.assertEqual(
            (trade.maker, trade.maker_variant, trade.maker_grade_label, trade.maker_entry),
            (self.maker, self.sniper, "Ungraded", self.offered_entry),
        )
        # The offer is accepted, the listing is in trade, and Zoro's offer is
        # declined because the owner accepted another.
        usopp_offer.refresh_from_db()
        self.assertEqual(usopp_offer.status, Offer.ACCEPTED)
        self.assertIsNotNone(usopp_offer.resolved_at)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.IN_TRADE)
        zoro_offer.refresh_from_db()
        self.assertEqual(
            (zoro_offer.status, zoro_offer.decline_reason),
            (Offer.DECLINED, Offer.ACCEPTED_ANOTHER),
        )
        self.assertEqual(zoro_offer.status_label, "Declined: the owner accepted another offer")
        self.assertIsNotNone(zoro_offer.resolved_at)

        # Accepting it again, or accepting the declined offer, is refused and
        # changes nothing.
        for offer, status in ((usopp_offer, Offer.ACCEPTED), (zoro_offer, Offer.DECLINED)):
            with self.subTest(offer=offer.maker.username):
                response = self.accept(self.owner_client, offer)
                self.assertIn(
                    "That offer is no longer pending. Nothing changed.", message_texts(response)
                )
                offer.refresh_from_db()
                self.assertEqual(offer.status, status)
        self.assertEqual(Trade.objects.count(), 1)

    def test_a_pending_offer_on_a_listing_no_longer_open_is_refused_and_nothing_changes(self):
        # Closing a listing normally declines its offers, so the stale pending
        # offer is set up directly. The offer is accepted first inside the
        # transaction, so its staying pending also shows the rollback.
        self.offer(self.maker_client, self.listing, self.offered_entry)
        offer = Offer.objects.get()
        for status in (Listing.CLOSED, Listing.IN_TRADE, Listing.COMPLETED):
            with self.subTest(status=status):
                Listing.objects.filter(pk=self.listing.pk).update(status=status)

                response = self.accept(self.owner_client, offer)

                self.assertRedirects(response, reverse("trading:detail", args=[self.listing.pk]))
                self.assertIn(
                    "That listing is no longer open. Nothing changed.", message_texts(response)
                )
                offer.refresh_from_db()
                self.assertEqual((offer.status, offer.resolved_at), (Offer.PENDING, None))
                self.listing.refresh_from_db()
                self.assertEqual(self.listing.status, status)
                self.assertFalse(Trade.objects.exists())

    def test_accepting_is_post_only_csrf_protected_and_needs_sign_in(self):
        self.offer(self.maker_client, self.listing, self.offered_entry)
        offer = Offer.objects.get()
        url = reverse("trading:accept_offer", args=[offer.pk])

        self.assertEqual(self.owner_client.get(url).status_code, 405)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.owner)
        self.assertEqual(csrf_client.post(url).status_code, 403)
        self.assertRedirects(Client().post(url), f"{reverse('accounts:login')}?next={url}")
        self.assertEqual(
            self.owner_client.post(reverse("trading:accept_offer", args=[99999])).status_code, 404
        )

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.PENDING)
        self.assertFalse(Trade.objects.exists())


class ReservationTests(OfferTestCase):
    RESERVED = "This card is currently reserved in another trade: {card}. The offer stays pending."

    def accept(self, offer):
        return self.owner_client.post(reverse("trading:accept_offer", args=[offer.pk]), follow=True)

    def refresh(self, *items):
        for item in items:
            item.refresh_from_db()

    def test_acceptance_reserves_both_copies_and_is_refused_only_at_zero_free(self):
        """Phase 9, TDD behaviour 2."""
        # The offered side. Usopp's only Sniper King is offered on two of Nami's
        # listings; pending offers reserve nothing, so both are allowed.
        second_listing = self.make_listing(
            self.make_entry(self.owner, self.variant, company="PSA", grade="10")
        )
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.offer(self.maker_client, second_listing, self.offered_entry)
        first, second = (
            Offer.objects.get(listing=self.listing),
            Offer.objects.get(listing=second_listing),
        )
        self.assertEqual(free_copies(self.offered_entry), 1)

        self.accept(first)

        # Accepting reserves one copy of each entry: both now have none free.
        self.refresh(self.offered_entry, self.listed_entry)
        self.assertEqual(free_copies(self.offered_entry), 0)
        self.assertEqual(free_copies(self.listed_entry), 0)

        # Accepting the second offer would need Usopp's reserved copy: refused,
        # the offer stays pending, the listing stays open, and no trade is made.
        response = self.accept(second)

        self.assertIn(self.RESERVED.format(card="Sniper King (Ungraded)"), message_texts(response))
        self.refresh(second, second_listing)
        self.assertEqual((second.status, second.resolved_at), (Offer.PENDING, None))
        self.assertEqual(second_listing.status, Listing.OPEN)
        self.assertEqual(Trade.objects.count(), 1)

        # Removing the reserved copy is refused too.
        response = self.maker_client.post(
            reverse("collection:remove", args=[self.offered_entry.pk]), {"count": 1}, follow=True
        )
        self.assertIn(
            "You can't remove 1 copy of Sniper King (Ungraded). Only 0 are free to remove. "
            "Nothing was removed.",
            message_texts(response),
        )
        self.refresh(self.offered_entry)
        self.assertEqual(self.offered_entry.quantity, 1)

        # The listed side. Nami's only CGC 8 Captain Redbeard is listed, and is
        # also reserved by a trade she made as an offer maker on Zoro's listing.
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        nami_cgc = self.make_entry(self.owner, self.variant, company="CGC", grade="8")
        nami_listing = self.make_listing(nami_cgc)
        zoro_listing = self.make_listing(self.make_entry(zoro_user, self.sniper))
        self.offer(self.owner_client, zoro_listing, nami_cgc)
        zoro.post(
            reverse("trading:accept_offer", args=[Offer.objects.get(listing=zoro_listing).pk])
        )
        self.assertEqual(free_copies(nami_cgc), 0)
        usopp_psa = self.make_entry(self.maker, self.sniper, company="PSA", grade="9")
        self.offer(self.maker_client, nami_listing, usopp_psa)
        on_reserved_listing = Offer.objects.get(listing=nami_listing)

        response = self.accept(on_reserved_listing)

        self.assertIn(
            self.RESERVED.format(card="Captain Redbeard (CGC 8)"), message_texts(response)
        )
        self.refresh(on_reserved_listing, nami_listing)
        self.assertEqual(on_reserved_listing.status, Offer.PENDING)
        self.assertEqual(nami_listing.status, Listing.OPEN)
        self.assertEqual(Trade.objects.count(), 2)

        # Two copies with one reserved still leaves one free: acceptance works.
        # Usopp's two BGS 9 Sniper Kings are offered on two more of Nami's listings.
        usopp_pair = self.make_entry(self.maker, self.sniper, quantity=2, company="BGS", grade="9")
        listings = [
            self.make_listing(self.make_entry(self.owner, self.sniper, company=company, grade="7"))
            for company in ("PSA", "BGS")
        ]
        for listing in listings:
            self.offer(self.maker_client, listing, usopp_pair)
        pair_offers = [Offer.objects.get(listing=listing) for listing in listings]

        self.accept(pair_offers[0])
        self.refresh(usopp_pair)
        self.assertEqual(free_copies(usopp_pair), 1)
        self.accept(pair_offers[1])

        self.refresh(*pair_offers)
        self.assertEqual([offer.status for offer in pair_offers], [Offer.ACCEPTED] * 2)
        self.refresh(usopp_pair)
        self.assertEqual(free_copies(usopp_pair), 0)
        self.assertEqual(Trade.objects.count(), 4)


class ReservationEdgeTests(OfferTestCase):
    RESERVED = ReservationTests.RESERVED
    accept = ReservationTests.accept

    def reserve_usopps_card(self, quantity):
        """Usopp's Sniper King, with `quantity` copies, is reserved by a trade with Nami."""
        CollectionEntry.objects.filter(pk=self.offered_entry.pk).update(quantity=quantity)
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.accept(Offer.objects.get(listing=self.listing))
        self.offered_entry.refresh_from_db()

    def test_a_refused_acceptance_leaves_competing_offers_pending(self):
        # Both offers on the second listing are made before Usopp's copy is
        # reserved, since a reserved copy can't be offered.
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        second_listing = self.make_listing(
            self.make_entry(self.owner, self.variant, company="PSA", grade="10")
        )
        self.offer(self.maker_client, second_listing, self.offered_entry)
        self.offer(zoro, second_listing, self.make_entry(zoro_user, self.sniper))
        usopp_offer = Offer.objects.get(listing=second_listing, maker=self.maker)
        self.reserve_usopps_card(quantity=1)

        response = self.accept(usopp_offer)

        self.assertIn(self.RESERVED.format(card="Sniper King (Ungraded)"), message_texts(response))
        self.assertEqual(
            sorted(second_listing.offers.values_list("status", "decline_reason")),
            [(Offer.PENDING, ""), (Offer.PENDING, "")],
        )
        second_listing.refresh_from_db()
        self.assertEqual(second_listing.status, Listing.OPEN)
        self.assertEqual(Trade.objects.count(), 1)

    def test_with_two_copies_and_one_reserved_the_free_copy_can_be_removed(self):
        self.reserve_usopps_card(quantity=2)
        self.assertEqual(free_copies(self.offered_entry), 1)
        url = reverse("collection:remove", args=[self.offered_entry.pk])

        response = self.maker_client.post(url, {"count": 2}, follow=True)
        self.assertIn(
            "You can't remove 2 copies of Sniper King (Ungraded). Only 1 is free to remove. "
            "Nothing was removed.",
            message_texts(response),
        )

        response = self.maker_client.post(url, {"count": 1}, follow=True)
        self.assertIn(
            "Removed 1 copy of Sniper King (Ungraded). You now have 1.", message_texts(response)
        )

        response = self.maker_client.post(url, {"count": 1}, follow=True)
        self.assertIn("Only 0 are free to remove.", message_texts(response)[0])
        self.offered_entry.refresh_from_db()
        self.assertEqual((self.offered_entry.quantity, free_copies(self.offered_entry)), (1, 0))

    def test_a_deleted_entry_on_a_stale_pending_offer_is_refused(self):
        self.offer(self.maker_client, self.listing, self.offered_entry)
        offer = Offer.objects.get()
        # Removal normally closes the offer first; delete the entry directly.
        CollectionEntry.objects.filter(pk=self.offered_entry.pk).delete()

        response = self.accept(offer)

        self.assertIn(
            "Sniper King (Ungraded) is no longer available. Nothing changed.",
            message_texts(response),
        )
        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.PENDING)
        self.assertFalse(Trade.objects.exists())


class AcceptedScreensTests(OfferTestCase):
    """What the owner and the maker see before and after an acceptance."""

    NOTE = "A card in this offer is currently reserved in another trade"

    def setUp(self):
        super().setUp()
        self.url = reverse("trading:detail", args=[self.listing.pk])
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.pending = Offer.objects.get()

    def accept(self, offer=None):
        return self.owner_client.post(
            reverse("trading:accept_offer", args=[(offer or self.pending).pk]), follow=True
        )

    def test_the_owner_sees_accept_and_decline_on_each_pending_offer_without_a_note(self):
        response = self.owner_client.get(self.url)

        self.assertContains(response, reverse("trading:accept_offer", args=[self.pending.pk]))
        self.assertContains(response, reverse("trading:decline_offer", args=[self.pending.pk]))
        self.assertNotContains(response, self.NOTE)
        self.assertNotContains(response, "Accepting offers arrives in a later version.")
        self.assertNotContains(self.maker_client.get(self.url), self.NOTE)

    def test_after_accepting_the_owner_sees_in_trade_and_the_accepted_offer_card(self):
        response = self.accept()

        self.assertRedirects(response, self.url)
        self.assertContains(response, '<span class="stamp">In trade</span>', html=True)
        html = response.content.decode()
        card = html[html.index('id="accepted-offer"') :]
        self.assertIn('class="card-name">Sniper King</dd>', card)
        self.assertIn("<strong>Grade:</strong> Ungraded", card)
        self.assertIn("<strong>Offered by:</strong> usopp", card)
        self.assertIn("Accepted: trade in progress", card)
        # No more Accept, Decline or Close: the listing is in trade.
        self.assertNotContains(response, "Pending offers")
        self.assertNotContains(response, reverse("trading:accept_offer", args=[self.pending.pk]))
        self.assertNotContains(response, "Close this listing")

    def test_your_offers_shows_accepted_for_the_winner_and_the_decline_for_the_rest(self):
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        self.offer(zoro, self.listing, self.make_entry(zoro_user, self.sniper))

        self.accept()

        response = self.maker_client.get(reverse("trading:index"))
        self.assertContains(response, "Accepted: trade in progress")
        self.assertContains(response, "One copy of each card is reserved for this trade.")
        self.assertNotContains(response, reverse("trading:withdraw_offer", args=[self.pending.pk]))
        response = zoro.get(reverse("trading:index"))
        self.assertContains(response, "Declined: the owner accepted another offer")
        # An in-trade listing is the owner's business: others, the maker included, get a 404.
        self.assertEqual(self.maker_client.get(self.url).status_code, 404)
        self.assertEqual(zoro.get(self.url).status_code, 404)

    def test_a_reserved_card_shows_the_note_to_both_sides_and_accept_stays_visible(self):
        # Usopp's only Sniper King is also offered on a second listing, which
        # Nami accepts first. Then this offer is blocked.
        second = self.make_listing(
            self.make_entry(self.owner, self.variant, company="PSA", grade="10")
        )
        self.offer(self.maker_client, second, self.offered_entry)
        self.accept(Offer.objects.get(listing=second))

        owner_page = self.owner_client.get(self.url)
        self.assertContains(owner_page, self.NOTE)
        self.assertContains(owner_page, reverse("trading:accept_offer", args=[self.pending.pk]))
        maker_page = self.maker_client.get(self.url)
        self.assertContains(maker_page, self.NOTE)
        self.assertContains(maker_page, "Pending")
        self.assertContains(self.maker_client.get(reverse("trading:index")), self.NOTE, count=1)

        # Clicking Accept anyway gives the clear refusal, and the offer stays pending.
        response = self.accept()
        self.assertRedirects(response, self.url)
        self.assertIn(
            "This card is currently reserved in another trade: Sniper King (Ungraded). "
            "The offer stays pending.",
            message_texts(response),
        )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Offer.PENDING)

    def test_both_collections_show_the_reserved_copy_and_the_total_still_counts_it(self):
        PriceEstimate.objects.create(
            variant=self.variant,
            price=Decimal("4.00"),
            as_of=datetime.date(2026, 12, 1),
            source="tcgapi",
            # Checked just now, so opening card detail doesn't refresh it.
            last_success_at=timezone.now(),
            last_attempt_at=timezone.now(),
        )
        # Nami has two Captain Redbeards, so one stays available after acceptance.
        CollectionEntry.objects.filter(pk=self.listed_entry.pk).update(quantity=2)

        self.accept()

        for client, entry, quantity, available in (
            (self.owner_client, self.listed_entry, 2, 1),
            (self.maker_client, self.offered_entry, 1, 0),
        ):
            with self.subTest(owner=entry.owner.username):
                page = client.get(reverse("collection:index"))
                tile = page.content.decode()
                tile = tile[tile.index(f'id="entry-{entry.pk}"') :]
                self.assertIn(f"Quantity: {quantity}</p>", tile)
                self.assertIn('<span class="badge">1 reserved</span>', tile)
                self.assertIn(f'<span class="badge">{available} available</span>', tile)
                detail = client.get(reverse("collection:detail", args=[entry.pk]))
                self.assertContains(
                    detail,
                    f"<strong>Reserved in trades:</strong> 1 · <strong>Available:</strong> "
                    f"{available}",
                )

        # The reserved copy still counts toward Nami's collection value.
        total = self.owner_client.get(reverse("collection:index")).context["total"]
        self.assertEqual((total.value, total.covered, total.copies), (Decimal("8.00"), 2, 2))

        # Usopp's only copy is reserved, so it can't be listed again.
        page = self.maker_client.get(reverse("collection:detail", args=[self.offered_entry.pk]))
        self.assertNotContains(page, f'action="{reverse("trading:create")}"')


class OverlappingAcceptanceTests(TransactionTestCase):
    """Two acceptances on separate database connections, one per thread.

    TransactionTestCase commits each write, so the threads' connections really
    share the file-backed test database and its IMMEDIATE write lock.
    """

    def test_two_acceptances_competing_for_the_last_free_copy(self):
        """Phase 9, TDD behaviour 3."""
        owner = User.objects.create_user(username="nami", password="x")
        maker = User.objects.create_user(username="usopp", password="x")
        redbeard = make_variant()
        sniper = make_variant(provider_id="demo-st99-001", name="Sniper King", number="ST99-001")
        # Usopp's only Sniper King is offered on two of Nami's listings, each
        # with its own listed card, so only the offered copy is contested.
        last_copy = CollectionEntry.objects.create(owner=maker, variant=sniper, quantity=1)
        offers = []
        for company, grade in ((UNGRADED, ""), ("PSA", "10")):
            listed = CollectionEntry.objects.create(
                owner=owner, variant=redbeard, grading_company=company, grade=grade, quantity=1
            )
            listing = Listing.objects.create(
                owner=owner,
                variant=redbeard,
                grading_company=company,
                grade=grade,
                entry=listed,
            )
            offers.append(make_offer(maker, listing.pk, last_copy.pk))

        # Both threads start together. A short pause after each free-copy read
        # widens the window in which, without the write lock, both would see
        # the last copy as free.
        start = threading.Barrier(2)
        results = {}

        def slow_free_copies(entry):
            free = free_copies(entry)
            time.sleep(0.2)
            return free

        def accept(offer):
            try:
                start.wait(timeout=5)
                trade = accept_offer(owner, offer.pk)
                results[offer.pk] = ("accepted", trade.pk)
            except OfferRefused as refusal:
                results[offer.pk] = ("refused", str(refusal))
            except Exception as error:  # noqa: BLE001 - reported by the assertions below
                results[offer.pk] = ("error", repr(error))
            finally:
                connection.close()  # this thread's own connection

        with mock.patch("trading.services.free_copies", side_effect=slow_free_copies):
            threads = [threading.Thread(target=accept, args=(offer,)) for offer in offers]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)

        # Exactly one acceptance succeeds; the other gets the reserved message.
        outcomes = sorted(results[offer.pk][0] for offer in offers)
        self.assertEqual(outcomes, ["accepted", "refused"], results)
        winner, loser = sorted(offers, key=lambda offer: results[offer.pk][0])
        self.assertEqual(
            results[loser.pk][1],
            "This card is currently reserved in another trade: Sniper King (Ungraded). "
            "The offer stays pending.",
        )

        # The data stays consistent: one trade, the winner accepted and its
        # listing in trade, the loser still pending on a listing still open.
        trade = Trade.objects.get()
        self.assertEqual((trade.offer_id, trade.pk), (winner.pk, results[winner.pk][1]))
        for offer, offer_status, listing_status in (
            (winner, Offer.ACCEPTED, Listing.IN_TRADE),
            (loser, Offer.PENDING, Listing.OPEN),
        ):
            offer.refresh_from_db()
            offer.listing.refresh_from_db()
            self.assertEqual((offer.status, offer.listing.status), (offer_status, listing_status))
        last_copy.refresh_from_db()
        self.assertEqual((last_copy.quantity, free_copies(last_copy)), (1, 0))


class OfferSearchTests(OfferTestCase):
    """The Make offer search: Usopp's own cards with a free copy, at most 8 at a time."""

    def setUp(self):
        super().setUp()
        self.url = reverse("trading:detail", args=[self.listing.pk])
        # The same card at two grades.
        self.parallel = make_variant(
            provider_id="demo-op99-001-p",
            name="Captain Redbeard (Parallel)",
            set_name="Demo Seas",
            rarity="Super Rare",
            finish="Foil",
        )
        self.parallel_raw = self.make_entry(self.maker, self.parallel, quantity=2)
        self.parallel_psa = self.make_entry(self.maker, self.parallel, company="PSA", grade="10")
        # Ten Deckhands: nine with a free copy and one with none, so "deckhand"
        # has more matches than the limit.
        self.deckhands = []
        for n in range(1, 11):
            variant = make_variant(
                provider_id=f"demo-dh-{n:02}", name=f"Deckhand {n:02}", number=f"DH99-{n:03}"
            )
            self.deckhands.append(self.make_entry(self.maker, variant))
        self.no_free = self.deckhands[0]
        # Another collector's Deckhand never shows up in Usopp's search.
        zoro = User.objects.create_user(username="zoro", password="x")
        self.make_entry(zoro, self.deckhands[1].variant)

    def search(self, query, **params):
        def free(entry):
            return 0 if entry.pk == self.no_free.pk else entry.quantity

        with mock.patch("trading.views.free_copies", side_effect=free):
            return self.maker_client.get(self.url, {"offer_q": query, **params})

    def results(self, response):
        return response.context["picker"]["results"]

    def test_two_grades_of_the_same_card_are_told_apart_by_grade_and_free_copies(self):
        for query in ("parallel", "OP99-001"):
            with self.subTest(query=query):
                response = self.search(query)

                # Sorted by name, then grading company code (PSA before UNGRADED).
                self.assertEqual(self.results(response), [self.parallel_psa, self.parallel_raw])
                self.assertContains(response, f"2 matches for “{query}”.")
                for entry, line in [
                    (self.parallel_raw, "<strong>Ungraded</strong> · 2 free"),
                    (self.parallel_psa, "<strong>PSA 10</strong> · 1 free"),
                ]:
                    self.assertContains(response, line)
                    self.assertContains(response, f"pick={entry.pk}#your-offer-heading")
                self.assertContains(response, "OP99-001 · Demo Seas · Super Rare · Foil", count=2)

    def test_results_stop_at_the_limit_and_ask_to_refine(self):
        response = self.search("deckhand")

        shown = self.results(response)
        self.assertEqual(len(shown), 8)
        self.assertEqual(response.context["picker"]["total"], 9)
        self.assertNotIn(self.no_free, shown)
        self.assertEqual(shown, self.deckhands[1:9])
        self.assertContains(
            response,
            "Showing the first 8 of 9 matches for “deckhand”. "
            "Refine your search to narrow them down.",
        )
        self.assertNotContains(response, "Deckhand 10")
        self.assertNotContains(response, "zoro")

        # Refining finds the one that didn't fit, by name or by number.
        for query in ("deckhand 10", "dh99-010"):
            with self.subTest(query=query):
                response = self.search(query)
                self.assertEqual(self.results(response), [self.deckhands[9]])
                self.assertContains(response, f"1 match for “{query}”.")

        # The entry with no free copy can't be found or chosen.
        response = self.search("deckhand 01", pick=self.no_free.pk)
        self.assertEqual(self.results(response), [])
        self.assertContains(response, "None of your cards with a free copy match")
        self.assertIsNone(response.context["picker"]["picked"])

    def test_choosing_switching_and_refining_keep_one_choice_until_make_offer(self):
        response = self.search("parallel", pick=self.parallel_psa.pk)
        self.assertEqual(response.context["picker"]["picked"], self.parallel_psa)
        self.assertContains(response, "<strong>Grade:</strong> PSA 10</p>")

        # Switch to the other grade of the same card.
        response = self.search("parallel", pick=self.parallel_raw.pk)
        self.assertEqual(response.context["picker"]["picked"], self.parallel_raw)
        self.assertContains(response, "<strong>Grade:</strong> Ungraded</p>")
        self.assertContains(response, f'name="entry" value="{self.parallel_raw.pk}"')

        # A new search keeps the choice (the search form carries it) and its preview.
        self.assertContains(response, f'name="pick" value="{self.parallel_raw.pk}"')
        response = self.search("deckhand", pick=self.parallel_raw.pk)
        self.assertEqual(response.context["picker"]["picked"], self.parallel_raw)
        self.assertContains(response, 'id="offer-preview"')
        self.assertFalse(Offer.objects.exists())

        # Only Make offer submits, with the chosen entry at its grade.
        self.offer(self.maker_client, self.listing, self.parallel_raw)

        offer = Offer.objects.get()
        self.assertEqual(
            (offer.entry, offer.variant, offer.grade_label),
            (self.parallel_raw, self.parallel, "Ungraded"),
        )

    def test_no_search_yet_shows_the_prompt_and_no_results(self):
        response = self.maker_client.get(self.url)

        self.assertContains(
            response, "Search by card name or number, then choose the card to offer."
        )
        self.assertEqual(self.results(response), [])
        self.assertNotContains(response, "Deckhand")


class TradeTestCase(OfferTestCase):
    """Shared setup for Trade Detail tests. It has no tests of its own.

    Usopp offers his only Sniper King on Nami's listing and Nami accepts, so
    one trade is in progress. Zoro is a third collector with his own client.
    """

    def setUp(self):
        super().setUp()
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.trade = accept_offer(self.owner, Offer.objects.get(listing=self.listing).pk)
        self.third = User.objects.create_user(username="zoro", password="x")
        self.third_client = Client()
        self.third_client.force_login(self.third)

    def urls(self):
        return {
            "page": reverse("trades:detail", args=[self.trade.pk]),
            "message": reverse("trades:post_message", args=[self.trade.pk]),
            "cancel": reverse("trades:cancel", args=[self.trade.pk]),
        }


class TradePrivacyTests(TradeTestCase):
    def test_only_the_two_participants_can_open_or_act_on_a_trade(self):
        """Phase 10, TDD behaviour 1."""
        urls = self.urls()

        # Both participants can open the trade page.
        for client in (self.owner_client, self.maker_client):
            self.assertEqual(client.get(urls["page"]).status_code, 200)

        # A third collector gets a 404 for the page and for every trade action,
        # even with a valid message and reason, and nothing is written.
        self.assertEqual(self.third_client.get(urls["page"]).status_code, 404)
        response = self.third_client.post(urls["message"], {"text": "Meet at the dock?"})
        self.assertEqual(response.status_code, 404)
        response = self.third_client.post(urls["cancel"], {"reason": "Not my trade"})
        self.assertEqual(response.status_code, 404)

        self.assertFalse(TradeMessage.objects.exists())
        self.trade.refresh_from_db()
        self.assertEqual(
            (self.trade.status, self.trade.cancelled_by, self.trade.cancel_reason),
            (Trade.ACCEPTED, None, ""),
        )
        self.assertEqual(free_copies(self.offered_entry), 0)

        # A missing trade is a 404 as well, and signed-out visitors go to sign-in.
        missing = reverse("trades:detail", args=[self.trade.pk + 1])
        self.assertEqual(self.owner_client.get(missing).status_code, 404)
        anonymous = Client()
        for url, response in (
            (urls["page"], anonymous.get(urls["page"])),
            (urls["message"], anonymous.post(urls["message"], {"text": "Hi"})),
            (urls["cancel"], anonymous.post(urls["cancel"], {"reason": "No"})),
        ):
            self.assertRedirects(
                response, f"{reverse('accounts:login')}?next={url}", fetch_redirect_response=False
            )


@contextlib.contextmanager
def captured_logs():
    """Collect every log record from every logger, at DEBUG and up."""
    records = []

    class Collect(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))

    handler = Collect(level=logging.DEBUG)
    root, django_logger = logging.getLogger(), logging.getLogger("django")
    levels = (root.level, django_logger.level)
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    django_logger.setLevel(logging.DEBUG)
    try:
        yield records
    finally:
        root.removeHandler(handler)
        root.setLevel(levels[0])
        django_logger.setLevel(levels[1])


class TradeMessageTests(TradeTestCase):
    def post(self, client, text):
        return client.post(self.urls()["message"], {"text": text}, follow=True)

    def test_messages_are_text_up_to_1000_characters_and_never_logged(self):
        """Phase 10, TDD behaviour 2."""
        secret = "Meet me at Shells Town dock, pier 7"
        longest = secret + " " + "x" * (1000 - len(secret) - 1)
        self.assertEqual(len(longest), 1000)

        with captured_logs() as logs:
            # Exactly 1,000 characters is accepted, and both participants see it
            # in the thread with the author's username.
            response = self.post(self.maker_client, longest)
            self.assertEqual(list(TradeMessage.objects.values_list("text", flat=True)), [longest])
            self.assertContains(response, secret)
            page = self.owner_client.get(self.urls()["page"])
            self.assertContains(page, secret)
            self.assertContains(page, "usopp")

            # 1,001 characters or blank text is rejected, with a reason, and
            # nothing is saved.
            response = self.post(self.owner_client, longest + "!")
            self.assertContains(response, "A message can be at most 1,000 characters.")
            response = self.post(self.owner_client, "   ")
            self.assertContains(response, "Write a message before sending.")
            self.assertEqual(TradeMessage.objects.count(), 1)

            # Text only: markup is shown as typed, never as HTML.
            response = self.post(self.owner_client, "<b>Bring the binder</b>")
            self.assertContains(response, "&lt;b&gt;Bring the binder&lt;/b&gt;")
            self.assertNotContains(response, "<b>Bring the binder</b>")

            # Posting to a cancelled trade is refused, and nothing is saved.
            Trade.objects.filter(pk=self.trade.pk).update(status=Trade.CANCELLED)
            response = self.post(self.maker_client, "Still on?")
            self.assertIn(
                "This trade was cancelled, so its thread is read-only. Nothing was sent.",
                message_texts(response),
            )
            self.assertEqual(TradeMessage.objects.count(), 2)

        # No message text reaches any log, at any level.
        for text in (secret, "Bring the binder", "Still on?"):
            self.assertFalse([line for line in logs if text in line], text)


def section(response, heading_id):
    """The HTML of the page section whose heading has this id, up to the next section."""
    html = response.content.decode()
    start = html.index(f'id="{heading_id}"')
    end = html.find("</section>", start)
    return html[start:end]


class TradeScreensTests(TradeTestCase):
    def cancel(self, client, reason="Plans changed"):
        return client.post(self.urls()["cancel"], {"reason": reason}, follow=True)

    def test_the_trade_page_shows_both_cards_grades_status_refresh_and_cancel(self):
        page = self.maker_client.get(self.urls()["page"])

        self.assertContains(page, "<h1>Trade with nami</h1>", html=True)
        self.assertContains(page, '<span class="stamp" id="trade-status">In progress</span>')
        self.assertContains(page, "Captain Redbeard")
        self.assertContains(page, "Sniper King")
        self.assertContains(page, "<strong>Grade:</strong> Ungraded", count=2)
        self.assertContains(page, "Refresh trade")
        self.assertContains(page, "Send message")
        self.assertContains(page, "Cancel this trade")
        self.assertContains(page, "No messages yet.")

    def test_a_graded_card_shows_its_grade_on_the_trade_page(self):
        psa = self.make_entry(self.owner, self.variant, company="PSA", grade="9.5")
        listing = self.make_listing(psa)
        self.offer(self.maker_client, listing, self.make_entry(self.maker, self.variant))
        trade = accept_offer(self.owner, Offer.objects.get(listing=listing).pk)

        page = self.owner_client.get(reverse("trades:detail", args=[trade.pk]))

        self.assertContains(page, "<strong>Grade:</strong> PSA 9.5")

    def test_each_participant_finds_the_trade_from_listings_and_the_owner_from_the_listing(self):
        trade_url = self.urls()["page"]
        listing_page = self.owner_client.get(reverse("trading:detail", args=[self.listing.pk]))
        self.assertContains(listing_page, f'href="{trade_url}"')
        self.assertNotContains(listing_page, "arrives in a later version")

        # Both participants find the trade under Active trades, at the top of
        # Listings, from their own side, with an Open trade button.
        for client, other, give, get in (
            (self.owner_client, "usopp", "Captain Redbeard", "Sniper King"),
            (self.maker_client, "nami", "Sniper King", "Captain Redbeard"),
        ):
            index = client.get(reverse("trading:index"))
            active = section(index, "active-trades-heading")
            self.assertIn("Offer accepted · Trade in progress", active)
            self.assertIn(f"With <strong>{other}</strong>", active)
            self.assertIn(f"<strong>You give:</strong> {give}", active)
            self.assertIn(f"<strong>You get:</strong> {get}", active)
            self.assertIn(f'href="{trade_url}"', active)
            self.assertIn(">Open trade<", active)
            self.assertIn("No past trades yet.", section(index, "history-heading"))
            # Active trades comes before everything else on the page.
            html = index.content.decode()
            self.assertLess(html.index("active-trades-heading"), html.index("mine-heading"))

        index = self.third_client.get(reverse("trading:index"))
        self.assertNotContains(index, trade_url)
        self.assertNotContains(index, "Active trades")

    def test_after_cancelling_the_labels_change_and_the_owner_sees_a_note_without_the_reason(self):
        self.cancel(self.maker_client, "My copy has a bent corner")
        trade_url = self.urls()["page"]

        # The cancelled trade leaves Active trades and stays reachable under
        # Trade history, for both participants.
        for client in (self.owner_client, self.maker_client):
            index = client.get(reverse("trading:index"))
            self.assertNotContains(index, "Active trades")
            history = section(index, "history-heading")
            self.assertIn('<span class="stamp">Cancelled</span>', history)
            self.assertIn(f'href="{trade_url}"', history)
        maker_index = self.maker_client.get(reverse("trading:index"))
        self.assertContains(maker_index, "Accepted: trade cancelled")
        self.assertNotContains(maker_index, "One copy of each card is reserved for this trade.")

        owner_listing = self.owner_client.get(reverse("trading:detail", args=[self.listing.pk]))
        self.assertContains(owner_listing, "A trade on this listing with usopp was cancelled on")
        self.assertContains(owner_listing, f'href="{trade_url}"')
        self.assertNotContains(owner_listing, "My copy has a bent corner")
        self.assertContains(owner_listing, "No pending offers on this listing.")

        third_listing = self.third_client.get(reverse("trading:detail", args=[self.listing.pk]))
        self.assertNotContains(third_listing, "was cancelled")
        self.assertNotContains(third_listing, trade_url)
        # A cancelled trade is still a 404 for anyone else.
        self.assertEqual(self.third_client.get(trade_url).status_code, 404)

    def test_the_maker_can_offer_again_on_the_reopened_listing(self):
        self.cancel(self.owner_client)

        response = self.offer(self.maker_client, self.listing, self.offered_entry)

        self.assertIn(
            "Offered Sniper King (Ungraded) for Captain Redbeard (Ungraded).",
            message_texts(response),
        )
        self.assertEqual(self.listing.offers.filter(status=Offer.PENDING).count(), 1)

    def test_a_reason_over_500_characters_is_refused_and_nothing_changes(self):
        response = self.cancel(self.owner_client, "x" * 501)

        self.assertContains(response, "A reason can be at most 500 characters. Yours has 501.")
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.status, Trade.ACCEPTED)
        self.assertFalse(TradeMessage.objects.exists())

        self.cancel(self.owner_client, "y" * 500)
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.status, Trade.CANCELLED)

    def test_the_listing_closes_instead_of_reopening_when_the_owner_has_no_free_copy(self):
        # Another accepted trade also holds Nami's only listed copy. The
        # services never allow this; it stands in for any state where
        # releasing this trade still leaves no free copy.
        other_listing = self.make_listing(
            self.make_entry(self.maker, self.sniper, company="PSA", grade="8")
        )
        offer = Offer.objects.create(
            listing=other_listing, maker=self.owner, variant=self.variant, entry=self.listed_entry
        )
        Trade.objects.create(
            offer=offer,
            listing=other_listing,
            owner=self.maker,
            owner_variant=self.sniper,
            owner_grading_company="PSA",
            owner_grade="8",
            maker=self.owner,
            maker_variant=self.variant,
            maker_entry=self.listed_entry,
        )

        response = self.cancel(self.owner_client)

        self.listing.refresh_from_db()
        self.assertEqual(
            (self.listing.status, self.listing.closed_reason), (Listing.CLOSED, Listing.UNAVAILABLE)
        )
        self.assertNotIn("open again", " ".join(message_texts(response)))

    def test_refresh_is_a_real_reload_that_shows_the_other_participants_changes(self):
        page_url = self.urls()["page"]
        page = self.owner_client.get(page_url)
        # Refresh trade is a GET form to the page itself, with no #fragment: a
        # link that differs from the page only by its fragment never reloads.
        self.assertContains(
            page, f'<form method="get" action="{page_url}" class="refresh-form">', html=False
        )
        self.assertContains(page, '<input type="hidden" name="refresh" value="1">', html=True)
        self.assertNotContains(page, f'href="{page_url}#thread"')
        refresh = self.owner_client.get(page_url, {"refresh": "1"})
        self.assertRedirects(refresh, f"{page_url}#thread", fetch_redirect_response=False)

        # Nami has the trade open; Usopp sends a message; Nami refreshes.
        self.assertNotContains(page, "Running ten minutes late")
        self.maker_client.post(self.urls()["message"], {"text": "Running ten minutes late"})
        refreshed = self.owner_client.get(page_url, {"refresh": "1"}, follow=True)
        self.assertContains(refreshed, "Running ten minutes late")

        # Usopp cancels; Nami refreshes and sees Cancelled and a read-only thread.
        self.cancel(self.maker_client, "Can't make it after all")
        refreshed = self.owner_client.get(page_url, {"refresh": "1"}, follow=True)
        self.assertContains(refreshed, '<span class="stamp" id="trade-status">Cancelled</span>')
        self.assertContains(refreshed, "Can&#x27;t make it after all")
        self.assertContains(refreshed, "This thread is read-only because the trade is cancelled.")
        self.assertNotContains(refreshed, "Send message")
        self.assertNotContains(refreshed, "Cancel this trade")

    def test_message_and_cancel_are_post_only_and_csrf_protected(self):
        urls = self.urls()
        for url in (urls["message"], urls["cancel"]):
            self.assertEqual(self.owner_client.get(url).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        self.assertEqual(strict.post(urls["message"], {"text": "Hi"}).status_code, 403)
        self.assertEqual(strict.post(urls["cancel"], {"reason": "No"}).status_code, 403)
        self.assertFalse(TradeMessage.objects.exists())
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.status, Trade.ACCEPTED)


class CancelTradeTests(OfferTestCase):
    RESERVED = ReservationTests.RESERVED

    def cancel(self, client, trade, reason):
        return client.post(
            reverse("trades:cancel", args=[trade.pk]), {"reason": reason}, follow=True
        )

    def accept(self, client, offer):
        return client.post(reverse("trading:accept_offer", args=[offer.pk]), follow=True)

    def test_either_participant_cancels_with_a_reason_and_both_copies_are_freed(self):
        """Phase 10, TDD behaviour 3."""
        zoro_user = User.objects.create_user(username="zoro", password="x")
        zoro = Client()
        zoro.force_login(zoro_user)
        # Nami's listing gets two offers: Usopp's only Sniper King and Zoro's card.
        self.offer(self.maker_client, self.listing, self.offered_entry)
        self.offer(zoro, self.listing, self.make_entry(zoro_user, self.sniper))
        usopps_offer = Offer.objects.get(listing=self.listing, maker=self.maker)
        zoros_offer = Offer.objects.get(listing=self.listing, maker=zoro_user)
        # Usopp also offers the same Sniper King on Zoro's own listing. Pending
        # offers reserve nothing, so this is allowed.
        zoro_listing = self.make_listing(self.make_entry(zoro_user, self.variant, quantity=1))
        self.offer(self.maker_client, zoro_listing, self.offered_entry)
        blocked_offer = Offer.objects.get(listing=zoro_listing)

        # Nami accepts Usopp's offer: Zoro's offer on her listing is declined,
        # and Usopp's offer on Zoro's listing is blocked by the reservation.
        self.accept(self.owner_client, usopps_offer)
        trade = Trade.objects.get(offer=usopps_offer)
        response = self.accept(zoro, blocked_offer)
        self.assertIn(self.RESERVED.format(card="Sniper King (Ungraded)"), message_texts(response))
        blocked_offer.refresh_from_db()
        self.assertEqual(blocked_offer.status, Offer.PENDING)

        # A reason is required: a blank one is refused and nothing changes.
        response = self.cancel(self.maker_client, trade, "   ")
        self.assertContains(response, "Give a reason for cancelling the trade.")
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.ACCEPTED)

        # Usopp, the offer maker, cancels with a reason.
        reason = "My copy has a bent corner after all"
        with captured_logs() as logs:
            response = self.cancel(self.maker_client, trade, reason)

        trade.refresh_from_db()
        self.assertEqual(
            (trade.status, trade.cancelled_by, trade.cancel_reason),
            (Trade.CANCELLED, self.maker, reason),
        )
        self.assertIsNotNone(trade.cancelled_at)
        self.assertFalse([line for line in logs if reason in line])
        # Both reservations are released, with no swap: quantities are unchanged.
        for entry in (self.listed_entry, self.offered_entry):
            entry.refresh_from_db()
            self.assertEqual((entry.quantity, free_copies(entry)), (1, 1))
        # The reason is posted in the thread, which is now read-only, and both
        # participants see it.
        cancellation = TradeMessage.objects.get(trade=trade)
        self.assertEqual(
            (cancellation.kind, cancellation.author, cancellation.text),
            (TradeMessage.CANCELLATION, self.maker, reason),
        )
        for client in (self.owner_client, self.maker_client):
            page = client.get(reverse("trades:detail", args=[trade.pk]))
            self.assertContains(page, reason)
            self.assertContains(page, '<span class="stamp" id="trade-status">Cancelled</span>')
            self.assertNotContains(page, "Send message")
            self.assertNotContains(page, "Cancel this trade")

        # Nami's listing reopens with no pending offers: Zoro's declined offer
        # stays declined. Zoro sees an open listing, but not the reason.
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.OPEN)
        self.assertFalse(self.listing.offers.filter(status=Offer.PENDING).exists())
        zoros_offer.refresh_from_db()
        self.assertEqual(zoros_offer.status, Offer.DECLINED)
        listing_page = zoro.get(reverse("trading:detail", args=[self.listing.pk]))
        self.assertEqual(listing_page.status_code, 200)
        self.assertNotContains(listing_page, reason)

        # A second cancellation, by Nami this time, is refused and changes nothing.
        response = self.cancel(self.owner_client, trade, "Changed my mind")
        self.assertIn("This trade is already cancelled. Nothing changed.", message_texts(response))
        trade.refresh_from_db()
        self.assertEqual((trade.cancelled_by, trade.cancel_reason), (self.maker, reason))
        self.assertEqual(TradeMessage.objects.filter(trade=trade).count(), 1)

        # The freed copy is available again: Zoro accepts the offer that was
        # blocked, and it reserves Usopp's Sniper King.
        self.accept(zoro, blocked_offer)
        blocked_offer.refresh_from_db()
        self.assertEqual(blocked_offer.status, Offer.ACCEPTED)
        second = Trade.objects.get(offer=blocked_offer)
        self.assertEqual(second.maker_entry, self.offered_entry)
        self.assertEqual(free_copies(self.offered_entry), 0)

        # The listing owner can cancel too: Zoro cancels his trade with Usopp.
        self.cancel(zoro, second, "Sorry, I sold mine")
        second.refresh_from_db()
        zoro_listing.refresh_from_db()
        self.assertEqual(
            (second.status, second.cancelled_by, zoro_listing.status),
            (Trade.CANCELLED, zoro_user, Listing.OPEN),
        )
        self.assertEqual(free_copies(self.offered_entry), 1)


class TradeStepTestCase(TradeTestCase):
    """Shared helpers for the sent and received steps. It has no tests of its own."""

    def step_urls(self, trade=None):
        pk = (trade or self.trade).pk
        return {
            "sent": reverse("trades:sent", args=[pk]),
            "received": reverse("trades:received", args=[pk]),
            "undo": reverse("trades:received_undo", args=[pk]),
            "cancel": reverse("trades:cancel", args=[pk]),
            "page": reverse("trades:detail", args=[pk]),
        }

    def step(self, client, name, trade=None):
        return client.post(self.step_urls(trade)[name], follow=True)

    def steps_state(self):
        self.trade.refresh_from_db()
        return {
            field: getattr(self.trade, field)
            for field in (
                "status",
                "owner_sent_at",
                "maker_sent_at",
                "owner_received_at",
                "maker_received_at",
            )
        }


class TradeStepOrderTests(TradeStepTestCase):
    def test_steps_happen_in_order_sent_is_permanent_and_cancelling_locks(self):
        """Phase 11, TDD behaviour 1."""
        urls = self.step_urls()
        not_sent_yet = (
            "You can't confirm receipt yet: nami hasn't marked Captain Redbeard sent. "
            "Nothing changed."
        )
        locked = (
            "A card has been marked sent, so this trade can no longer be cancelled. "
            "Nothing changed."
        )

        # Usopp can't confirm receipt before Nami marks her card sent.
        response = self.step(self.maker_client, "received")
        self.assertIn(not_sent_yet, message_texts(response))
        self.assertIsNone(self.steps_state()["maker_received_at"])

        # Mark my card sent opens a warning page first; opening it writes nothing.
        page = self.owner_client.get(urls["sent"])
        self.assertContains(
            page, "confirming permanently locks cancellation for both of you", status_code=200
        )
        self.assertIsNone(self.steps_state()["owner_sent_at"])

        # Nami confirms. Her sent mark is recorded and can't be marked again.
        self.step(self.owner_client, "sent")
        sent_at = self.steps_state()["owner_sent_at"]
        self.assertIsNotNone(sent_at)
        response = self.step(self.owner_client, "sent")
        self.assertIn(
            "You already marked your card sent. Nothing changed.", message_texts(response)
        )
        self.assertEqual(self.steps_state()["owner_sent_at"], sent_at)

        # Cancelling is now locked for both participants: refused with a
        # message, no change, no thread post, and no Cancel section shown.
        for client in (self.owner_client, self.maker_client):
            response = client.post(urls["cancel"], {"reason": "Changed my mind"}, follow=True)
            self.assertIn(locked, message_texts(response))
            self.assertNotContains(response, 'id="cancel-heading"')
        self.assertEqual(self.steps_state()["status"], Trade.ACCEPTED)
        self.assertFalse(TradeMessage.objects.exists())

        # Nami can't confirm receipt until Usopp marks his card sent.
        response = self.step(self.owner_client, "received")
        self.assertIn(
            "You can't confirm receipt yet: usopp hasn't marked Sniper King sent. Nothing changed.",
            message_texts(response),
        )
        self.assertIsNone(self.steps_state()["owner_received_at"])

        # Usopp confirms receipt, undoes it, and confirms again.
        self.step(self.maker_client, "received")
        self.assertIsNotNone(self.steps_state()["maker_received_at"])
        self.step(self.maker_client, "undo")
        self.assertIsNone(self.steps_state()["maker_received_at"])
        self.step(self.maker_client, "received")
        self.assertIsNotNone(self.steps_state()["maker_received_at"])

        # Once both have confirmed, the trade is completed and Usopp's receipt
        # can no longer be undone. Completion itself is TDD behaviour 2, so this
        # step stands in a completed trade directly.
        now = timezone.now()
        Trade.objects.filter(pk=self.trade.pk).update(
            status=Trade.COMPLETED, maker_sent_at=now, owner_received_at=now, completed_at=now
        )
        state = self.steps_state()
        response = self.step(self.maker_client, "undo")
        self.assertIn(
            "This trade is complete, so receipts can no longer be undone. Nothing changed.",
            message_texts(response),
        )
        self.assertEqual(self.steps_state(), state)

        # A third collector gets a 404 for every step, and nothing changes.
        self.assertEqual(self.third_client.get(urls["sent"]).status_code, 404)
        for name in ("sent", "received", "undo"):
            self.assertEqual(self.third_client.post(urls[name]).status_code, 404)
        self.assertEqual(self.steps_state(), state)


class TradeStepAccessTests(TradeStepTestCase):
    def test_steps_are_csrf_protected_posts_and_need_sign_in(self):
        urls = self.step_urls()
        # Receipt and undo are POST only. The sent page answers GET with the
        # warning, but only a POST marks the card sent.
        for name in ("received", "undo"):
            self.assertEqual(self.owner_client.get(urls[name]).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        for name in ("sent", "received", "undo"):
            self.assertEqual(strict.post(urls[name]).status_code, 403)
        anonymous = Client()
        for name in ("sent", "received", "undo"):
            for response in (anonymous.get(urls[name]), anonymous.post(urls[name])):
                self.assertRedirects(
                    response,
                    f"{reverse('accounts:login')}?next={urls[name]}",
                    fetch_redirect_response=False,
                )
        state = self.steps_state()
        self.assertEqual(
            state,
            {
                "status": Trade.ACCEPTED,
                "owner_sent_at": None,
                "maker_sent_at": None,
                "owner_received_at": None,
                "maker_received_at": None,
            },
        )

    def test_the_confirm_page_warns_and_its_back_link_changes_nothing(self):
        urls = self.step_urls()
        page = self.maker_client.get(urls["sent"])
        self.assertContains(page, "<h1>Mark your card sent?</h1>", html=True)
        self.assertContains(page, "Sniper King")
        self.assertContains(page, f'<form method="post" action="{urls["sent"]}">')
        self.assertContains(page, f'href="{urls["page"]}"')
        self.assertContains(page, "Back, change nothing")
        self.assertIsNone(self.steps_state()["maker_sent_at"])


class TradeStepScreensTests(TradeStepTestCase):
    def test_the_timeline_shows_each_step_with_its_date_or_not_yet(self):
        page = self.owner_client.get(self.step_urls()["page"])
        timeline = section(page, "steps-heading")
        today = timezone.localtime(self.trade.accepted_at).strftime("%Y-%m-%d")
        self.assertIn(f'Accepted</span> · <span class="timeline-date">{today}', timeline)
        for step in (
            "nami marked Captain Redbeard sent",
            "usopp marked Sniper King sent",
            "nami confirmed receiving Sniper King",
            "usopp confirmed receiving Captain Redbeard",
            "Completed: cards swapped",
        ):
            self.assertIn(f'{step}</span> · <span class="timeline-pending">Not yet', timeline)

        self.step(self.owner_client, "sent")
        timeline = section(self.maker_client.get(self.step_urls()["page"]), "steps-heading")
        self.assertIn(
            f'nami marked Captain Redbeard sent</span> · <span class="timeline-date">{today}',
            timeline,
        )

    def test_the_buttons_follow_each_participants_own_steps(self):
        urls = self.step_urls()

        def buttons(client):
            return section(client.get(urls["page"]), "steps-heading")

        # Before anything: each can mark sent; neither can confirm receipt yet.
        for client, other, card in (
            (self.owner_client, "usopp", "Sniper King"),
            (self.maker_client, "nami", "Captain Redbeard"),
        ):
            html = buttons(client)
            self.assertIn(f'href="{urls["sent"]}"', html)
            self.assertIn(f"You can confirm receipt once {other} marks {card} sent.", html)
            self.assertNotIn("Confirm receipt</button>", html)

        # Nami marks sent: she no longer sees the button; Usopp can confirm receipt.
        self.step(self.owner_client, "sent")
        self.assertNotIn(f'href="{urls["sent"]}"', buttons(self.owner_client))
        self.assertIn("You marked Captain Redbeard sent on", buttons(self.owner_client))
        html = buttons(self.maker_client)
        self.assertIn(f'action="{urls["received"]}"', html)
        self.assertIn("Confirm receipt</button>", html)
        self.assertNotIn("Undo my receipt", html)

        # Usopp confirms: Undo my receipt takes Confirm receipt's place.
        self.step(self.maker_client, "received")
        html = buttons(self.maker_client)
        self.assertIn(f'action="{urls["undo"]}"', html)
        self.assertIn("Undo my receipt</button>", html)
        self.assertNotIn("Confirm receipt</button>", html)

        # Undo puts Confirm receipt back and removes Undo.
        response = self.step(self.maker_client, "undo")
        self.assertIn("Your receipt confirmation was undone.", message_texts(response))
        html = buttons(self.maker_client)
        self.assertIn("Confirm receipt</button>", html)
        self.assertNotIn("Undo my receipt", html)

    def test_the_collections_change_only_after_the_second_receipt(self):
        def quantities():
            return sorted(CollectionEntry.objects.values_list("owner__username", "quantity"))

        before = quantities()
        self.step(self.owner_client, "sent")
        self.step(self.maker_client, "sent")
        response = self.step(self.maker_client, "received")
        self.assertIn(
            "You confirmed receiving Captain Redbeard. The cards swap when nami confirms too.",
            message_texts(response),
        )
        self.assertEqual(quantities(), before)

        self.step(self.owner_client, "received")
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.status, Trade.COMPLETED)
        self.assertEqual(
            sorted(
                CollectionEntry.objects.values_list("owner__username", "variant__name", "quantity")
            ),
            [("nami", "Sniper King", 1), ("usopp", "Captain Redbeard", 1)],
        )


class TradeSwapTests(TradeStepTestCase):
    def setUp(self):
        """Nami trades one of two Captain Redbeard PSA 9.5 for Usopp's only Sniper King.

        - Nami already owns one Ungraded Sniper King, so hers is raised to 2.
        - Usopp owns an Ungraded Captain Redbeard, which isn't the same grade,
          so a new PSA 9.5 entry is created for him.
        - Usopp's Sniper King is his last copy: its entry is deleted, its open
          listing (with Zoro's pending offer on it) and his pending offer on
          Zoro's listing close as "card no longer available".
        - Nami's other PSA 9.5 copy is reserved in a second active trade, with
          Zoro, which must be left alone.
        """
        OfferTestCase.setUp(self)
        self.third = User.objects.create_user(username="zoro", password="x")
        self.third_client = Client()
        self.third_client.force_login(self.third)

        # Replace the shared Ungraded listing with Nami's 2 PSA 9.5 copies.
        self.listing.delete()
        self.listed_entry.delete()
        self.listed_entry = self.make_entry(
            self.owner, self.variant, quantity=2, company="PSA", grade="9.5"
        )
        self.listing = self.make_listing(self.listed_entry)
        self.nami_sniper = self.make_entry(self.owner, self.sniper, quantity=1)
        self.usopp_redbeard = self.make_entry(self.maker, self.variant, quantity=1)

        # Usopp's only Sniper King is also listed, with Zoro offering on it, and
        # also offered on Zoro's own listing. Pending offers reserve nothing.
        self.usopp_listing = self.make_listing(self.offered_entry)
        zoro_card = self.make_entry(self.third, self.sniper, company="CGC", grade="8")
        self.zoro_offer_on_usopp = make_offer(self.third, self.usopp_listing.pk, zoro_card.pk)
        zoro_listing = self.make_listing(self.make_entry(self.third, self.variant))
        self.usopp_offer_on_zoro = make_offer(self.maker, zoro_listing.pk, self.offered_entry.pk)

        # This trade: Nami accepts Usopp's Sniper King for one PSA 9.5 Redbeard.
        self.trade = accept_offer(
            self.owner, make_offer(self.maker, self.listing.pk, self.offered_entry.pk).pk
        )
        # The second active trade: Nami offers her other PSA 9.5 copy on
        # another of Zoro's listings, and Zoro accepts.
        zoro_second = self.make_listing(self.make_entry(self.third, self.sniper, quantity=1))
        self.other_trade = accept_offer(
            self.third, make_offer(self.owner, zoro_second.pk, self.listed_entry.pk).pk
        )

    def quantities(self):
        """Every collection entry as (owner, card, grade) -> quantity."""
        return {
            (e.owner.username, e.variant.name, e.grade_label): e.quantity
            for e in CollectionEntry.objects.select_related("owner", "variant")
        }

    def test_both_receipts_swap_one_copy_each_way_once_in_one_transaction(self):
        """Phase 11, TDD behaviour 2."""
        before = self.quantities()
        self.step(self.owner_client, "sent")
        self.step(self.maker_client, "sent")
        self.step(self.maker_client, "received")

        # If anything in the final step fails, the whole transaction rolls back:
        # the final receipt isn't recorded and no collection changes.
        with mock.patch("trading.services.close_for_lost_entry", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                confirm_receipt(self.owner, self.trade.pk)
        state = self.steps_state()
        self.assertEqual((state["status"], state["owner_received_at"]), (Trade.ACCEPTED, None))
        self.assertEqual(self.quantities(), before)

        # Nami confirms receipt: the second receipt completes the trade.
        response = self.step(self.owner_client, "received")
        self.assertIn(
            "Both receipts confirmed. Sniper King (Ungraded) was added to your collection "
            "and Captain Redbeard (PSA 9.5) was removed.",
            message_texts(response),
        )
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.status, Trade.COMPLETED)
        self.assertIsNotNone(self.trade.completed_at)

        # One copy out and one in for each collector, at its grade.
        expected = dict(before)
        expected[("nami", "Captain Redbeard", "PSA 9.5")] = 1  # 2 - 1
        expected[("nami", "Sniper King", "Ungraded")] = 2  # existing entry raised
        del expected[("usopp", "Sniper King", "Ungraded")]  # last copy, deleted at 0
        expected[("usopp", "Captain Redbeard", "PSA 9.5")] = 1  # new entry, grade kept
        self.assertEqual(self.quantities(), expected)
        # Usopp's Ungraded Redbeard is a separate entry and is untouched.
        self.usopp_redbeard.refresh_from_db()
        self.assertEqual(self.usopp_redbeard.quantity, 1)

        # Nami's remaining PSA 9.5 copy is still reserved in the other trade.
        self.listed_entry.refresh_from_db()
        self.assertEqual(free_copies(self.listed_entry), 0)
        self.other_trade.refresh_from_db()
        self.assertEqual(self.other_trade.status, Trade.ACCEPTED)
        self.assertEqual(self.other_trade.maker_entry, self.listed_entry)

        # This trade's listing ends Completed. Everything that needed Usopp's
        # last Sniper King closes as "card no longer available".
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.COMPLETED)
        self.usopp_listing.refresh_from_db()
        self.assertEqual(
            (self.usopp_listing.status, self.usopp_listing.closed_reason),
            (Listing.CLOSED, Listing.UNAVAILABLE),
        )
        for offer in (self.zoro_offer_on_usopp, self.usopp_offer_on_zoro):
            offer.refresh_from_db()
            self.assertEqual(offer.status, Offer.CLOSED)
        self.assertEqual(self.trade.offer.status, Offer.ACCEPTED)

        # Retrying either receipt changes nothing.
        after = self.quantities()
        for client in (self.owner_client, self.maker_client):
            response = self.step(client, "received")
            self.assertIn("This trade is complete. Nothing changed.", message_texts(response))
        self.assertEqual(self.quantities(), after)

        # History still shows both printings and grades after Usopp's entry is gone.
        self.trade.refresh_from_db()
        self.assertIsNone(self.trade.maker_entry)
        for client in (self.owner_client, self.maker_client):
            page = client.get(self.step_urls()["page"])
            self.assertContains(page, '<span class="stamp" id="trade-status">Completed</span>')
            self.assertContains(page, "<strong>Grade:</strong> PSA 9.5")
            self.assertContains(page, "<strong>Grade:</strong> Ungraded")
            self.assertContains(page, "Completed: cards swapped")
            self.assertContains(page, "This thread is read-only because the trade is completed.")
            self.assertNotContains(page, "Confirm receipt")
            history = section(client.get(reverse("trading:index")), "history-heading")
            self.assertIn('<span class="stamp">Completed</span>', history)
            self.assertIn("Sniper King", history)
        listing_page = self.owner_client.get(reverse("trading:detail", args=[self.listing.pk]))
        self.assertContains(listing_page, '<span class="stamp">Completed</span>')
        self.assertContains(listing_page, "Traded with usopp on")
        self.assertContains(listing_page, f'href="{self.step_urls()["page"]}"')
        maker_index = self.maker_client.get(reverse("trading:index"))
        self.assertContains(maker_index, "Accepted: trade completed")


class SamePrintingSwapTests(TradeStepTestCase):
    def setUp(self):
        """Nami and Usopp trade an Ungraded Captain Redbeard for an Ungraded Captain Redbeard.

        Nami's only copy is listed, and she also has a pending offer made with
        it on Zoro's listing. Usopp has 2 copies: one offered here and one
        reserved in an accepted trade with Zoro.
        """
        OfferTestCase.setUp(self)
        self.third = User.objects.create_user(username="zoro", password="x")
        self.usopp_redbeard = self.make_entry(self.maker, self.variant, quantity=2)
        zoro_listing = self.make_listing(self.make_entry(self.third, self.sniper))
        self.nami_offer_on_zoro = make_offer(self.owner, zoro_listing.pk, self.listed_entry.pk)
        zoro_second = self.make_listing(
            self.make_entry(self.third, self.sniper, company="PSA", grade="10")
        )
        self.usopp_other_trade = accept_offer(
            self.third, make_offer(self.maker, zoro_second.pk, self.usopp_redbeard.pk).pk
        )
        self.trade = accept_offer(
            self.owner, make_offer(self.maker, self.listing.pk, self.usopp_redbeard.pk).pk
        )

    def test_same_printing_and_grade_keeps_both_entries_quantities_and_links(self):
        for client in (self.owner_client, self.maker_client):
            self.step(client, "sent")
        for client in (self.maker_client, self.owner_client):
            self.step(client, "received")
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.status, Trade.COMPLETED)

        # Same entries, same quantities: neither touched 0, so nothing was deleted.
        for entry, quantity, free in ((self.listed_entry, 1, 1), (self.usopp_redbeard, 2, 1)):
            entry.refresh_from_db()
            self.assertEqual((entry.quantity, free_copies(entry)), (quantity, free))
        self.assertEqual(
            (self.trade.owner_entry, self.trade.maker_entry),
            (self.listed_entry, self.usopp_redbeard),
        )
        # Usopp's other trade still reserves his other copy, and Nami's pending
        # offer made with her copy stays pending.
        self.usopp_other_trade.refresh_from_db()
        self.assertEqual(
            (self.usopp_other_trade.status, self.usopp_other_trade.maker_entry),
            (Trade.ACCEPTED, self.usopp_redbeard),
        )
        self.nami_offer_on_zoro.refresh_from_db()
        self.assertEqual(self.nami_offer_on_zoro.status, Offer.PENDING)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.COMPLETED)


class OverlappingReceiptTests(TransactionTestCase):
    """Both final receipts at once, on separate database connections, one per thread.

    TransactionTestCase commits each write, so the threads' connections really
    share the file-backed test database and its IMMEDIATE write lock.
    """

    def test_overlapping_final_receipts_swap_exactly_once(self):
        """Phase 11, TDD behaviour 3."""
        owner = User.objects.create_user(username="nami", password="x")
        maker = User.objects.create_user(username="usopp", password="x")
        redbeard = make_variant()
        sniper = make_variant(provider_id="demo-st99-001", name="Sniper King", number="ST99-001")
        listed = CollectionEntry.objects.create(owner=owner, variant=redbeard, quantity=2)
        offered = CollectionEntry.objects.create(owner=maker, variant=sniper, quantity=2)
        listing = Listing.objects.create(owner=owner, variant=redbeard, entry=listed)
        trade = accept_offer(owner, make_offer(maker, listing.pk, offered.pk).pk)
        mark_sent(owner, trade.pk)
        mark_sent(maker, trade.pk)

        # Both start together. A short pause after each trade lookup widens the
        # window in which, without the write lock, each would see the other's
        # receipt missing, or both would see both receipts and swap twice.
        start = threading.Barrier(2)
        results = {}
        real_lookup = participant_trades

        def slow_lookup(user):
            trades = real_lookup(user)
            time.sleep(0.2)
            return trades

        def receive(user):
            try:
                start.wait(timeout=5)
                results[user.username] = ("ok", confirm_receipt(user, trade.pk).status)
            except Exception as error:  # noqa: BLE001 - reported by the assertions below
                results[user.username] = ("error", repr(error))
            finally:
                connection.close()  # this thread's own connection

        with mock.patch("trading.services.participant_trades", side_effect=slow_lookup):
            threads = [threading.Thread(target=receive, args=(user,)) for user in (owner, maker)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)

        # Both receipts are recorded, one of them completes the trade, and
        # neither request fails.
        self.assertEqual(sorted(outcome for outcome, _ in results.values()), ["ok", "ok"], results)
        self.assertIn(Trade.COMPLETED, [status for _, status in results.values()], results)
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.COMPLETED)
        self.assertIsNotNone(trade.owner_received_at)
        self.assertIsNotNone(trade.maker_received_at)

        # Exactly one copy moved each way.
        quantities = {
            (e.owner.username, e.variant.name): e.quantity
            for e in CollectionEntry.objects.select_related("owner", "variant")
        }
        self.assertEqual(
            quantities,
            {
                ("nami", "Captain Redbeard"): 1,
                ("nami", "Sniper King"): 1,
                ("usopp", "Sniper King"): 1,
                ("usopp", "Captain Redbeard"): 1,
            },
        )
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.COMPLETED)


TR_IMAGE = tcgplayer_image("564551")
SHANKS_IMAGE = tcgplayer_image("454665")
UNLISTED_IMAGE = tcgplayer_image("777777")
HIDDEN_FALLBACK_LINK = '<p class="tcgplayer-link thumbnail-fallback" hidden>'
VISIBLE_LINK = '<p class="tcgplayer-link">'


@override_settings(
    LIVE_CARD_THUMBNAILS=True,
    CATALOG_PROVIDER="tcgapi",
    PRICING_PROVIDER="tcgapi",
    TCGAPI_KEY="test-key",
)
class TradingThumbnailTests(TestCase):
    """Story 94: trading pages show each card's saved artwork, with the usual fallback.

    Live providers are selected, but the network is stubbed to fail: opening a
    trading page must never ask the catalog or pricing provider for anything.
    Nami lists her Monkey.D.Luffy (TR); she also owns an unlisted card that no
    one else should see. Usopp offers his Shanks (Parallel). Zoro is a third
    collector.
    """

    def setUp(self):
        patcher = mock.patch(
            "catalog.providers.urllib.request.urlopen",
            side_effect=AssertionError("a trading page made a provider request"),
        )
        self.urlopen = patcher.start()
        self.addCleanup(patcher.stop)

        self.owner = User.objects.create_user(username="nami", password="x")
        self.maker = User.objects.create_user(username="usopp", password="x")
        self.third = User.objects.create_user(username="zoro", password="x")
        self.tr = self.live_variant("704647", "564551", "Monkey.D.Luffy (TR)", "OP07-109")
        self.shanks = self.live_variant("455216", "454665", "Shanks (Parallel)", "OP01-120")
        unlisted = self.live_variant("999001", "777777", "Nami (Unlisted)", "OP99-777")

        listed = CollectionEntry.objects.create(owner=self.owner, variant=self.tr, quantity=1)
        CollectionEntry.objects.create(owner=self.owner, variant=unlisted, quantity=1)
        self.offered = CollectionEntry.objects.create(
            owner=self.maker, variant=self.shanks, quantity=1
        )
        self.listing = Listing.objects.create(
            owner=self.owner, variant=self.tr, grading_company=UNGRADED, grade="", entry=listed
        )
        self.owner_client = self.client_for(self.owner)
        self.maker_client = self.client_for(self.maker)
        self.third_client = self.client_for(self.third)

    def tearDown(self):
        self.urlopen.assert_not_called()

    def live_variant(self, provider_id, tcgplayer_id, name, number, image=True):
        return make_variant(
            provider="tcgapi",
            provider_id=provider_id,
            tcgplayer_id=tcgplayer_id,
            name=name,
            number=number,
            is_demo=False,
            image_url=tcgplayer_image(tcgplayer_id) if image else "",
        )

    def client_for(self, user):
        client = Client()
        client.force_login(user)
        return client

    def listing_page(self, client, **params):
        return client.get(reverse("trading:detail", args=[self.listing.pk]), params)

    def make_offer(self):
        return make_offer(self.maker, self.listing.pk, self.offered.pk)

    def accept(self):
        return accept_offer(self.owner, self.make_offer().pk)

    def trade_page(self, client, trade):
        return client.get(reverse("trades:detail", args=[trade.pk]))

    def assert_artwork(self, page, images):
        """Exactly these images, each with its placeholder and link hidden as the fallback."""
        self.assertEqual(page.status_code, 200)
        self.assertEqual(live_thumbnails(page), images)
        self.assertContains(page, 'referrerpolicy="no-referrer"', count=len(images))
        self.assertContains(
            page, 'class="card-placeholder thumbnail-fallback" role="img"', count=len(images)
        )
        self.assertContains(page, HIDDEN_FALLBACK_LINK, count=len(images))
        self.assertNotContains(page, UNLISTED_IMAGE)

    def test_browse_listings_shows_the_listed_printings_artwork(self):
        page = self.maker_client.get(reverse("trading:index"))

        self.assert_artwork(page, [TR_IMAGE])
        self.assertContains(page, 'alt="Catalog image of Monkey.D.Luffy (TR), OP07-109"')
        self.assertContains(page, tcgplayer_link("564551"), count=1, html=True)

    def test_listing_detail_and_the_chosen_offer_show_each_sides_artwork(self):
        page = self.listing_page(self.maker_client)
        self.assert_artwork(page, [TR_IMAGE])

        # Choosing a card to offer (a GET) previews it with its artwork.
        page = self.listing_page(self.maker_client, offer_q="Shanks", pick=self.offered.pk)
        self.assert_artwork(page, [TR_IMAGE, SHANKS_IMAGE])
        self.assertIn(SHANKS_IMAGE, section(page, "your-offer-heading"))

    def test_a_pending_offer_shows_both_cards_to_each_collector(self):
        self.make_offer()

        maker_page = self.listing_page(self.maker_client)
        self.assert_artwork(maker_page, [TR_IMAGE, SHANKS_IMAGE])
        self.assertContains(maker_page, 'id="my-pending-offer"')

        owner_page = self.listing_page(self.owner_client)
        self.assert_artwork(owner_page, [TR_IMAGE, SHANKS_IMAGE])
        self.assertIn(SHANKS_IMAGE, section(owner_page, "offers-heading"))

    def test_an_accepted_trade_shows_both_cards_and_keeps_its_visibility_rules(self):
        trade = self.accept()

        self.assert_artwork(self.listing_page(self.owner_client), [TR_IMAGE, SHANKS_IMAGE])
        for client in (self.owner_client, self.maker_client):
            page = self.trade_page(client, trade)
            self.assert_artwork(page, [TR_IMAGE, SHANKS_IMAGE])
            self.assertIn(TR_IMAGE, section(page, "owner-card-heading"))
            self.assertIn(SHANKS_IMAGE, section(page, "maker-card-heading"))

        # A third collector still can't open the trade.
        self.assertEqual(self.trade_page(self.third_client, trade).status_code, 404)

    def test_a_completed_trade_shows_both_cards(self):
        trade = self.accept()
        for user in (self.owner, self.maker):
            mark_sent(user, trade.pk)
        for user in (self.owner, self.maker):
            confirm_receipt(user, trade.pk)
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.COMPLETED)

        for client in (self.owner_client, self.maker_client):
            self.assert_artwork(self.trade_page(client, trade), [TR_IMAGE, SHANKS_IMAGE])
        self.assertEqual(self.trade_page(self.third_client, trade).status_code, 404)

    def test_a_card_without_a_saved_image_keeps_the_placeholder_and_visible_link(self):
        self.shanks.image_url = ""
        self.shanks.save()
        trade = self.accept()

        page = self.trade_page(self.maker_client, trade)

        self.assertEqual(live_thumbnails(page), [TR_IMAGE])
        maker_side = section(page, "maker-card-heading")
        self.assertIn("Image not shown", maker_side)
        self.assertIn(VISIBLE_LINK, maker_side)
        self.assertIn("https://www.tcgplayer.com/product/454665", maker_side)

    @override_settings(LIVE_CARD_THUMBNAILS=False)
    def test_with_thumbnails_off_trading_pages_show_placeholders_and_visible_links(self):
        browse = self.maker_client.get(reverse("trading:index"))
        preview = self.listing_page(self.maker_client, offer_q="Shanks", pick=self.offered.pk)
        trade = self.accept()
        pages = [
            browse,
            preview,
            self.listing_page(self.owner_client),
            self.trade_page(self.owner_client, trade),
            self.trade_page(self.maker_client, trade),
        ]

        for page in pages:
            self.assertEqual(live_thumbnails(page), [])
            self.assertNotContains(page, 'thumbnail-fallback"')  # no hidden fallbacks
            self.assertNotContains(page, TR_IMAGE)
            self.assertNotContains(page, SHANKS_IMAGE)
            self.assertContains(page, tcgplayer_link("564551"), count=1, html=True)
        for page in pages[1:]:
            self.assertContains(page, "Image not shown", count=2)
            self.assertContains(page, VISIBLE_LINK, count=2)
            self.assertContains(page, tcgplayer_link("454665"), count=1, html=True)

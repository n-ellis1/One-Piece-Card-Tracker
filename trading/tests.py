from unittest import mock

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from collection.availability import free_copies
from collection.grades import UNGRADED
from collection.models import CollectionEntry
from collection.tests import make_variant, message_texts

from .models import Listing, Offer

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

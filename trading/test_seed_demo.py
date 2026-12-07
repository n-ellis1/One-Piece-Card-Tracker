"""Tests for the seed_demo management command (user story 90, Phase 12)."""

from contextlib import contextmanager
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import TestCase, override_settings

from accounts.models import DemoAccount
from catalog.models import CardVariant, PriceEstimate
from collection.availability import free_copies
from collection.grades import UNGRADED
from collection.models import CollectionEntry
from collection.services import remove_copies
from collection.tests import make_variant

from .models import Listing, Offer, Trade, TradeMessage
from .services import (
    accept_offer,
    confirm_receipt,
    create_listing,
    make_offer,
    mark_sent,
    post_trade_message,
    withdraw_offer,
)

User = get_user_model()

DEMO_USERNAMES = ("demo_ana", "demo_ben")
DEMO_PASSWORD = "demo-collector-pass"

# The agreed starting collections: (provider_id, grading company, grade) -> quantity.
ANA_START = {
    ("demo-op99-001", UNGRADED, ""): 2,
    ("demo-op99-001", "PSA", "10"): 1,
    ("demo-op99-002", UNGRADED, ""): 1,
    ("demo-op99-003", UNGRADED, ""): 3,
}
BEN_START = {
    ("demo-op99-001-p", UNGRADED, ""): 1,
    ("demo-op99-003-r", UNGRADED, ""): 2,
    ("demo-st99-001", UNGRADED, ""): 1,
}


def entries_of(username):
    return {
        (e.variant.provider_id, e.grading_company, e.grade): e.quantity
        for e in CollectionEntry.objects.filter(owner__username=username).select_related("variant")
    }


def demo_snapshot():
    """The demo users' data in a comparable form, without pks or timestamps."""
    return {
        "users": sorted(
            User.objects.filter(username__in=DEMO_USERNAMES).values_list("username", flat=True)
        ),
        "markers": DemoAccount.objects.count(),
        "entries": {name: entries_of(name) for name in DEMO_USERNAMES},
        "listings": sorted(
            (
                listing.owner.username,
                listing.variant.provider_id,
                listing.grading_company,
                listing.grade,
                listing.status,
            )
            for listing in Listing.objects.select_related("owner", "variant")
        ),
        "offers": sorted(
            (o.maker.username, o.listing.variant.provider_id, o.variant.provider_id, o.status)
            for o in Offer.objects.select_related("maker", "variant", "listing__variant")
        ),
        "trades": sorted(
            (
                t.owner.username,
                t.owner_variant.provider_id,
                t.maker.username,
                t.maker_variant.provider_id,
                t.status,
                t.owner_sent_at is None,
                t.maker_sent_at is None,
                t.owner_received_at is None,
                t.maker_received_at is None,
            )
            for t in Trade.objects.select_related(
                "owner", "maker", "owner_variant", "maker_variant"
            )
        ),
        "messages": TradeMessage.objects.count(),
    }


@override_settings(
    DEBUG=True, CATALOG_PROVIDER="demo", VISION_PROVIDER="demo", PRICING_PROVIDER="demo"
)
class SeedDemoTestCase(TestCase):
    """Shared setup for seed_demo tests. It has no tests of its own.

    The test runner turns DEBUG off, so these tests turn it back on: the
    command refuses to run without it.
    """

    def seed(self, *args):
        out = StringIO()
        call_command("seed_demo", *args, stdout=out)
        return out.getvalue()


class SeedDemoStartingStateTests(SeedDemoTestCase):
    def test_first_run_creates_starting_state_and_a_rerun_keeps_progress(self):
        self.seed()

        # Two marked demo collectors who can sign in with the published password.
        for username in DEMO_USERNAMES:
            user = User.objects.filter(username=username).first()
            self.assertIsNotNone(user, f"{username} was not created")
            self.assertTrue(DemoAccount.objects.filter(user=user).exists(), username)
            self.assertTrue(user.check_password(DEMO_PASSWORD), username)
        ana = User.objects.get(username="demo_ana")
        ben = User.objects.get(username="demo_ben")

        # Sample collections from the fictional demo catalog only.
        self.assertEqual(entries_of("demo_ana"), ANA_START)
        self.assertEqual(entries_of("demo_ben"), BEN_START)
        self.assertFalse(
            CollectionEntry.objects.filter(owner__in=[ana, ben], variant__is_demo=False).exists()
        )

        # One open listing, Ben's Swordsman Kaito (Reprint), with no offers yet.
        open_listing = Listing.objects.get(status=Listing.OPEN)
        self.assertEqual(open_listing.owner, ben)
        self.assertEqual(open_listing.variant.provider_id, "demo-op99-003-r")
        self.assertFalse(open_listing.offers.exists())

        # A separate accepted trade: Ana's Redbeard for Ben's Redbeard (Parallel),
        # with nothing marked sent or received and an empty thread.
        trade = Trade.objects.get()
        self.assertEqual(trade.status, Trade.ACCEPTED)
        self.assertEqual((trade.owner, trade.maker), (ana, ben))
        self.assertEqual(trade.owner_variant.provider_id, "demo-op99-001")
        self.assertEqual(trade.owner_grading_company, UNGRADED)
        self.assertEqual(trade.maker_variant.provider_id, "demo-op99-001-p")
        self.assertFalse(trade.has_started)
        self.assertEqual(trade.listing.status, Listing.IN_TRADE)
        self.assertNotEqual(trade.listing, open_listing)
        self.assertFalse(trade.messages.exists())
        self.assertEqual(free_copies(trade.owner_entry), 1)  # 2 copies, 1 reserved
        self.assertEqual(free_copies(trade.maker_entry), 0)  # Ben's only copy

        # A collector moves the walkthrough on, then the command runs again.
        mark_sent(ana, trade.pk)
        post_trade_message(ben, trade.pk, "Got your tracking number, thanks.")
        ben.set_password("bens-own-new-password")
        ben.save()
        progress = demo_snapshot()

        output = self.seed()

        self.assertIn("Demo data already exists", output)
        self.assertIn("--reset", output)
        self.assertEqual(demo_snapshot(), progress)
        trade.refresh_from_db()
        self.assertIsNotNone(trade.owner_sent_at)
        self.assertEqual(trade.messages.count(), 1)
        ben.refresh_from_db()
        self.assertTrue(ben.check_password("bens-own-new-password"))


class SeedDemoResetTests(SeedDemoTestCase):
    def test_reset_restores_the_starting_state_and_passwords_without_duplicates(self):
        # A collector with no demo trading activity, whose data a reset must not touch.
        nami = User.objects.create_user(username="nami", password="x")
        nami_entry = CollectionEntry.objects.create(
            owner=nami, variant=make_variant(), grading_company=UNGRADED, grade="", quantity=4
        )

        self.seed()
        start = demo_snapshot()
        variants = CardVariant.objects.count()
        estimates = PriceEstimate.objects.count()
        ana = User.objects.get(username="demo_ana")
        ben = User.objects.get(username="demo_ben")

        # The walkthrough runs to the end, and then some: the demo trade completes,
        # Ana offers on Ben's open listing, removes a card, and both change passwords.
        trade = Trade.objects.get()
        mark_sent(ana, trade.pk)
        mark_sent(ben, trade.pk)
        post_trade_message(ana, trade.pk, "Sent it this morning.")
        confirm_receipt(ana, trade.pk)
        confirm_receipt(ben, trade.pk)
        open_listing = Listing.objects.get(status=Listing.OPEN)
        kaito = CollectionEntry.objects.get(owner=ana, variant__provider_id="demo-op99-003")
        make_offer(ana, open_listing.pk, kaito.pk)
        mira = CollectionEntry.objects.get(owner=ana, variant__provider_id="demo-op99-002")
        remove_copies(ana, mira.pk, 1)
        for user in (ana, ben):
            user.set_password("changed-by-the-collector")
            user.save()
        self.assertNotEqual(demo_snapshot(), start)

        output = self.seed("--reset")

        self.assertIn("Reset the demo data", output)
        self.assertEqual(demo_snapshot(), start)
        for username in DEMO_USERNAMES:
            self.assertEqual(User.objects.filter(username=username).count(), 1)
            self.assertTrue(User.objects.get(username=username).check_password(DEMO_PASSWORD))
        self.assertEqual(DemoAccount.objects.count(), 2)
        self.assertEqual(CardVariant.objects.count(), variants)
        self.assertEqual(PriceEstimate.objects.count(), estimates)
        nami_entry.refresh_from_db()
        self.assertEqual(nami_entry.quantity, 4)


@contextmanager
def rolled_back():
    """Run a subtest's setup and command, then undo them, so subtests stay independent."""
    with transaction.atomic():
        yield
        transaction.set_rollback(True)


def full_snapshot():
    """Everything a refused run must leave alone, passwords included."""
    return {
        **demo_snapshot(),
        "all_users": sorted(User.objects.values_list("username", "password")),
        "all_entries": sorted(
            CollectionEntry.objects.values_list("owner__username", "variant_id", "quantity")
        ),
        "variants": CardVariant.objects.count(),
        "estimates": PriceEstimate.objects.count(),
    }


class SeedDemoRefusalTests(SeedDemoTestCase):
    def assert_refused(self, args, expected_text):
        before = full_snapshot()
        try:
            self.seed(*args)
        except CommandError as refused:
            self.assertIn(expected_text, str(refused))
        except Exception as error:  # any other failure isn't a clean refusal
            self.fail(f"Not refused with a CommandError: {error!r}")
        else:
            self.fail("Not refused: the command ran.")
        self.assertEqual(full_snapshot(), before)

    def test_refuses_before_any_change(self):
        # Outside debug and demo mode, on a first run and on a reset.
        for args in ((), ("--reset",)):
            with (
                self.subTest("DEBUG off", args=args),
                override_settings(DEBUG=False),
                rolled_back(),
            ):
                self.assert_refused(args, "DEBUG")
            for setting, value in (
                ("CATALOG_PROVIDER", "tcgapi"),
                ("VISION_PROVIDER", "grok"),
                ("PRICING_PROVIDER", "tcgapi"),
            ):
                with (
                    self.subTest(setting, args=args),
                    override_settings(**{setting: value}),
                    rolled_back(),
                ):
                    self.assert_refused(args, setting)

        # A demo username that belongs to an account the command didn't create.
        for args in ((), ("--reset",)):
            with self.subTest("unmarked username", args=args), rolled_back():
                User.objects.create_user(username="demo_ben", password="someone-else")
                self.assert_refused(args, "demo_ben")

        # The demo data is seeded, and a reset would delete records shared with a
        # non-demo collector. The demo users' changed passwords must survive too.
        self.seed()
        ana = User.objects.get(username="demo_ana")
        ben = User.objects.get(username="demo_ben")
        for user in (ana, ben):
            user.set_password("changed-by-the-collector")
            user.save()
        nami = User.objects.create_user(username="nami", password="x")
        nami_entry = CollectionEntry.objects.create(
            owner=nami, variant=CardVariant.objects.get(provider_id="demo-st99-001"), quantity=1
        )
        bens_listing = Listing.objects.get(status=Listing.OPEN)
        ana_kaito = CollectionEntry.objects.get(owner=ana, variant__provider_id="demo-op99-003")
        ben_bram = CollectionEntry.objects.get(owner=ben, variant__provider_id="demo-st99-001")

        def nami_offers_on_a_demo_listing():
            offer = make_offer(nami, bens_listing.pk, nami_entry.pk)
            withdraw_offer(nami, offer.pk)  # even a withdrawn offer is shared history

        def a_demo_user_offers_on_namis_listing():
            listing = create_listing(nami, nami_entry.pk)
            make_offer(ana, listing.pk, ana_kaito.pk)

        def a_trade_with_nami():
            listing = create_listing(nami, nami_entry.pk)
            accept_offer(nami, make_offer(ben, listing.pk, ben_bram.pk).pk)

        for activity in (
            nami_offers_on_a_demo_listing,
            a_demo_user_offers_on_namis_listing,
            a_trade_with_nami,
        ):
            with self.subTest(activity.__name__), rolled_back():
                activity()
                self.assert_refused(("--reset",), "non-demo")
                for user in (ana, ben):
                    user.refresh_from_db()
                    self.assertTrue(user.check_password("changed-by-the-collector"))


class SeedDemoRollbackTests(SeedDemoTestCase):
    def test_a_failed_reset_restores_the_previous_demo_state(self):
        self.seed()
        ana = User.objects.get(username="demo_ana")
        ben = User.objects.get(username="demo_ben")
        trade = Trade.objects.get()
        mark_sent(ana, trade.pk)
        post_trade_message(ben, trade.pk, "Tracking number is in the post.")
        for user in (ana, ben):
            user.set_password("changed-by-the-collector")
            user.save()
        before = full_snapshot()

        seen_during_rebuild = {}

        def fail_after_clearing(*args, **kwargs):
            # By now the reset has cleared the old data and reset the passwords.
            seen_during_rebuild["old trade gone"] = not Trade.objects.filter(pk=trade.pk).exists()
            seen_during_rebuild["passwords reset"] = all(
                User.objects.get(pk=user.pk).check_password(DEMO_PASSWORD) for user in (ana, ben)
            )
            raise RuntimeError("accept_offer failed during the rebuild")

        with (
            mock.patch(
                "trading.management.commands.seed_demo.accept_offer",
                side_effect=fail_after_clearing,
            ),
            self.assertRaisesMessage(RuntimeError, "accept_offer failed during the rebuild"),
        ):
            self.seed("--reset")

        self.assertEqual(seen_during_rebuild, {"old trade gone": True, "passwords reset": True})
        self.assertEqual(full_snapshot(), before)  # records and password hashes
        trade.refresh_from_db()
        self.assertIsNotNone(trade.owner_sent_at)
        self.assertEqual(trade.messages.count(), 1)
        for user in (ana, ben):
            user.refresh_from_db()
            self.assertTrue(user.check_password("changed-by-the-collector"))

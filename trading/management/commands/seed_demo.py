"""Create the demo collectors and their walkthrough data (user story 90).

The starting state is built through the app's own services, so it obeys the
same free-copy, listing and acceptance rules as real use:

- demo_ana and demo_ben, each marked with a DemoAccount;
- their sample collections from the fictional demo catalog;
- Ben's open listing of Swordsman Kaito (Reprint), with no offers;
- a separate accepted trade: Ana's Captain Redbeard for Ben's Captain Redbeard
  (Parallel), with neither card marked sent.

A normal rerun changes nothing, so a walkthrough in progress is kept, and so
are passwords the collectors changed. `--reset` deletes the demo collectors'
data, keeps their accounts and markers, restores the published password and
rebuilds the starting state, all in one transaction.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from accounts.models import DemoAccount
from catalog import demo_catalog
from catalog.providers import DEMO, CatalogCard
from collection.grades import UNGRADED
from collection.models import CollectionEntry
from collection.services import add_confirmed_copy
from trading.models import Listing, Offer, Trade
from trading.services import accept_offer, create_listing, make_offer

ANA = "demo_ana"
BEN = "demo_ben"
USERNAMES = (ANA, BEN)
# Published in the README, so it must never protect anything but demo data.
PASSWORD = "demo-collector-pass"

PROVIDER_SETTINGS = ("CATALOG_PROVIDER", "VISION_PROVIDER", "PRICING_PROVIDER")

# username -> [(provider_id, grading company, grade, quantity)]
COLLECTIONS = {
    ANA: [
        ("demo-op99-001", UNGRADED, "", 2),
        ("demo-op99-001", "PSA", "10", 1),
        ("demo-op99-002", UNGRADED, "", 1),
        ("demo-op99-003", UNGRADED, "", 3),
    ],
    BEN: [
        ("demo-op99-001-p", UNGRADED, "", 1),
        ("demo-op99-003-r", UNGRADED, "", 2),
        ("demo-st99-001", UNGRADED, "", 1),
    ],
}


def demo_card(provider_id):
    row = next(r for r in demo_catalog.CARDS if r["provider_id"] == provider_id)
    return CatalogCard(provider=DEMO, **row)


class Command(BaseCommand):
    help = (
        "Create two demo collectors, their sample collections, one open listing "
        "and an accepted trade."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete the demo collectors' data and rebuild the starting state.",
        )

    def handle(self, *args, **options):
        # Settings first, before the database is touched at all.
        self.check_demo_mode()
        # Every database check runs inside the same transaction as the writes,
        # before anything is deleted or any password is reset. Deleting and
        # rebuilding commit together: if anything fails, the previous demo
        # state is left exactly as it was.
        with transaction.atomic():
            self.check_accounts()
            exists = DemoAccount.objects.filter(user__username__in=USERNAMES).exists()
            if exists and not options["reset"]:
                self.stdout.write(
                    "Demo data already exists, so nothing was changed. "
                    "Run `manage.py seed_demo --reset` to rebuild the starting state."
                )
                return
            if exists:
                self.check_no_shared_history()
                self.clear()
            self.build()
        summary = (
            f"the demo collectors {ANA} and {BEN} (password: {PASSWORD}), "
            "their sample collections, one open listing and an accepted trade."
        )
        if exists:
            self.stdout.write(self.style.SUCCESS(f"Reset the demo data: rebuilt {summary}"))
        else:
            self.stdout.write(self.style.SUCCESS(f"Created {summary}"))

    def check_demo_mode(self):
        """Refuse unless DEBUG is on and every provider is the demo one.

        The demo accounts' password is published in the README, so they must
        never exist on a production setup or beside live provider data.
        """
        if not settings.DEBUG:
            raise CommandError(
                "seed_demo runs only with DEBUG on (DJANGO_DEBUG=True), because the demo "
                "accounts' password is published. Nothing was changed."
            )
        for setting in PROVIDER_SETTINGS:
            value = getattr(settings, setting, DEMO)
            if value != DEMO:
                raise CommandError(
                    f"seed_demo runs only in demo mode, but {setting} is {value!r}. "
                    f"Set {setting}=demo in .env and try again. Nothing was changed."
                )

    def check_accounts(self):
        """Refuse when a demo username belongs to an account this command didn't create."""
        User = get_user_model()
        for user in User.objects.filter(username__in=USERNAMES):
            if not DemoAccount.objects.filter(user=user).exists():
                raise CommandError(
                    f"The username {user.username} belongs to an account seed_demo didn't "
                    "create, so it won't be used or changed. Nothing was changed."
                )

    def check_no_shared_history(self):
        """Refuse a reset that would delete records a non-demo collector shares.

        Any offer between a demo collector and a non-demo one counts, whatever
        its status (a withdrawn or declined offer is history too), and so does
        any trade between them.
        """
        demo = DemoAccount.objects.values("user")
        shared_offers = Offer.objects.filter(
            (Q(maker__in=demo) & ~Q(listing__owner__in=demo))
            | (Q(listing__owner__in=demo) & ~Q(maker__in=demo))
        )
        shared_trades = Trade.objects.filter(
            (Q(owner__in=demo) & ~Q(maker__in=demo)) | (Q(maker__in=demo) & ~Q(owner__in=demo))
        )
        if shared_offers.exists() or shared_trades.exists():
            raise CommandError(
                "A demo collector has listings, offers or trades with a non-demo collector, "
                "and a reset would delete that shared history. Nothing was changed."
            )

    def clear(self):
        """Delete the demo collectors' trading and collection data.

        The accounts and their markers stay. Card printings and their price
        estimates are shared with other collectors, so they stay too.
        Trades go first because they protect their offer and listing.
        """
        demo = DemoAccount.objects.filter(user__username__in=USERNAMES).values("user")
        Trade.objects.filter(Q(owner__in=demo) | Q(maker__in=demo)).delete()  # and messages
        Offer.objects.filter(Q(maker__in=demo) | Q(listing__owner__in=demo)).delete()
        Listing.objects.filter(owner__in=demo).delete()
        CollectionEntry.objects.filter(owner__in=demo).delete()

    def demo_user(self, username):
        """The marked demo account, with the published password, created if missing."""
        User = get_user_model()
        marker = DemoAccount.objects.select_related("user").filter(user__username=username).first()
        if marker is None:
            user = User.objects.create_user(username=username, password=PASSWORD)
            DemoAccount.objects.create(user=user)
            return user
        marker.user.set_password(PASSWORD)
        marker.user.save()
        return marker.user

    def build(self):
        users = {}
        entries = {}
        for username in USERNAMES:
            user = self.demo_user(username)
            users[username] = user
            for provider_id, company, grade, quantity in COLLECTIONS[username]:
                card = demo_card(provider_id)
                for _ in range(quantity):
                    entry = add_confirmed_copy(user, card, company, grade)
                entries[(username, provider_id, company)] = entry

        # The accepted trade: Ana lists her Ungraded Redbeard, Ben offers his
        # Parallel, and Ana accepts. Nothing is marked sent.
        ana_redbeard = entries[(ANA, "demo-op99-001", UNGRADED)]
        ben_parallel = entries[(BEN, "demo-op99-001-p", UNGRADED)]
        trade_listing = create_listing(users[ANA], ana_redbeard.pk)
        offer = make_offer(users[BEN], trade_listing.pk, ben_parallel.pk)
        accept_offer(users[ANA], offer.pk)

        # The open listing, left for the walkthrough's offer and acceptance.
        create_listing(users[BEN], entries[(BEN, "demo-op99-003-r", UNGRADED)].pk)

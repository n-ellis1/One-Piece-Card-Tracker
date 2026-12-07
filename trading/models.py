from django.conf import settings
from django.db import models
from django.urls import reverse

from catalog.models import CardVariant
from collection.grades import COMPANY_CHOICES, UNGRADED, grade_label
from collection.models import CollectionEntry


class Listing(models.Model):
    """One collector's offer to trade one copy of one exact printing at one grade.

    The listing keeps its own printing, grade and owner, so it stays readable
    after the collection entry it came from is deleted (PRD "Trade history").
    The link to the entry is cleared when the entry is deleted.
    """

    OPEN = "open"
    IN_TRADE = "in_trade"
    CLOSED = "closed"
    COMPLETED = "completed"
    STATUS_CHOICES = [
        (OPEN, "Open"),
        (IN_TRADE, "In trade"),
        (CLOSED, "Closed"),
        (COMPLETED, "Completed"),
    ]
    # Statuses that still hold the entry's one listing slot.
    ACTIVE_STATUSES = [OPEN, IN_TRADE]

    OWNER_CLOSED = "owner_closed"
    UNAVAILABLE = "unavailable"
    CLOSED_REASON_CHOICES = [
        (OWNER_CLOSED, "Closed by the owner"),
        (UNAVAILABLE, "Card no longer available"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listings"
    )
    variant = models.ForeignKey(CardVariant, on_delete=models.PROTECT, related_name="listings")
    grading_company = models.CharField(max_length=10, choices=COMPANY_CHOICES, default=UNGRADED)
    grade = models.CharField(max_length=4, blank=True, default="")
    entry = models.ForeignKey(
        CollectionEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="listings",
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=OPEN)
    closed_reason = models.CharField(
        max_length=20, choices=CLOSED_REASON_CHOICES, blank=True, default=""
    )
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            # At most one open (or in-trade) listing per collection entry, so the
            # same copy is never advertised twice (PRD story 56).
            models.UniqueConstraint(
                fields=["entry"],
                condition=models.Q(status__in=["open", "in_trade"]),
                name="one_active_listing_per_entry",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(grading_company=UNGRADED, grade="")
                    | (~models.Q(grading_company=UNGRADED) & ~models.Q(grade=""))
                ),
                name="listing_grade_matches_company",
            ),
        ]

    def __str__(self):
        return f"{self.owner} · {self.variant.name} · {self.grade_label} · {self.status}"

    @property
    def grade_label(self):
        return grade_label(self.grading_company, self.grade)

    @property
    def status_label(self):
        """The status in words, including why a closed listing closed."""
        if self.status == self.CLOSED and self.closed_reason == self.UNAVAILABLE:
            return "Closed: card no longer available"
        if self.status == self.CLOSED:
            return "Closed by the owner"
        return self.get_status_display()


class Offer(models.Model):
    """One collector's offer of one copy of their own card for a listed card.

    Like a listing, the offer keeps its own printing, grade and maker, so it
    stays readable after the offered collection entry is deleted. A pending
    offer reserves nothing: copies are reserved only when an offer is accepted
    (Phase 9).
    """

    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"
    CLOSED = "closed"
    STATUS_CHOICES = [
        (PENDING, "Pending"),
        (ACCEPTED, "Accepted"),
        (DECLINED, "Declined"),
        (WITHDRAWN, "Withdrawn"),
        (CLOSED, "Closed: card no longer available"),
    ]

    OWNER_DECLINED = "owner_declined"
    LISTING_CLOSED = "listing_closed"
    ACCEPTED_ANOTHER = "accepted_another"
    DECLINE_REASON_CHOICES = [
        (OWNER_DECLINED, "Declined by the owner"),
        (LISTING_CLOSED, "Declined: the owner closed this listing"),
        (ACCEPTED_ANOTHER, "Declined: the owner accepted another offer"),
    ]

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="offers")
    maker = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="offers"
    )
    variant = models.ForeignKey(CardVariant, on_delete=models.PROTECT, related_name="offers")
    grading_company = models.CharField(max_length=10, choices=COMPANY_CHOICES, default=UNGRADED)
    grade = models.CharField(max_length=4, blank=True, default="")
    entry = models.ForeignKey(
        CollectionEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="offers",
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    decline_reason = models.CharField(
        max_length=20, choices=DECLINE_REASON_CHOICES, blank=True, default=""
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            # One pending offer per collector per listing (PRD story 62).
            models.UniqueConstraint(
                fields=["listing", "maker"],
                condition=models.Q(status="pending"),
                name="one_pending_offer_per_maker_per_listing",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(grading_company=UNGRADED, grade="")
                    | (~models.Q(grading_company=UNGRADED) & ~models.Q(grade=""))
                ),
                name="offer_grade_matches_company",
            ),
        ]

    def __str__(self):
        return f"{self.maker} · {self.variant.name} · {self.grade_label} · {self.status}"

    @property
    def grade_label(self):
        return grade_label(self.grading_company, self.grade)

    @property
    def status_label(self):
        """The status in words, including the decline note."""
        if self.status == self.DECLINED and self.decline_reason:
            return self.get_decline_reason_display()
        if self.status == self.ACCEPTED:
            # The offer stays accepted; what happened next is the trade's status.
            trade = getattr(self, "trade", None)
            if trade is not None and trade.status == Trade.CANCELLED:
                return "Accepted: trade cancelled"
            if trade is not None and trade.status == Trade.COMPLETED:
                return "Accepted: trade completed"
            return "Accepted: trade in progress"
        return self.get_status_display()


class Trade(models.Model):
    """One accepted offer: one copy of the listed card for one copy of the offered card.

    An accepted trade reserves one copy of each entry until it is completed or
    cancelled (reservations are calculated from this table, never stored on the
    entry). Like listings and offers, a trade keeps both printings, grades and
    collectors itself, so it stays readable after either entry is deleted.
    """

    ACCEPTED = "accepted"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (ACCEPTED, "Accepted: in progress"),
        (COMPLETED, "Completed"),
        (CANCELLED, "Cancelled"),
    ]

    offer = models.OneToOneField(Offer, on_delete=models.PROTECT, related_name="trade")
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="trades")
    # The listing owner's side: the listed card.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trades_as_owner"
    )
    owner_variant = models.ForeignKey(
        CardVariant, on_delete=models.PROTECT, related_name="trades_as_listed"
    )
    owner_grading_company = models.CharField(
        max_length=10, choices=COMPANY_CHOICES, default=UNGRADED
    )
    owner_grade = models.CharField(max_length=4, blank=True, default="")
    owner_entry = models.ForeignKey(
        CollectionEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trades_as_listed",
    )
    # The offer maker's side: the offered card.
    maker = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trades_as_maker"
    )
    maker_variant = models.ForeignKey(
        CardVariant, on_delete=models.PROTECT, related_name="trades_as_offered"
    )
    maker_grading_company = models.CharField(
        max_length=10, choices=COMPANY_CHOICES, default=UNGRADED
    )
    maker_grade = models.CharField(max_length=4, blank=True, default="")
    maker_entry = models.ForeignKey(
        CollectionEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trades_as_offered",
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=ACCEPTED)
    accepted_at = models.DateTimeField(auto_now_add=True)
    # Set once, when either participant cancels. The reason is also posted in
    # the thread, and both stay private to the two participants.
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    cancel_reason = models.TextField(blank=True, default="")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    # The steps after acceptance. "owner_sent_at" is when the listing owner
    # marked their card sent; "owner_received_at" is when the listing owner
    # confirmed receiving the maker's card, and the same for the maker. A sent
    # mark is permanent; a receipt can be undone until both are confirmed,
    # which completes the trade (completed_at) and swaps the cards.
    owner_sent_at = models.DateTimeField(null=True, blank=True)
    maker_sent_at = models.DateTimeField(null=True, blank=True)
    owner_received_at = models.DateTimeField(null=True, blank=True)
    maker_received_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    # The fields above, per side: (sent, received).
    SIDE_FIELDS = {
        "owner": ("owner_sent_at", "owner_received_at"),
        "maker": ("maker_sent_at", "maker_received_at"),
    }

    class Meta:
        ordering = ["-accepted_at", "-pk"]
        constraints = [
            # A listing is in at most one trade at a time.
            models.UniqueConstraint(
                fields=["listing"],
                condition=models.Q(status="accepted"),
                name="one_accepted_trade_per_listing",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(owner_grading_company=UNGRADED, owner_grade="")
                    | (~models.Q(owner_grading_company=UNGRADED) & ~models.Q(owner_grade=""))
                ),
                name="trade_owner_grade_matches_company",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(maker_grading_company=UNGRADED, maker_grade="")
                    | (~models.Q(maker_grading_company=UNGRADED) & ~models.Q(maker_grade=""))
                ),
                name="trade_maker_grade_matches_company",
            ),
        ]

    def __str__(self):
        return f"{self.owner} ↔ {self.maker} · {self.status}"

    def get_absolute_url(self):
        return reverse("trades:detail", args=[self.pk])

    @property
    def owner_grade_label(self):
        return grade_label(self.owner_grading_company, self.owner_grade)

    @property
    def maker_grade_label(self):
        return grade_label(self.maker_grading_company, self.maker_grade)

    @property
    def status_label(self):
        """The status in words, for the stamp badge."""
        return {
            self.ACCEPTED: "In progress",
            self.COMPLETED: "Completed",
            self.CANCELLED: "Cancelled",
        }[self.status]

    def other_participant(self, user):
        return self.maker if user.pk == self.owner_id else self.owner

    def side(self, user):
        """Which side of the trade the participant is on: "owner" or "maker"."""
        return "owner" if user.pk == self.owner_id else "maker"

    @staticmethod
    def other_side(side):
        return "maker" if side == "owner" else "owner"

    @property
    def has_started(self):
        """Whether any card has been marked sent or received. Cancelling is locked then."""
        return any(
            getattr(self, field) is not None
            for fields in self.SIDE_FIELDS.values()
            for field in fields
        )

    def timeline(self):
        """The steps in order, as (description, date or None), for Trade Detail."""
        owner, maker = self.owner.username, self.maker.username
        owner_card, maker_card = self.owner_variant.name, self.maker_variant.name
        steps = [
            ("Accepted", self.accepted_at),
            (f"{owner} marked {owner_card} sent", self.owner_sent_at),
            (f"{maker} marked {maker_card} sent", self.maker_sent_at),
            (f"{owner} confirmed receiving {maker_card}", self.owner_received_at),
            (f"{maker} confirmed receiving {owner_card}", self.maker_received_at),
        ]
        if self.status != self.CANCELLED:
            steps.append(("Completed: cards swapped", self.completed_at))
        return steps


class TradeMessage(models.Model):
    """One message in a trade's private thread, seen only by the two participants.

    Text only, at most MAX_LENGTH characters. A cancellation posts the reason
    as a message of its own kind. Message text is never logged.
    """

    MAX_LENGTH = 1000

    MESSAGE = "message"
    CANCELLATION = "cancellation"
    KIND_CHOICES = [(MESSAGE, "Message"), (CANCELLATION, "Cancellation")]

    trade = models.ForeignKey(Trade, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trade_messages"
    )
    kind = models.CharField(max_length=12, choices=KIND_CHOICES, default=MESSAGE)
    text = models.TextField(max_length=MAX_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        # Never the text: it is private to the two participants.
        return f"Message {self.pk} on trade {self.trade_id} by {self.author}"

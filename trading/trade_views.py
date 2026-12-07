"""Trade Detail: the private page for the two participants of one trade.

Nothing here logs message text or a cancellation reason.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .forms import CancelTradeForm, TradeMessageForm
from .models import Trade
from .services import (
    TradeRefused,
    cancel_trade,
    confirm_receipt,
    mark_sent,
    participant_trades,
    post_trade_message,
    undo_receipt,
)


def participant_trade(user, pk):
    """The trade, if the user is one of its two participants; otherwise a 404.

    A signed-in outsider gets the same 404 as for a trade that doesn't exist,
    so they can't tell the trade exists. Every trade view uses this lookup.
    """
    return get_object_or_404(
        participant_trades(user).select_related(
            "owner", "maker", "owner_variant", "maker_variant", "listing", "cancelled_by"
        ),
        pk=pk,
    )


def _steps(trade, user):
    """What this participant has done and can do next, for the template."""
    side = trade.side(user)
    other = Trade.other_side(side)
    my_sent, my_received = (getattr(trade, f) for f in Trade.SIDE_FIELDS[side])
    other_sent, other_received = (getattr(trade, f) for f in Trade.SIDE_FIELDS[other])
    return {
        "my_sent": my_sent,
        "my_received": my_received,
        "other_sent": other_sent,
        "other_received": other_received,
        "my_card": trade.owner_variant if side == "owner" else trade.maker_variant,
        "their_card": trade.maker_variant if side == "owner" else trade.owner_variant,
    }


def _render(request, trade, message_form=None, cancel_form=None):
    return render(
        request,
        "trading/trade_detail.html",
        {
            "trade": trade,
            "steps": _steps(trade, request.user),
            "is_owner": trade.owner_id == request.user.pk,
            "other": trade.other_participant(request.user),
            "thread": trade.messages.select_related("author"),
            "message_form": message_form or TradeMessageForm(),
            "cancel_form": cancel_form or CancelTradeForm(),
        },
    )


@login_required
def detail(request, pk):
    trade = participant_trade(request.user, pk)
    if "refresh" in request.GET:
        # Refresh trade is a GET form, so the browser always makes a new
        # request (a link that differs from the page only by its #fragment
        # just scrolls). Redirect to the clean URL, at the thread.
        return redirect(f"{trade.get_absolute_url()}#thread")
    return _render(request, trade)


@login_required
@require_http_methods(["POST"])
def post_message(request, pk):
    trade = participant_trade(request.user, pk)
    form = TradeMessageForm(request.POST)
    if not form.is_valid():
        # Show the page again with the reason, keeping what was typed.
        return _render(request, trade, message_form=form)
    try:
        post_trade_message(request.user, trade.pk, form.cleaned_data["text"])
    except Trade.DoesNotExist:
        raise Http404("No such trade of yours.") from None
    except TradeRefused as refusal:
        messages.error(request, str(refusal))
        return redirect("trades:detail", pk=trade.pk)
    messages.success(request, "Message sent.")
    return redirect(f"{trade.get_absolute_url()}#thread")


@login_required
@require_http_methods(["POST"])
def cancel(request, pk):
    trade = participant_trade(request.user, pk)
    form = CancelTradeForm(request.POST)
    if not form.is_valid():
        return _render(request, trade, cancel_form=form)
    try:
        trade, reopened = cancel_trade(request.user, trade.pk, form.cleaned_data["reason"])
    except Trade.DoesNotExist:
        raise Http404("No such trade of yours.") from None
    except TradeRefused as refusal:
        messages.error(request, str(refusal))
        return redirect("trades:detail", pk=trade.pk)
    note = (
        f"You cancelled the trade with {trade.other_participant(request.user).username}. "
        "Both reserved copies are free again, and no cards were swapped."
    )
    if trade.owner_id == request.user.pk and reopened:
        note += f" Your listing for {trade.owner_variant.name} is open again."
    messages.success(request, note)
    return redirect("trades:detail", pk=trade.pk)


@login_required
@require_http_methods(["GET", "POST"])
def sent(request, pk):
    """Mark my card sent. GET shows the warning page; only its Confirm POSTs."""
    trade = participant_trade(request.user, pk)
    if request.method == "GET":
        return render(
            request,
            "trading/confirm_sent.html",
            {
                "trade": trade,
                "steps": _steps(trade, request.user),
                "other": trade.other_participant(request.user),
            },
        )
    return _step(request, trade, mark_sent, _sent_note)


@login_required
@require_http_methods(["POST"])
def received(request, pk):
    trade = participant_trade(request.user, pk)
    return _step(request, trade, confirm_receipt, _received_note)


@login_required
@require_http_methods(["POST"])
def received_undo(request, pk):
    trade = participant_trade(request.user, pk)
    return _step(
        request, trade, undo_receipt, lambda trade, user: "Your receipt confirmation was undone."
    )


def _step(request, trade, service, note):
    try:
        trade = service(request.user, trade.pk)
    except Trade.DoesNotExist:
        raise Http404("No such trade of yours.") from None
    except TradeRefused as refusal:
        messages.error(request, str(refusal))
        return redirect("trades:detail", pk=trade.pk)
    messages.success(request, note(trade, request.user))
    return redirect("trades:detail", pk=trade.pk)


def _sent_note(trade, user):
    steps = _steps(trade, user)
    return (
        f"You marked {steps['my_card'].name} sent. The trade can no longer be cancelled "
        "by either of you."
    )


def _received_note(trade, user):
    steps = _steps(trade, user)
    if trade.status == Trade.COMPLETED:
        side = trade.side(user)
        mine = trade.owner_grade_label if side == "owner" else trade.maker_grade_label
        theirs = trade.maker_grade_label if side == "owner" else trade.owner_grade_label
        return (
            f"Both receipts confirmed. {steps['their_card'].name} ({theirs}) was added to your "
            f"collection and {steps['my_card'].name} ({mine}) was removed."
        )
    return (
        f"You confirmed receiving {steps['their_card'].name}. The cards swap when "
        f"{trade.other_participant(user).username} confirms too."
    )

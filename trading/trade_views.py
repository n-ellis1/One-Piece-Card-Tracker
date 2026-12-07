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
from .services import TradeRefused, cancel_trade, participant_trades, post_trade_message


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


def _render(request, trade, message_form=None, cancel_form=None):
    return render(
        request,
        "trading/trade_detail.html",
        {
            "trade": trade,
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

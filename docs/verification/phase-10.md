# Phase 10 verification: Trade Detail: access, messages, Refresh and cancellation

- **Date:** 2026-12-06
- **Plan section:** [Phase 10](../../plans/one-piece-card-tracker.md#phase-10-trade-detail-access-messages-refresh-and-cancellation)
- **User stories:** 70, 71 (cards, grades and status), 76–81.
- **Result:** passed. All five checks pass (203 tests, up from 190). The user verified Phase 10 in the browser in demo mode, asked for three changes, then approved them: "Everything works in my browser review now. The Active trades section makes accepted offers easy to find, my listings are clearly separate from other collectors' listings, and Refresh trade works."

## What was built

- **Model changes** (migration `trading/0004_trade_detail`):
  - **`Trade`** gains `cancelled_by` (nullable), `cancel_reason` and `cancelled_at`, plus `status_label` ("In progress", "Completed", "Cancelled"), `get_absolute_url()` and `other_participant(user)`.
  - **`TradeMessage`:** `trade`, `author`, `kind` (message or cancellation), `text` (at most 1,000 characters) and `created_at`, oldest first. Its `__str__` never includes the text. It isn't registered in Django admin.
  - **`Offer.status_label`:** an accepted offer reads "Accepted: trade in progress", "Accepted: trade cancelled" or "Accepted: trade completed", taken from its trade. The offer's stored status stays `accepted`.
- **`trading/services.py`:**
  - **`participant_trades(user)`:** the trades where the user is the owner or the maker. Every trade view and service looks trades up through it.
  - **`post_trade_message(author, trade_pk, text)`:** one transaction (`IMMEDIATE` on SQLite). It reads the trade's status under the write lock, then inserts, so a form loaded before a cancellation can't post after it ("This trade was cancelled, so its thread is read-only. Nothing was sent.").
  - **`cancel_trade(user, trade_pk, reason)`:** one transaction:
    1. a conditional update from accepted to cancelled, recording who, why and when; if no row changes, it refuses with "This trade is already cancelled. Nothing changed.";
    2. the reason is posted in the thread as a cancellation message;
    3. after this trade's reservations are released, the listing, **only if it is still In trade**, reopens when the owner's listed entry has a free copy, and otherwise closes as "card no longer available". Offers declined when the trade was accepted stay declined, so the listing reopens with no pending offers.

    No cards are swapped: reservations are calculated from accepted trades, so changing the status releases both.
- **`trading/forms.py`:** `TradeMessageForm` and `CancelTradeForm`. Whitespace-only text is refused ("Write a message before sending.", "Give a reason for cancelling the trade."). A line break counts as one character, as the browser counts it. The limits are 1,000 characters for a message and 500 for a reason, with "Yours has N" in the error.
- **URLs** (`trading/trade_urls.py`, namespace `trades`):
  - `/trades/<pk>/`
  - `/trades/<pk>/message/` (POST only)
  - `/trades/<pk>/cancel/` (POST only)

  A signed-in collector who isn't a participant gets the same 404 as for a missing trade, for the page and both actions. Signed-out visitors go to sign-in.
- **Trade Detail** (`trading/templates/trading/trade_detail.html`):
  - the title "Trade with <other collector>" and the status stamp;
  - after a cancellation, who cancelled it and when;
  - both cards with their grades and who gives which;
  - the thread, autoescaped with `linebreaksbr`, with a cancellation shown as "Cancelled this trade. Reason: …";
  - **Refresh trade** with "Last updated at HH:MM:SS";
  - while in progress, the message form and **Cancel this trade** with its explanation;
  - once cancelled, "This thread is read-only because the trade is cancelled."
- **Links to Trade Detail:**
  - **Open trade** on the owner's Accepted offer card, replacing the "arrives in a later version" note;
  - **Open trade** under Your offers;
  - **Active trades** and **Trade history** on `/listings/`.
- **The owner's note on a reopened listing:** "A trade on this listing with <maker> was cancelled on <date> by <who>. The listing is open again. View the cancelled trade." It shows only to the owner and never includes the reason.
- **Logging:** nothing in the trade views or services logs message text or a reason, and refusal messages never repeat them.

## Decisions made during the phase

The user approved the proposed design and the three TDD behaviours before any code was written: "I approve the Phase 10 design and the three TDD tests. Go ahead with the Trade Detail links, status labels, and cancellation flow you proposed. Keep the cancellation reason and messages private to the two trade members."

- **Links:** the Accepted offer card, Your offers, and a list of your trades on `/listings/`. After the browser review this list became Active trades plus Trade history (see below).
- **Status wording:** a stamp in words: "In progress" or "Cancelled", with "Completed" in Phase 11.
- **The accepted offer after a cancellation** keeps its stored status, reads "Accepted: trade cancelled", and its maker can offer again on the reopened listing.
- **Declined competing offers stay declined**, so the listing reopens with no pending offers.
- **A reopened listing** shows only its owner a note and a link. The reason stays on the trade page.
- **The reason** is required, up to 500 characters, stored on the trade and posted in the thread.
- **Messages:** plain text, autoescaped, with line breaks kept, and no attachments. A cancelled trade stays visible to both, read-only.
- **The "stays closed" branch:** a reserved copy can't be removed, so cancelling normally leaves the listed entry with a free copy. The check stays anyway, and is tested by building a state the services never allow.
- **At the RED 1 review (user):** "Go ahead with the shared participant-only lookup for Trade Detail, posting a message, and cancellation. Keep the 404 for a signed-in outsider or a missing trade, and the sign-in redirect for signed-out visitors."
- **At the RED 2 review (user):** "Check that the trade is still active inside the same transaction as the message insert, so a stale form can't post after cancellation. Keep messages as escaped plain text with line breaks, reject whitespace-only messages, and keep message text out of logs."
- **The cancellation test's shape (user):** "check both sides can cancel. Use a pending offer on a different listing that was blocked because its copy was reserved. After cancellation, verify that the original listing reopens with no pending offers and that the existing offer on the other listing can now be accepted using the freed copy."
- **At the RED 3 review (user):** "Keep the trade status change, cancellation message, and listing update in one transaction. Check whether the listed copy is free after releasing this trade's reservations, and only reopen a listing that's still In trade. Keep previously declined offers declined."

## TDD (user approved the three behaviours and reviewed each failing test before its fix)

| # | Behaviour | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | Only the two participants can open a trade or act on it; a third collector gets a 404 for the page, posting and cancelling, and nothing is written; a missing trade is a 404; signed-out visitors go to sign-in | `TradePrivacyTests.test_only_the_two_participants_can_open_or_act_on_a_trade` | The scaffold page view had no participant check: `200 != 404` | `participant_trade()`: every trade view looks the trade up only among the user's own trades |
| 2 | Messages: 1,000 characters accepted, 1,001 and blank refused with a reason, markup shown as typed, a cancelled trade's thread refused, and no message text in any log at DEBUG and up | `TradeMessageTests.test_messages_are_text_up_to_1000_characters_and_never_logged` | The scaffold post view saved nothing: the saved texts were `[]`, not the 1,000-character message | `TradeMessageForm`, `post_trade_message()` checking the status inside the insert's transaction, the thread on the page with autoescape and `linebreaksbr` |
| 3 | Either participant cancels alone with a required reason, once; both reservations released with no swap; the reason posted, private and not logged; the thread read-only; the listing reopens with no pending offers; an offer blocked by the reservation on a different listing can then be accepted; the other side (the listing owner) can cancel too | `CancelTradeTests.test_either_participant_cancels_with_a_reason_and_both_copies_are_freed` | The scaffold cancel view only redirected: "Give a reason for cancelling the trade." wasn't on the page | `CancelTradeForm`, `cancel_trade()` and the Cancel section of the page |

**Scaffolding before RED 1:** the new `Trade` fields, `TradeMessage`, migration `0004_trade_detail`, the three URLs, and scaffold views and a template. **Before RED 2 and RED 3:** none. The scaffold views were already there.

**Corrections to tests (no change to what they assert):**
- RED 2 first stopped with `DoesNotExist` from `TradeMessage.objects.get()`. It now compares the list of saved texts, so the same check fails on an assertion.
- Two of the new screen tests had test mistakes: an apostrophe assumed escaped (it is template text, so it isn't), and a second Ungraded Sniper King for one collector, which the one-entry rule refuses. The second card is now graded.

**The Phase 9 half-check is now covered directly:** in TDD test 3, an offer refused because its copy was reserved in another trade is accepted once that trade is cancelled.

## Other automated checks

`trading/tests.py` now has 82 tests (69 before the phase):

- **Trade page:** both cards, both grades, a PSA 9.5 grade, the "In progress" stamp, Refresh trade, Send message, Cancel this trade, and "No messages yet."
- **Links:** both participants find the trade under Active trades, from their own side ("You give" and "You get", "With <other>", Open trade), above every other section. A third collector sees no trade. The owner's listing links to the trade.
- **After a cancellation:**
  - the trade leaves Active trades and appears under Trade history as Cancelled, with its link, for both participants;
  - the offer reads "Accepted: trade cancelled";
  - the owner's listing shows the note and link without the reason, and "No pending offers on this listing.";
  - a third collector sees neither the note nor the link, and the cancelled trade is still a 404 to them.
- **Offering again:** the maker can offer again on the reopened listing.
- **The reason limit:** 501 characters is refused ("Yours has 501.") with nothing changed, and 500 is accepted.
- **No free copy:** the listing closes as "card no longer available" instead of reopening when the listed copy still isn't free.
- **Refresh trade:**
  - it is a GET form to the trade page with no fragment, and the old `#thread` link is gone;
  - `?refresh=1` redirects to the page at `#thread`;
  - with A's page open, B's new message appears on A's refresh;
  - after B cancels, A's refresh shows Cancelled, the reason and the read-only note, with no message form or Cancel.
- **Listings page:** your own listings are only under Your listings, which comes before Browse; Browse holds only other collectors' listings, including in search.
- **Message and cancel:** both are POST only (405 for GET) and CSRF-protected (403 without a token), with nothing written.

## Changes the user asked for after the browser review

The user reviewed Phase 10 in the browser and found the rest of it good, then asked for three changes:

> 1. Put an Active trades section near the top of the Listings page for both participants. Each trade should clearly say Offer accepted · Trade in progress, show both cards and the other person's username, and have an Open trade button. Cancelled trades should stay accessible in trade history.
> 2. Separate Your listings from Browse other collectors' listings with clear headings and spacing. Show each of my listings only under Your listings, so I can tell where to manage my cards and where to browse.
> 3. Refresh trade currently appears to do nothing. Reproduce it with both participants: leave the trade open as A, send a new message as B, then click Refresh trade as A and verify the new message appears. Also check that refreshing after B cancels shows the Cancelled status and makes the thread read-only.

**1. Active trades and Trade history.**
- **What the user saw:** an accepted offer was hard to find. It was a link in a "Your trades" list near the bottom of Listings.
- **What changed:**
  - **Active trades** is now the first section on `/listings/`, and only appears when there is one.
  - Each trade shows the stamp "Offer accepted · Trade in progress", "With <other collector>", **You give** and **You get** (name, number and grade), and **Open trade**.
  - Ended trades move to **Trade history** at the bottom, in the same layout, with their status ("Cancelled") and Open trade.
  - The listing page's button is also labelled **Open trade**.

**2. Your listings separated from Browse.**
- **What the user saw:** their own listings appeared in the browse list as well as under Your listings.
- **What changed:**
  - The browse query now leaves out the signed-in collector's own listings.
  - The page order is now: Active trades, **Your listings**, **Browse other collectors' listings** (with its own search), **Your offers**, **Trade history**.
  - Each section has a heading, a one-line description of its purpose, and a divider with space above it.

**3. Refresh trade did nothing.**
- **Cause:** Refresh trade was a link to `/trades/<pk>/#thread`. A link that differs from the current page only by its `#fragment` is a same-page jump, so the browser scrolled and never requested the page again. After sending a message the page was already at exactly `/trades/<pk>/#thread`, so the link pointed at the page being shown.
- **Fix:**
  - Refresh trade is now a GET form to `/trades/<pk>/` with a hidden `refresh=1`. A form submission always makes a new request.
  - The view redirects `?refresh=1` to `/trades/<pk>/#thread`, so the page reloads with fresh data and lands on the thread.
  - "Last updated at HH:MM:SS" next to the button shows that each refresh happened.
- **How it was reproduced:** in a test with two signed-in clients, the user's scenario passes: B's new message appears on A's refresh, and A's refresh after B cancels shows Cancelled and a read-only thread. The test client can't show the browser's scroll-only behaviour, so the test also checks that the old `#thread` link is gone. The browser behaviour itself was confirmed in the user's browser review.

**How the revised behaviour was verified:** two new tests (the Refresh scenario and the listings split) and the two updated screen tests above, all five checks (203 tests), and the user's second browser review. The user's approval: "Everything works in my browser review now. The Active trades section makes accepted offers easy to find, my listings are clearly separate from other collectors' listings, and Refresh trade works."

## Checks

```
uv run python manage.py check                         # no issues
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py test                          # 203 tests, OK
uv run ruff check .                                   # All checks passed
uv run ruff format --check .                          # 81 files already formatted
```

## Browser verification (demo mode, users A, B and C)

**Result: passed**, in two rounds. The user reported results as a whole, not one step at a time.

Setup: `uv run python manage.py migrate` (adds the trade-detail fields and the messages table to the local `db.sqlite3`), then `uv run python manage.py runserver`.

**Round 1** ("The rest of Phase 10 looks good in my browser review", along with the three change requests above):

1. **A blocked offer on a different listing:** A lists a card; C lists a card; B offers the same only copy on both; A accepts. On C's listing, B's offer shows the reservation note, and C's Accept is refused with "This card is currently reserved in another trade…" while the offer stays pending.
2. **Trade Detail and privacy:** A and B open the trade, from the listing and from Listings. Both cards, grades and the In progress stamp show. C gets a 404 on the trade URL.
3. **Messages:** messages both ways; a blank one is refused; `<b>hi</b>` shows as typed; line breaks are kept. In this round, the other collector's messages were meant to appear through Refresh trade, which led to change 3.
4. **Cancel and the read-only thread:** a blank reason is refused. B cancels with a reason, and sees Cancelled, the reason in the thread, and no message form or Cancel. In A's stale tab, a message is refused as read-only and Cancel gives "This trade is already cancelled."
5. **Both reservations released:** both cards show 0 reserved and are available again. A's listing is Open, with no pending offers, and the owner's note. C sees an ordinary open listing.
6. **The freed copy:** C accepts B's previously blocked offer, and B's card shows 1 reserved again. Optionally, C cancels it and their listing reopens.

**Round 2**, after the three changes ("Everything works in my browser review now…"):

1. **Active trades** is at the top of Listings for A and B, each from their own side, with Open trade.
2. **Your listings** holds A's listings only. Searching **Browse** for A's own card finds nothing, and C's listing appears there.
3. **Refresh trade:** with A's trade page open, B sends a message; A's Refresh shows it, lands on the thread, and the "Last updated" time changes, also with nothing new.
4. **Refresh after a cancellation:** B cancels; A's Refresh shows Cancelled, who cancelled, the reason and the read-only note, with no message form or Cancel. The trade moves from Active trades to Trade history for both, and Open trade still opens it.

## Still open

- **Phase 11** adds marking cards sent and received, locks cancellation once a card is marked sent, and runs the exactly-once swap. Until then, an accepted trade ends only by cancellation.
- **Live provider checks** (Grok, and the TCG API catalog and pricing) remain pending. Phase 10 made no provider calls.

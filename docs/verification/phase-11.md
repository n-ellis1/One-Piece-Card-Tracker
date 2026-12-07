# Phase 11 verification: Sent, received and the exactly-once swap

- **Date:** 2026-12-07
- **Plan section:** [Phase 11](../../plans/one-piece-card-tracker.md#phase-11-sent-received-and-the-exactly-once-swap)
- **User stories:** 71 (the timeline), 72–75, 82–85, and 69 (closing when the last copy is traded away).
- **Result:** passed. All five checks pass (212 tests, up from 203). The user verified Phase 11 in the browser in demo mode and approved it: "Everything worked in my browser review."

## What was built

- **Model changes** (migration `trading/0005_trade_steps`): `Trade` gains `owner_sent_at`, `maker_sent_at`, `owner_received_at`, `maker_received_at` and `completed_at`, all nullable. "Owner received" means the listing owner confirmed receiving the maker's card, and the same for the maker. There are also some helpers:
  - `SIDE_FIELDS`, `side(user)` and `other_side()`;
  - `has_started`, which is true once any card is marked sent or received;
  - `timeline()`, which lists the steps in order with their dates.
- **`trading/services.py`**, each one transaction (`IMMEDIATE` on SQLite) looked up through `participant_trades()`:
  - **`mark_sent()`:** a conditional update from accepted while the caller's sent mark is still empty. There is no way to clear a sent mark. Refusals: "You already marked your card sent. Nothing changed.", or that the trade was cancelled or is complete.
  - **`confirm_receipt()`:** a conditional update from accepted that needs the other card marked sent and no receipt from the caller yet. Refusals: "You can't confirm receipt yet: <other> hasn't marked <card> sent. Nothing changed.", "You already confirmed receipt. Nothing changed.", and "This trade is complete. Nothing changed." for a retry.
  - **`undo_receipt()`:** a conditional update from accepted while the caller's receipt is set. Once both have confirmed, the trade is completed, so it refuses with "This trade is complete, so receipts can no longer be undone. Nothing changed."
  - **`cancel_trade()`:** its conditional update now also requires all four step fields to be empty. Otherwise it refuses with "A card has been marked sent, so this trade can no longer be cancelled. Nothing changed."
  - **The swap**, `_complete_if_both_received()`, runs inside `confirm_receipt()`'s transaction. The final receipt, both collection changes, the cleanup and both completions commit together or not at all:
    1. A conditional update moves the trade from accepted to completed, and needs both receipts. If no row changes, nothing else runs. This is what makes the swap run exactly once.
    2. Both incoming copies are added: the receiver's matching entry, at the trade's printing and grade, is raised by one, or created.
    3. Then both outgoing copies are taken. Each is a conditional decrement that needs `quantity ≥ 1 + copies reserved by other active trades`, so other trades' reservations are kept. If it fails, or an outgoing entry is missing, a refusal rolls back everything, including the receipt.
    4. The trade's listing moves from In trade to **Completed**.
    5. **Last-copy cleanup runs on the quantities after both sides of the swap:** an outgoing entry at 0 goes through `close_for_lost_entry()` (its open listing, the pending offers on it, and the owner's own pending offers made with it close as "card no longer available") and is deleted. A same-printing, same-grade trade nets to zero, so the entry stays, with its links to other trades, listings and offers.
- **URLs** (namespace `trades`), all through `participant_trade()`, so anyone else gets a 404:
  - `/trades/<pk>/sent/`: GET shows the confirmation page, POST marks the card sent;
  - `/trades/<pk>/received/` (POST only);
  - `/trades/<pk>/received/undo/` (POST only).
- **The confirmation page** (`trading/templates/trading/confirm_sent.html`) is server-side, with no JavaScript. It reads "This can't be undone" and "Warning: confirming permanently locks cancellation for both of you…", with **Confirm: my card is sent** (POST) and **Back, change nothing** (a link).
- **Trade Detail** gets a **Sent and received** section:
  - **The timeline:** "Accepted", "<owner> marked <card> sent", "<maker> marked <card> sent", "<owner> confirmed receiving <card>", "<maker> confirmed receiving <card>" and "Completed: cards swapped", each with its date or "Not yet". A cancelled trade leaves out the last step.
  - **Buttons:**
    - **Mark my card sent**, until you have marked it sent;
    - **Confirm receipt**, once the other card is marked sent;
    - **Undo my receipt**, which takes Confirm receipt's place after you confirm;
    - otherwise, "You can confirm receipt once <other> marks <card> sent."
  - **Cancel:** once any step has happened, a notice replaces the Cancel section.
  - **Completed:** a note that one copy moved each way, and the read-only thread: "This thread is read-only because the trade is completed."
- **Messages after each step:**
  - "You marked <card> sent. The trade can no longer be cancelled by either of you."
  - "You confirmed receiving <card>. The cards swap when <other> confirms too."
  - "Your receipt confirmation was undone."
  - After the second receipt: "Both receipts confirmed. <card> (<grade>) was added to your collection and <card> (<grade>) was removed."
- **The owner's completed listing** shows its Completed stamp and "Traded with <maker> on <date>, for <card> (<grade>). View the completed trade."
- **CSS:** the timeline, with pending steps in muted italics and "Not yet" in words, and the confirmation page.

## Decisions made during the phase

The user approved the three TDD behaviours and decisions 1–5 before any code was written: "I approve the three TDD behaviours and decisions 1–5. Use the server-side confirmation page for Mark my card sent, with a clear warning that confirming permanently locks cancellation for both participants. Keep Undo my receipt as a separate button, use the timeline wording you proposed, and make completed threads read-only."

1. **The "sent" confirmation** is a server-side page (GET shows the warning, only its Confirm POSTs). The other options were a checkbox or a browser `confirm()`, which needs JavaScript.
2. **Undo my receipt** is a separate button, not a toggle.
3. **The timeline wording** is as proposed, with "Not yet" for pending steps. An undone receipt goes back to "Not yet" with no record kept.
4. **A completed trade's thread is read-only.**
5. **A completed trade** shows on the owner's listing ("Traded with …"), under Trade history with a Completed stamp, and as "Accepted: trade completed" for the offer.

- **With the approval (user):** "Keep the final receipt, both collection updates, and the trade and listing completion in one transaction. The listing for this trade should end as Completed. Last-copy cleanup should close other listings or pending offers that depended on the outgoing copy, while preserving copies reserved for other active trades."
- **At the RED 1 review (user):** "For step 7, use a completed-trade fixture to test that undo is refused. Leave the actual transition to Completed for Behaviour 2, where the final receipt, both collection updates, and the trade and listing status changes can happen in one transaction."
- **At the RED 2 review (user):** "Keep the final receipt, collection changes, cleanup, and trade and listing completion in one transaction. Base last-copy cleanup on the quantities after both sides of the swap. If both collectors trade the same printing at the same grade, their quantities should stay the same, and their entries should stay linked to any other active trades." That led to adding both incoming copies before taking either outgoing copy, and to `SamePrintingSwapTests`.

## TDD (user approved the three behaviours and reviewed each failing test before its fix)

| # | Behaviour | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | Steps happen in order: receipt refused before the other card is sent; the sent page warns and writes nothing; a sent mark is permanent; cancelling is refused for both once a card is sent, with no thread post and no Cancel section; receipt can be confirmed, undone and confirmed again; undo refused on a completed trade; a third collector gets a 404 for every step | `TradeStepOrderTests.test_steps_happen_in_order_sent_is_permanent_and_cancelling_locks` | The scaffold services had no rules: Usopp's early receipt was accepted ("You confirmed receiving Captain Redbeard…") instead of refused | Conditional updates in `mark_sent()`, `confirm_receipt()` and `undo_receipt()`; the four-empty-fields condition in `cancel_trade()`'s update; the Cancel section hidden once started |
| 2 | Both receipts swap one copy each way at its grade (raise an existing entry, create a new one, delete at 0), in one transaction (a failure in the final step rolls back the receipt and every quantity); the listing ends Completed; listings and offers that needed the last copy close; a copy reserved in another active trade stays reserved; a retry changes nothing; trade, listing and offer pages still show both printings and grades after an entry is gone | `TradeSwapTests.test_both_receipts_swap_one_copy_each_way_once_in_one_transaction` | No swap code ran yet, so the mocked failing cleanup was never called: `AssertionError: RuntimeError not raised` | `_complete_if_both_received()` inside `confirm_receipt()`'s transaction; the completed-listing note |
| 3 | Overlapping final receipts on separate connections: both succeed, the swap runs exactly once, one copy moves each way | `OverlappingReceiptTests.test_overlapping_final_receipts_swap_exactly_once` | **Passed on its first run** (see below): Behaviour 2's conditional update from accepted to completed, under the `IMMEDIATE` lock, already made the swap run once | No change needed |

**Scaffolding before RED 1:**

- the new fields, migration `0005_trade_steps` and the model helpers;
- the three URLs and their views;
- the confirmation page and the Sent and received section;
- service stubs that only set or cleared the caller's own timestamp.

**Before RED 2 and RED 3:** none.

**Correction to a test, at the user's direction:** in TDD test 1, step 7 first completed the trade through the receipts. Before the fix, the user asked for a completed-trade fixture instead, so the transition to Completed stayed with Behaviour 2.

## Overlapping final receipts: DEFERRED vs IMMEDIATE

`OverlappingReceiptTests` is a `TransactionTestCase` on the file-backed SQLite test database:

- **Setup:** Nami and Usopp each own 2 copies, the trade is accepted, and both cards are marked sent.
- **The race:** two threads, each with its own connection, call `confirm_receipt()` together behind a barrier. A 0.2-second pause after each trade lookup, inside the transaction, widens the window.

To check that the test really depends on the write lock, it was also run with a temporary settings file outside the repo (in the session scratchpad). That file imported the project settings and changed only `transaction_mode` to SQLite's default `DEFERRED`, with its own test database. The project's `config/settings.py` was not changed, and the temporary database was deleted afterwards.

| Mode | Runs | Result |
|---|---|---|
| `DEFERRED` (temporary settings) | 3 | **Failed 3 of 3.** In each run, one participant's receipt failed with **`OperationalError('database is locked')`** and the other returned `('ok', 'accepted')`, so the trade never completed. Run 1: usopp failed. Run 2: nami failed. Run 3: usopp failed. |
| `IMMEDIATE` (project setting) | 3 | **Passed 3 of 3** (1.9–2.0 s each). Both receipts were recorded, the trade completed, the swap ran once, and each collector ended with exactly one copy of each card. |

Under `DEFERRED`, both transactions read first and then collide when each tries to upgrade to a write lock. SQLite refuses the second at once instead of making it wait. With `IMMEDIATE`, the second request waits for the write lock and then sees the first one's receipt, so exactly one of them completes the trade.

## Other automated checks

`trading/tests.py` now has 91 tests (82 before the phase). Besides the three TDD tests:

- **`SamePrintingSwapTests`:** an Ungraded Captain Redbeard traded for an Ungraded Captain Redbeard.
  - Both entries keep their pk and quantity, and nothing is deleted.
  - The other collector's copy reserved in another accepted trade stays reserved and linked.
  - A pending offer made with the owner's only copy stays pending.
  - The listing ends Completed.
- **Access:** receipt and undo are POST only, so a GET gets a 405. All three step actions refuse a POST without a CSRF token (403). Signed-out visitors are sent to sign-in for GET and POST on all three. Nothing is written.
- **The confirmation page:** it shows the heading and the card, its form POSTs to the sent URL, and "Back, change nothing" links to the trade and writes nothing.
- **The timeline:** "Accepted" shows its date and every other step "Not yet". After the owner marks sent, the other participant's page shows that step's date.
- **Button states for each participant:**
  - before anything happens: Mark my card sent and the waiting note, with no Confirm receipt;
  - after you mark sent: "You marked … sent on …" in place of the button;
  - after the other card is sent: Confirm receipt;
  - after you confirm: Undo my receipt in its place;
  - after an undo: "Your receipt confirmation was undone." and Confirm receipt again.
- **Collections change only after the second receipt:** the first receipt's message says the cards swap when the other collector confirms, and no quantity changes. After the second, the trade is completed and each collector holds the other's card.

## Checks

```
uv run python manage.py check                         # no issues
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py test                          # 212 tests, OK
uv run ruff check .                                   # All checks passed
uv run ruff format --check .                          # 82 files already formatted
```

## Browser verification (demo mode, users A, B and C)

**Result: passed.** The user reported the walkthrough as a whole: "Everything worked in my browser review."

Setup: `uv run python manage.py migrate` (applies `trading/0005_trade_steps` to the local `db.sqlite3`), then `uv run python manage.py runserver`.

1. **Setup:**
   - A adds Captain Redbeard as PSA 10 (1 copy) and Captain Redbeard (Parallel) as Ungraded (1 copy), and lists the PSA 10.
   - C adds a card and lists it.
   - B adds Captain Redbeard (Parallel) as Ungraded (1 copy, B's last copy), and offers it on C's listing and then on A's.
   - A accepts and opens the trade.
2. **Before anything is sent:** the timeline shows "Accepted" with today's date and "Not yet" for the rest. Mark my card sent and Cancel are shown. B sees no Confirm receipt, only the waiting note.
3. **Mark sent, with the warning:** A's Mark my card sent opens the warning page ("permanently locks cancellation for both of you"). Back changes nothing. Confirming records the date, the Cancel section is replaced by the lock notice, and B's Refresh shows the same.
4. **Receipt and undo:** B confirms receipt, undoes it (Confirm receipt returns, and the step goes back to "Not yet"), then confirms again.
5. **Collections unchanged after the first receipt:** A still has Redbeard PSA 10 ×1, reserved, and the Parallel ×1. B still has the Parallel ×1, reserved.
6. **The second receipt:** B marks sent. A refreshes and confirms receipt, and sees the "Both receipts confirmed…" message.
7. **Collections updated exactly once:** A's PSA 10 entry is gone and A's Parallel is ×2. B's Parallel entry is gone and B has a new Captain Redbeard PSA 10 ×1. Reloading changes nothing more. Resubmitting Confirm receipt from a stale page gives "This trade is complete. Nothing changed."
8. **Completed screens:**
   - Both see the Completed stamp, every timeline date, "Completed: cards swapped", the read-only thread and no step buttons.
   - The trade is under Trade history for both.
   - B's offer on A's listing reads "Accepted: trade completed", and B's offer on C's listing reads "Closed: card no longer available".
   - A's listing shows Completed and "Traded with B on …".
   - C no longer sees B's offer as pending.
9. **Privacy:** C gets a 404 on the trade URL.

## Still open

- **Phase 12:** the demo data command, the README pass, and the full-app check against the PRD and the assignment.
- **Lost shipments and disputes** after a card is marked sent are out of scope (PRD). A trade where one collector never sends or never confirms stays in progress, with both copies reserved. This is recorded in the README's known limitations.
- **Live provider checks** (Grok, and the TCG API catalog and pricing) remain pending. Phase 11 made no provider calls.

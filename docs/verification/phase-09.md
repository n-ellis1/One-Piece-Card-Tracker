# Phase 9 verification: Accept the offer → reservations

- **Date:** 2026-12-06
- **Plan section:** [Phase 9](../../plans/one-piece-card-tracker.md#phase-9-accept-the-offer--reservations)
- **User stories:** 65 (accept), 66–68, plus 26 and 43 now that reservations exist.
- **Result:** passed. All five checks pass (190 tests, up from 177), the overlapping-acceptance test passes on separate database connections, and the user verified Phase 9 in the browser in demo mode: "Everything looks good in my browser review."

## What was built

- **A `Trade` model in `trading`** (migration `trading/0003_trade`).
  - **What it stores:** its accepted `Offer` (one-to-one) and `Listing`; the listing owner's side (`owner`, `owner_variant`, `owner_grading_company`, `owner_grade`, a nullable `owner_entry`); the offer maker's side (`maker`, `maker_variant`, `maker_grading_company`, `maker_grade`, a nullable `maker_entry`); `status`; and `accepted_at`. Both entry links are cleared when an entry is deleted, so a trade stays readable after either entry is gone.
  - **Statuses:** accepted ("Accepted: in progress"), completed and cancelled. Phase 9 uses only accepted; Phases 10 and 11 use the others.
  - **Database rules:** at most one accepted trade per listing (`one_accepted_trade_per_listing`), and each side's grade must match its company.
- **Reservations are calculated, never stored.** `collection.availability.free_copies(entry)` is now the quantity minus `reserved_copies(entry)`: the accepted trades that use the entry as either the listed or the offered card. Pending offers still reserve nothing. Removing copies, listing, offering and accepting all use this one check.
- **`trading/services.py`:**
  - **`accept_offer(owner, offer_pk)`:** one transaction (`IMMEDIATE` on SQLite, so the write lock is held before anything is read). It looks the offer up only among the owner's listings, then refuses, before any write, if the offer isn't pending ("That offer is no longer pending. Nothing changed."), the listing isn't open ("That listing is no longer open. Nothing changed."), an entry is gone ("<card> is no longer available. Nothing changed."), or either entry has no free copy ("This card is currently reserved in another trade: <card> (<grade>). The offer stays pending."). Then it accepts the offer and moves the listing to in trade, each through a conditional update that raises inside the transaction (rolling everything back) if no row changed, declines the listing's other pending offers with "the owner accepted another offer", and creates the `Trade`.
  - **`is_blocked_by_reservation(offer)`:** read-only, for the reservation note. `accept_offer()` checks again under its lock.
- **`collection.services.remove_copies()`:** its conditional update now leaves reserved copies in place (`quantity >= count + reserved`), as a backstop to the free-copy check.
- **URL (POST only, CSRF-protected):** `/listings/offers/<pk>/accept/`. Anyone but the listing owner, and a missing offer, get a 404. Success and refusal both return the owner to the listing page with a message.
- **Pages:**
  - **Listing detail, for the owner, while open:** each pending offer card has **Accept** and **Decline**, under the note "Accepting an offer reserves one copy of each card, puts this listing in trade and declines the other pending offers."
  - **Listing detail, for the owner, once accepted (user decision A):** the **In trade** stamp and an **Accepted offer** card in the same layout: the offered card, its grade, "Offered by: <maker>", "Accepted: trade in progress", the acceptance date, and a note that the trade page arrives later. No Accept, Decline or Close.
  - **The reservation note (user decision B):** "A card in this offer is currently reserved in another trade, so it can't be accepted right now. The offer stays pending." The owner sees it on the pending offer card, with **Accept still visible**: clicking it gives the refusal and leaves the offer pending. The maker sees it on their offer card and in Your offers. It never says which card or which trade, so neither collector learns about the other's trades.
  - **Your offers:** an accepted offer reads "Accepted: trade in progress" with "One copy of each card is reserved for this trade." Competing offers read "Declined: the owner accepted another offer".
  - **My Collection:** the reserved and available badges show real counts. **Card detail** gets "Reserved in trades: n · Available: n". List for trade is hidden when no copy is free.
- **Test database:** `DATABASES["default"]["TEST"]["NAME"]` is now `test_db.sqlite3` at the repo root, a file instead of an in-memory database, so the overlapping-request tests' connections really share and lock one SQLite file. It keeps the `IMMEDIATE` mode and 20-second timeout. The file is git-ignored and deleted after each run. The suite now takes about 90–105 seconds.

## Decisions made during the phase

- **Where the owner lands after accepting (decision A, user, 2026-12-06):** "return the owner to the listing page and show the In trade status and accepted offer card."
- **What a pending offer whose copy is reserved shows (decision B, user, 2026-12-06):** "show the reservation note to both sides, keep Accept visible, and leave the offer pending if acceptance is refused."
- **The concurrency test's shape (user, 2026-12-06):** "use two different listings whose pending offers compete for the same last free copy. That way the losing request tests the reservation rule directly. Use separate connections to the same file-backed SQLite database. If the file-backed setup needs to apply to the whole suite, use a dedicated ignored test database file."
- **Acceptance writes (user, at the RED 1 review):** "Keep the owner check and all acceptance writes in one transaction. If the offer is no longer pending or the listing is no longer open, leave everything unchanged." The user also asked for a test that a pending offer on a listing that's no longer open is refused without creating a trade.
- **Reservations (user, at the RED 2 review):** "Check both entries inside the same transaction as acceptance. If either has zero free copies, leave the offer pending, the listing open, and any competing offers untouched. If an entry has two copies and one is reserved, the remaining copy should still be available to accept or remove."
- **Behaviour 3 (user):** "If it already passes with the transaction in place, report that result instead of forcing a failure."

## TDD (user approved the three behaviours and reviewed each failing test before its fix)

| # | Behaviour | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | Accepting creates the trade, puts the listing in trade and declines the other pending offers; only the owner can accept, and only a pending offer | `AcceptOfferTests.test_accepting_creates_the_trade_puts_the_listing_in_trade_and_declines_the_rest` | The stub view returned a 404 for everyone, so the owner's acceptance failed: `Response code was 404 (expected 302)` | `accept_offer()`: owner-scoped lookup, conditional updates of the offer and the listing (raising inside the transaction to roll back), declining the rest, creating the `Trade`; the view and its messages |
| 2 | Acceptance reserves one copy on each side and is refused only when either entry has zero free copies; the refused offer stays pending; 2 copies with 1 reserved can still be accepted; a reserved copy can't be removed | `ReservationTests.test_acceptance_reserves_both_copies_and_is_refused_only_at_zero_free` | `free_copies()` still returned the quantity: `1 != 0` | `free_copies()` subtracts accepted trades on either side; `accept_offer()` rechecks both entries before any write; `remove_copies()`'s backstop leaves reserved copies |
| 3 | Two acceptances on separate connections compete for the last free copy: exactly one succeeds, the other gets the reserved message with its offer pending | `OverlappingAcceptanceTests.test_two_acceptances_competing_for_the_last_free_copy` | **No RED: it passed on its first run** with the Behaviour 2 code and the `IMMEDIATE` setting, as the user allowed. No app code was changed for it. See below for the check that it can fail. | — |

**Scaffolding before RED 1:** the `Trade` model and migration, the accept URL and a stub view that returned a 404. **Before RED 2:** none. **Before behaviour 3:** the file-backed test database and its `.gitignore` entry.

## The concurrency test (behaviour 3)

- **Setup:** Usopp's only Sniper King is offered on two of Nami's listings, each with its own listed card, so only the offered copy is contested. The test is a `TransactionTestCase`, so every write is committed to the file-backed test database.
- **Run:** two threads, each with its own Django database connection, start together at a barrier and call `accept_offer()` on different offers. A 0.2-second pause after each free-copy read widens the window in which, without the write lock, both would read the last copy as free. Each thread closes its connection when done.
- **Checks:** exactly one acceptance succeeds; the other gets exactly "This card is currently reserved in another trade: Sniper King (Ungraded). The offer stays pending."; there is one trade, for the winning offer; the winner is accepted and its listing in trade; the loser is still pending and its listing still open; Usopp still has 1 copy, 0 free.

| Run | Result |
|---|---|
| First run, `IMMEDIATE` | Pass |
| 5 repeat runs, `IMMEDIATE` | 5 of 5 pass |
| Full suite (185 tests at the time, 190 at the end) | Pass |
| 3 runs with SQLite's default `DEFERRED` mode (a throwaway settings file in the session scratchpad; no project change) | 3 of 3 **fail**: `{1: ('error', "OperationalError('database is locked')"), 2: ('accepted', 1)}` |

Without `IMMEDIATE`, both threads read the copy as free and the loser crashes with "database is locked" when it tries to write, instead of getting the reserved message. So the test does exercise the locking, and the Phase 1 `IMMEDIATE` setting is what makes it pass.

## Other automated checks

`trading/tests.py` now has 69 tests (56 before the phase):

- **Acceptance:** a pending offer on a listing that's closed, in trade or completed is refused, leaves the offer pending with no resolved date, keeps the listing's status and creates no trade (this also shows the rollback of the offer's acceptance); POST only, CSRF, sign-in, and a missing offer is a 404.
- **Reservations:** a refused acceptance leaves competing offers on that listing pending and the listing open; with 2 copies and 1 reserved, removing 2 is refused ("Only 1 is free to remove."), removing 1 works, and removing the last is refused ("Only 0 are free to remove."); a stale pending offer whose entry was deleted is refused with "… is no longer available".
- **Screens:** the owner sees Accept and Decline with no note while nothing is reserved; after accepting, the In trade stamp and the Accepted offer card (card, grade, "Offered by: usopp", "Accepted: trade in progress"), with no Accept, Decline, Pending offers or Close; Your offers shows "Accepted: trade in progress" to the winner and "Declined: the owner accepted another offer" to the competitor; an in-trade listing is a 404 to everyone but the owner; a reserved card shows the note to both sides with Accept still visible, and clicking it gives the refusal.
- **Collection:** both collectors' tiles show the quantity, "1 reserved" and the right available count, and card detail shows "Reserved in trades: 1 · Available: n"; the collection total still counts the reserved copy ($8.00 based on 2 of 2 copies); an only copy that's reserved has no List for trade.

**Corrections while writing the tests (no change to what they assert):**

- In the first reservation edge test, Usopp's offer on a second listing was made after his copy was reserved, so `make_offer()` correctly refused it and the test hit `Offer.DoesNotExist`. The offers are now made before the reservation.
- `ReservationEdgeTests` first subclassed `ReservationTests`, which ran the behaviour 2 test twice. It now subclasses `OfferTestCase` and reuses the helper and message.
- The collection test's price estimate had no `last_success_at`, so opening card detail refreshed it with a demo price and the real total came back empty. The estimate is now marked as just checked.
- Ruff flagged an unused loop variable (`quantity`); the test now asserts the tile's quantity with it.

## Checks

```
uv run python manage.py check                         # no issues
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py test                          # 190 tests, OK
uv run ruff check .                                   # All checks passed
uv run ruff format --check .                          # 77 files already formatted
```

## Browser verification (demo mode, users A, B and C)

**Result: passed.** The user's overall approval, 2026-12-06: "Everything looks good in my browser review." The steps were reported as a whole, not one by one.

Setup: `uv run python manage.py migrate` (adds the trades table to the local `db.sqlite3`), then `uv run python manage.py runserver`.

**Scenario 1: a successful acceptance**

1. As A, add Captain Redbeard (OP99-001), Ungraded, 1 copy; note the collection value lines; List for trade.
2. As B, add Navigator Mira and offer it on A's listing. As C, add Swordsman Kaito and offer it on the same listing.
3. As A, open the listing: both offers show Accept and Decline, with no reservation note. Accept B's offer.
4. A lands on the listing with the success message, the In trade stamp and the Accepted offer card for Mira with B's username; no Pending offers, Accept or Close.
5. As A, the Redbeard tile shows 1 reserved, 0 available and "Listed for trade (in trade)"; the collection value lines are unchanged, so the reserved copy still counts; card detail shows "Reserved in trades: 1 · Available: 0"; removing the copy is refused with "Only 0 are free to remove."
6. As B, the Mira tile shows 1 reserved, 0 available and no List for trade; Your offers shows "Accepted: trade in progress".
7. As C, Your offers shows "Declined: the owner accepted another offer".

**Scenario 2: two offers competing for the same copy**

1. As A, add and list Swordsman Kaito and Shipwright Bram.
2. As B, add Captain Redbeard (Parallel), 1 copy, and offer it on both listings.
3. As A, accept B's offer on the Kaito listing.
4. On the Bram listing, B's offer shows the reservation note to A, with Accept still visible, and to B on the listing page and in Your offers.
5. As A, Accept anyway: refused with "This card is currently reserved in another trade: Captain Redbeard (Parallel) (Ungraded). The offer stays pending."; the listing stays Open and the offer pending.
6. As B, add a second Captain Redbeard (Parallel): 1 reserved, 1 available. As A, reload the Bram listing: the note is gone, and Accept succeeds. B's tile then shows 2 reserved, 0 available.

The listed-side refusal (the listed card reserved in another trade) is covered by the behaviour 2 test, not a browser step.

## Still open

- **Phase 10** adds Trade Detail (`/trades/<pk>/`), messages, Refresh trade and cancellation. Until then an accepted trade is seen only through the owner's listing page and the maker's Your offers. An in-trade listing is a 404 to the maker.
- **Trades never end yet.** Nothing completes or cancels a trade until Phases 10 and 11, so reserved copies stay reserved in the local database.
- Live provider checks (Grok, TCG API catalog and pricing) remain pending. Phase 9 made no provider calls.

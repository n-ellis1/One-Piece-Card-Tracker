# Phase 8 verification: Offers

- **Date:** 2026-12-06
- **Plan section:** [Phase 8](../../plans/one-piece-card-tracker.md#phase-8-offers-make-withdraw-decline-and-closing-on-last-copy-removal)
- **User stories:** 4, 60–64, 65 (decline only), and 69 for pending offers.
- **Result:** passed. All five checks pass (177 tests, up from 142), and the user verified Phase 8 in the browser in demo mode, including two rounds of changes they asked for after their first browser checks: "The search is much better, and everything looks good in my browser review."

## What was built

- **An `Offer` model in `trading`** (migration `trading/0002_offer`).
  - **What it stores:** the `Listing` it's on, its maker, its own `CardVariant` and grade, and a nullable link to the offered `CollectionEntry`, cleared when the entry is deleted. An offer stays readable after its entry is gone.
  - **Statuses:** pending, accepted, declined, withdrawn and closed ("Closed: card no longer available"). Phase 8 uses all but accepted.
  - **Decline reasons** (`decline_reason`): "Declined by the owner", "Declined: the owner closed this listing", and "Declined: the owner accepted another offer" (for Phase 9). `status_label` gives the status in words, with the note. `resolved_at` records when an offer stopped being pending.
  - **Database rules:** one pending offer per maker per listing (`one_pending_offer_per_maker_per_listing`; finished offers don't hold the slot), and a grade that matches its company.
- **A pending offer reserves nothing** (user, 2026-12-06). `free_copies()` is unchanged; copies are reserved only on acceptance (Phase 9). One copy can be offered on several listings, and still removed.
- **`trading/services.py`:**
  - **`make_offer(maker, listing_pk, entry_pk)`:** in one transaction (`IMMEDIATE` on SQLite), it looks the entry up by both pk and the signed-in maker, loads the listing, and refuses if the listing isn't open, if it's the maker's own listing, if the entry has no free copy, or if the maker already has a pending offer on the listing. Then it inserts. A clash with the database rule becomes the same "already have a pending offer" refusal.
  - **`withdraw_offer(maker, offer_pk)`** (looked up by maker) and **`decline_offer(owner, offer_pk)`** (looked up by `listing__owner`): each a conditional update from pending, with the role repeated in the filter. If no row changed: "That offer is no longer pending. Nothing changed."
  - **`close_listing()`** now declines the listing's pending offers with "the owner closed this listing", in the same transaction, only when the close succeeds.
  - **`close_for_lost_entry(entry)`** replaces `close_listings_for_lost_entry()`. When `remove_copies()` removes the last copy, it closes, in the same transaction and before the entry is deleted: the entry's open listing; other collectors' pending offers on that listing (incoming); and the collector's own pending offers made with the entry (outgoing). All as "card no longer available". Offers with other cards, and offers already withdrawn or declined, are left alone. Removing one of several copies changes nothing.
- **`collection.services.remove_copies()`** now returns `(entry, remaining, listings_closed, offers_closed)`. The removal message adds "Your pending offer with it has closed: card no longer available." (or "Your 2 pending offers with it have closed: …"), counting only the collector's own outgoing offers (user).
- **URLs (POST only, CSRF-protected, a 404 for the wrong role or a missing object):**
  - `/listings/<pk>/offer/`: make an offer
  - `/listings/offers/<pk>/withdraw/`
  - `/listings/offers/<pk>/decline/`
- **Pages:**
  - **Listing detail, for the owner:** "Pending offers", each in a card layout with only the offered card's image or placeholder, printing details, grade and the maker's username, and a Decline button. Accepting arrives in Phase 9.
  - **Listing detail, for anyone else, while the listing is open:** "Your offer". With a pending offer: the same card layout, its status and **Withdraw your offer**. Otherwise: the decline note if their latest offer here was declined, then the offer search (below).
  - **Listings page:** "Your listings" shows each listing's pending-offer count. A new "Your offers" section lists the collector's own offers, the listing each is on and its owner, the status in words with its note, and Withdraw while pending. A listing that's no longer open isn't linked.
- **Admin:** `Offer` is registered.

## Changes the user asked for after browser checks

The user reviewed the first version of Phase 8 in the browser and asked for two rounds of changes before approving it.

### Round 1: the decline message and a card preview

- **What the user observed and asked for (2026-12-06):** "when the listing owner declines an offer, show the offerer a clear message under Your offer the next time they open or refresh that listing. Something like "test3 declined your offer of Captain Redbeard (Parallel) (Ungraded)." Keep the status in Your offers too, and let them make a new offer if the listing is still open. The decline message should only be visible to the person who made that offer." And: "keep the Make offer dropdown, but show a card preview below it that updates when I pick a different card. Use the same layout as the owner's Pending offers cards … Show the same preview for my own pending offer after I submit it."
- **What changed:**
  - The listing page looks up the signed-in collector's own latest offer on the listing. If it's declined and nothing is pending, "Your offer" shows "<owner> declined your offer of <card> (<grade>). You can make a new offer below." on every visit until they make a new offer. The owner and other collectors never get it. "Your offers" keeps the status.
  - The dropdown got one preview block per card, in the owner's Pending offers card layout, with a small inline script showing the selected one. The pending offer is shown in the same card layout.
- **How it was verified:** 7 new tests (who sees the decline note; each preview's printing and grade; the pending offer's card; the owner's matching view), the five checks (173 tests), and the user's browser review: "The decline message and card preview look a lot better."
- **Corrections while writing the tests:** the owner's own "Declined usopp's offer" success message showed on their next page, so the "username never shown" check applies only to the third collector. The preview script was printed on every listing page; it's now printed only with the dropdown.

### Round 2: an offer search instead of the dropdown

- **What the user asked for (2026-12-06):** "Replace the Make offer dropdown with a search field so I can find a card without scrolling through my whole collection. Let me search by card name or number. Show a short list of matches from my own collection that have at least one free copy. Each result should show the exact printing, grade, and free-copy count so I can tell similar entries apart. Limit the results and let me refine the search if there are more matches. When I pick a result, show the same full card preview we just added. Let me change my selection, and only submit when I click Make offer. Keep the pending-offer preview and decline message."
- **What changed:**
  - A GET search form on the listing page (`offer_q`), run on the server like the other searches in the app, with no JavaScript. It searches the collector's own entries with at least one free copy, by name or number, ignoring case, sorted by name, then number, grading company code and grade.
  - At most **8** results (`OFFER_RESULT_LIMIT` in `trading/views.py`). Each shows the name with suffix, number, set, rarity, finish, the grade and "n free". With more matches: "Showing the first 8 of N matches for "…". Refine your search to narrow them down."
  - **Choose** reloads the page with `pick=<entry id>`. The server honours it only if it's one of the collector's own entries with a free copy. The chosen result is marked "Chosen", and the full card preview appears with the Make offer button. Choosing another result switches it, and a new search keeps the choice.
  - Searching and choosing write nothing; only Make offer (a POST) creates an offer, and `make_offer()` checks everything again.
  - The dropdown and its preview script were removed. The pending-offer card and the decline note are unchanged.
- **How it was verified:** 4 new tests using ten "Deckhand" cards (one with no free copy) and the same card at two grades: two grades told apart by grade and free count, by name and by number; 9 matches show 8 with the refine message, and refining finds the 9th; choosing, switching and searching again write nothing, then Make offer creates the offer at the chosen grade; no search yet shows only the prompt. The privacy, preview and decline-note tests were updated for the search. The five checks pass (177 tests), and the user's browser review: "The search is much better, and everything looks good in my browser review."
- **Correction while writing the tests:** results sort by grading company code, so PSA 10 lists before Ungraded; the test was corrected to expect that order.

## Decisions made during the phase

- **The design** (Claude proposed, user approved 2026-12-06): the `Offer` model and its database rules, the three services, the three POST-only URLs, and the "Your offers" section.
- **Losing the last copy closes offers in both directions** (user, 2026-12-06): "If I remove the last copy of a card I've listed and offered elsewhere, close both the offers I made with that card and the offers other people made on its listing. Use "card no longer available" in both cases. If I remove one of several copies, leave the listing and offers alone. Pending offers shouldn't reserve copies."
- **The make-offer service looks up the entry under the signed-in maker and checks the listing is open in the same transaction as the insert** (user, at the RED 1 review).
- **Only the maker withdraws, only the listing owner declines, and only pending offers change** (user, at the RED 2 review).
- **The removal message counts only the collector's own outgoing offers** (user, at the RED 3 review). Incoming offers on their listing close too, but aren't counted.

## TDD (user approved the three behaviours and reviewed each failing test before its fix)

| # | Behaviour | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | An offer needs a free copy of your own card, is blocked on your own listing, and is limited to one pending offer per listing | `MakeOfferTests.test_an_offer_needs_a_free_copy_of_your_own_card_on_someone_elses_listing_once` | The stub view wrote nothing: `'Offered Sniper King (Ungraded) for Captain Redbeard (Ungraded).' not found in []` | `make_offer()`: maker-scoped entry lookup, open-listing, own-listing, free-copy and one-pending checks, then the insert, in one transaction |
| 2 | Only the maker withdraws, only the listing owner declines, and only from pending | `WithdrawAndDeclineTests.test_only_the_maker_withdraws_only_the_owner_declines_and_only_from_pending` | The stubs redirected everyone: `302 != 404` (four times), and the decline message was missing | `withdraw_offer()` and `decline_offer()`: role-scoped lookups and conditional updates from pending |
| 3 | The last copy closes the listing and every pending offer that needs it; one of several changes nothing | `LastCopyOfferTests.test_the_last_copy_closes_the_listing_and_every_pending_offer_that_needs_it` | The listing closed (Phase 7), but both offers stayed pending: `['closed', 'pending', 'pending', 'pending', 'open'] != ['closed', 'closed', 'closed', 'pending', 'open']` | `close_for_lost_entry()` closes the incoming offers, the listing and the outgoing offers in `remove_copies()`'s transaction; the view adds the offers sentence |

**Scaffolding before RED 1:** the `Offer` model and migration, and a stub make-offer view and URL. **Before RED 2:** the withdraw and decline URLs and stub views. **Before RED 3:** none.

## Other automated checks

`trading/tests.py` now has 56 tests (21 before the phase):

- **Making an offer:** another collector's entry, a missing entry, a malformed id or a missing listing is a 404 and creates nothing; a closed listing is refused and creates nothing; POST only, CSRF and sign-in; a graded entry is offered at its grade.
- **Closing a listing** declines its pending offers with the note, leaves a withdrawn offer alone, and shows the note in the maker's "Your offers". A refused close declines nothing.
- **The last copy:** several outgoing offers are counted in the message; incoming offers close but aren't counted; withdrawn and declined offers aren't touched.
- **Pending offers reserve nothing:** one copy offered on two listings can still be removed.
- **Privacy:** the owner sees only the offered card, its grade and the maker's username; the maker sees their pending offer with Withdraw; a third collector's search shows only their own cards, and choosing someone else's entry shows nothing; entries without a free copy aren't offered; "Your offers" lists only your own; "Your listings" shows the pending count.
- **Database rules:** one pending offer per maker per listing; a grade that matches its company.
- **Withdraw and decline:** POST only, CSRF and sign-in; a missing offer is a 404.
- **The decline note, the previews and the offer search,** as listed under the two rounds above.

## Checks

```
uv run python manage.py check                         # no issues
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py test                          # 177 tests, OK
uv run ruff check .                                   # All checks passed
uv run ruff format --check .                          # 75 files already formatted
```

## Browser verification (demo mode, users A, B and C)

**Result: passed.** The user's overall approval, 2026-12-06: "The search is much better, and everything looks good in my browser review." The steps were reported as a whole, not one by one.

Setup: `uv run python manage.py migrate` (adds the offers table to the local `db.sqlite3`), then `uv run python manage.py runserver`.

**First version (the plan's steps):**

1. **Make an offer:** as B, open A's listing and offer a card. "Offered … for …", and "Your offer" shows it as Pending with Withdraw.
2. **Blocked offers:** a second offer on the same listing is refused while one is pending; A's own listing has no offer form.
3. **The owner's view:** A sees only the offered card, its grade and "Offered by: B"; "Your listings" shows "1 pending offer".
4. **Withdraw, then decline:** B withdraws and offers again; A declines; B's "Your offers" shows "Declined by the owner".
5. **Closing declines:** A closes a listing with B's pending offer; B sees "Declined: the owner closed this listing".
6. **The last copy, both directions:** B lists a card and offers it on A's listing, and C offers on B's listing. Removing one of two copies changes nothing; removing the last closes B's listing, B's offer and C's offer as "card no longer available", with the extra removal sentences. A's listing stays open.

**After round 1:** the decline note shows only to the maker and stays on refresh; the preview follows the chosen card; the pending offer shows the same card layout.

**After round 2:** search by name and by number; two grades of the same card told apart; the refine message past 8 matches; choose, switch and search again with nothing written; Make offer creates the offer; the pending-offer card and the decline note still work.

## Still open

- Live provider checks (Grok, TCG API catalog and pricing) remain pending, as after Phase 7. Phase 8 made no provider calls.
- **Phase 9** adds acceptance and reservations. `Offer.ACCEPTED` and the "the owner accepted another offer" decline reason already exist, unused.
- **"No free copy"** still can't be seen in the browser until reservations exist. It's covered by tests that patch `free_copies`.

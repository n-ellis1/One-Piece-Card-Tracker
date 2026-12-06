# Phase 7 verification: Listings

- **Date:** 2026-12-06
- **Plan section:** [Phase 7](../../plans/one-piece-card-tracker.md#phase-7-listings)
- **User stories:** 54–59, 69 for open listings, and the start of 4.
- **Result:** passed. All five checks pass (142 tests, up from 121), and the user verified Phase 7 in the browser in demo mode: "Phase 7 worked as intended in my browser checks."

## What was built

- **A new `trading` app with a `Listing` model** (migration `trading/0001_initial`).
  - **What it stores:** its own owner, `CardVariant` and grade (Ungraded is `UNGRADED` with an empty grade, as on entries), plus a nullable link to the `CollectionEntry`, which is cleared if the entry is deleted. A listing stays readable after its entry is gone.
  - **Statuses:** open, in trade, closed and completed. Phase 7 uses open and closed.
  - **Why it closed:** "owner closed" or "card no longer available" (`closed_reason`), with `closed_at`.
  - **Database rules:** at most one open or in-trade listing per entry (`one_active_listing_per_entry`), and a grade that matches its company.
- **`trading/services.py`:**
  - **`create_listing(owner, entry_pk)`:** in one transaction (`IMMEDIATE` on SQLite), it looks the entry up by both pk and owner, checks `free_copies(entry) >= 1`, checks for an open or in-trade listing, and inserts. If the database rule is broken by overlapping requests, that becomes the same "already has an open listing" refusal.
  - **`close_listing(owner, listing_pk)`:** an owner-scoped lookup, then a conditional update from open to closed. If no row changed, nothing is written: "That listing is already closed. Nothing changed." Other statuses get their own message, for example "That listing is in trade and can't be closed."
  - **`close_listings_for_lost_entry(entry)`:** a conditional update from open to closed with "card no longer available".
- **`collection.services.remove_copies()`** now closes the entry's open listing just before it deletes the entry at 0, in the same transaction. Removing one of several copies leaves the listing open. It now returns `(entry, remaining, listings_closed)`, and the removal message adds "Your listing for it has closed: card no longer available." only when a listing actually closed.
- **URLs:**
  - `/listings/`: browse and search open listings, with a "Your listings" section
  - `/listings/<pk>/`: listing detail
  - `/listings/new/` (POST only, new): create
  - `/listings/<pk>/close/` (POST only, new): close
- **Pages:**
  - **Listings** (new nav link): open listings from every collector, searchable by name or number, ignoring case. Each shows only the printing (name and suffix, number, set, rarity, finish, image or placeholder), the grade and the owner's username. Never a quantity or any other card.
  - **"Your listings"** on the same page: your own listings, whatever their status, with the status as a stamp in words ("Open", "Closed by the owner", "Closed: card no longer available").
  - **Listing detail:** the same details and status. The owner of an open listing gets "Close this listing". A listing that isn't open is a 404 for everyone but its owner.
  - **The List for trade control,** on each poster tile and on card detail: a link to the entry's active listing if it has one; otherwise "List for trade" if it has a free copy; otherwise nothing.

## Decisions made during the phase

- **The one-listing rule covers "in trade" as well as "open" (Claude proposed, user approved 2026-12-06).** Otherwise a second listing could be created during a trade, and the first couldn't reopen if the trade were cancelled (Phase 10).
- **Two new POST-only URLs** (`/listings/new/`, `/listings/<pk>/close/`), beyond the plan's two pages (Claude proposed, user approved).
- **A closed listing stays closed; listing the card again makes a new listing** (user, 2026-12-06): "A closed listing should stay closed. If I still have a free copy later, I can create a new listing."
- **The tile links to an existing active listing; with no active listing and no free copy, the button is hidden** (user, 2026-12-06).
- **The first TDD test includes a zero-free-copy case** (user, 2026-12-06). There are no trades before Phase 9, so the test patches `free_copies` in `trading.services` to return 0.
- **The create service looks the entry up by both id and the signed-in owner, with the free-copy check and the insert in the same transaction** (user, 2026-12-06).
- **The extra removal sentence appears only when a listing actually closed** (user, 2026-12-06). A listing the owner already closed keeps "owner closed" when the last copy goes later.

## TDD (user approved the three behaviours and reviewed each failing test before its fix)

| # | Behaviour | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | A listing needs a free copy, and an entry has at most one open listing | `CreateListingTests.test_a_listing_needs_a_free_copy_and_an_entry_has_at_most_one_open_listing` | The stub view created nothing: `'Listed Captain Redbeard (Ungraded) for trade.' not found in []` | `create_listing()`: owner-scoped lookup, free-copy check and duplicate check, then the insert, all in one transaction |
| 2 | Only the owner can close; open to closed; a closed listing stays closed | `CloseListingTests.test_only_the_owner_can_close_a_listing_and_a_closed_listing_stays_closed` | The stub view redirected everyone: `302 != 404` | `close_listing()`: owner-scoped lookup and a conditional update from open; the view turns a missing listing into a 404 |
| 3 | The last copy closes the listing; one of several doesn't | `LastCopyRemovalTests.test_removing_the_last_copy_closes_the_open_listing_but_one_of_several_does_not` | The listing stayed open: the removal message had no "Your listing for it has closed: card no longer available." | `remove_copies()` calls `close_listings_for_lost_entry()` before deleting the entry at 0, and the view adds the sentence when a listing closed |

**Scaffolding before RED 1:** the `trading` app, the `Listing` model and migration, and stub create and detail views. **Before RED 2:** a stub close view. **Before RED 3:** none.

**At the RED 2 review,** the user asked for `listing.refresh_from_db()` after relisting. It was already in the test (`trading/tests.py`); Claude's summary of the test had left it out.

## Other automated checks

`trading/tests.py`, 21 tests in total:

- Removing the last copy of an unlisted entry adds no listing sentence. A listing the owner closed keeps "owner closed" when the last copy goes.
- The database allows one open or in-trade listing per entry (a closed one doesn't count), and refuses a grade that doesn't match its company.
- Closing an in-trade listing is refused and changes nothing.
- Listing another collector's entry, a missing one or a malformed id is a 404 and writes nothing. A graded entry is listed at its grade.
- Create and close are POST only, need a CSRF token, and need sign-in.
- Browse and detail need sign-in. Browse shows only open listings, with the printing, grade and username, and never another card or a quantity. Search works by name and number, ignoring case.
- Another collector sees an open listing without a Close button. A closed listing is a 404 for them but still visible to its owner.
- "Your listings" shows only your own listings, with their status.
- The tile and card detail show List for trade, a link to the active listing, or nothing, as described above. A closed listing brings the button back.

**Corrections while writing them:** two browse tests failed because the owner's "Closed your listing" message was still in the shared test client's cookies and showed on the other collector's next page. The other collector now gets a fresh client. One assertion expected `&#x27;`, but Django escapes apostrophes only in variables, not in a template's own text.

## Checks

```
uv run python manage.py check                         # no issues
uv run python manage.py makemigrations --check --dry-run   # No changes detected
uv run python manage.py test                          # 142 tests, OK
uv run ruff check .                                   # All checks passed
uv run ruff format --check .                          # 74 files already formatted
```

## Browser verification (demo mode, two users A and B)

**Result: passed.** The user's overall approval, 2026-12-06: "Phase 7 worked as intended in my browser checks." The steps were reported as a whole, not one by one.

Setup: `uv run python manage.py migrate` (adds the listings table to the local `db.sqlite3`), then `uv run python manage.py runserver`.

1. **List your only copy:** as A, add one Ungraded Captain Redbeard (OP99-001) and click **List for trade**. Expected: the listing page with "Listed Captain Redbeard (Ungraded) for trade." and status "Open"; the tile and card detail then show "Listed for trade (open): view listing" and no List for trade button.
2. **Duplicate listing:** the button is gone, so the page can't send a second one. Optionally, resubmit from an older copy of My Collection. Expected: "already has an open listing. Nothing was listed."
3. **As B, browse and search:** Listings shows A's card with its name, number, set, rarity, finish, image or placeholder, grade and "Listed by: A", with no quantity and none of A's other cards. Search by "redbeard", "op99-001" and a non-match. The listing page has no Close button.
4. **As A, close it:** "Closed your listing…", status "Closed by the owner", gone from the open listings, shown as closed in Your listings. Closing again: "That listing is already closed. Nothing changed." As B, the listing's URL is a 404.
5. **Relist after closing:** List for trade returns; listing again creates a new open listing, and the old one stays "Closed by the owner".
6. **Remove copies of a listed card:** with 2 copies listed, removing one leaves the listing open with the normal message. Removing the last adds "Your listing for it has closed: card no longer available."; the listing leaves the open listings, and Your listings and the listing page show "Closed: card no longer available" with the card and grade.
7. **Tiles:** the button and link don't crowd the posters or misalign the grid; a graded entry lists as, for example, "PSA 10".

**Not checkable in the browser yet:** the "no free copy, so the button is hidden" case. Copies can only be reserved once trades exist (Phase 9), so it is covered by `ListingControlTests.test_no_free_copy_and_no_listing_hides_the_button` only.

## Still open

- Live provider checks (Grok, TCG API catalog and pricing) remain pending, as after Phase 6. Phase 7 made no provider calls.
- Phase 8 extends the last-copy rule to pending offers, and closing a listing will decline its pending offers.

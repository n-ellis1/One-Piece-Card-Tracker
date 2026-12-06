# Handoff: implement Phase 8 only (Offers)

**Next session goal:** implement **Phase 8** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 8**. The status block records Phases 1 to 7 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 8 covers user stories 4, 60–64, 65 (decline only), and 69 for pending offers. See also "Trading", "Trade history", "Availability and concurrency" and "URL and form behaviour".
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 7).
- [docs/verification/phase-07.md](docs/verification/phase-07.md): how Phase 7 was built and verified. Phase 8's notes go in `docs/verification/phase-08.md`.

## Current state

- **Phases 1 to 7 are complete,** committed and pushed. The user verified Phase 7 in the browser in demo mode on 2026-12-06. 142 tests pass.
- **What Phase 7 added:**
  - **The `trading` app and its `Listing` model** (`trading/models.py`, migration `0001_initial`). A listing has its own owner, `CardVariant` and grade, and a nullable `entry` link (cleared when the entry is deleted). Statuses: open, in trade, closed, completed. `closed_reason` is `owner_closed` or `unavailable`; `status_label` gives the status in words. A database constraint allows one open or in-trade listing per entry (`Listing.ACTIVE_STATUSES`).
  - **`trading/services.py`:** `create_listing()` (owner-scoped lookup, free-copy check and insert in one transaction), `close_listing()` (a conditional update from open; a repeat close is refused with "That listing is already closed. Nothing changed."), `close_listings_for_lost_entry()` and `active_listings_by_entry()`. Refusals raise `ListingRefused`, whose message is safe to show.
  - **`collection.services.remove_copies()`** now returns `(entry, remaining, listings_closed)`. When the last copy goes, it calls `close_listings_for_lost_entry()` in its transaction before deleting the entry, and the removal message adds "Your listing for it has closed: card no longer available." only when a listing closed.
  - **URLs:** `/listings/` (browse and search open listings, plus "Your listings"), `/listings/<pk>/` (a listing that isn't open is a 404 for everyone but its owner), and the POST-only `/listings/new/` and `/listings/<pk>/close/`.
  - **Templates:** `trading/templates/trading/` (`index.html`, `detail.html`, `includes/listing_card.html`, `includes/listing_control.html`). The listing control is included on each poster tile and on card detail.
- **Not built yet:** `Offer`, `Trade`, `TradeMessage`, acceptance and reservations. `free_copies()` still returns the quantity.

## How to work Phase 8

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviours are approved. Make each RED fail on an assertion, building scaffolding first if needed.
- **Key rules from the plan and PRD:**
  - **An `Offer` model in `trading`.** Like `Listing`, it keeps its own FK to the `CardVariant`, the grade, and the offer maker, plus a nullable link to the offered `CollectionEntry`, so history survives deletion. It belongs to one `Listing`.
  - **Offer statuses:** pending, accepted, declined, withdrawn, closed (card no longer available). Phase 8 uses pending, declined, withdrawn and closed. Declines carry a note: "the owner closed this listing" now, and "the owner accepted another offer" in Phase 9.
  - **An offer needs a free copy** of one of the maker's own entries (`free_copies()`, in the same atomic block as the insert), and the listing must be open.
  - **Offering on your own listing is blocked.**
  - **One pending offer per collector per listing.** Consider a database constraint as well as the check. To make a different offer, withdraw the first.
  - **Withdraw:** only the offer maker, a conditional update from pending. **Decline:** only the listing owner, a conditional update from pending. Accepting is Phase 9.
  - **Closing a listing** (`close_listing()`) must now also decline its pending offers with "the owner closed this listing", in the same transaction.
  - **Last-copy rule:** when `remove_copies()` deletes an entry, the pending offers that offered it close as "card no longer available", alongside its open listing. Removing one of several copies leaves them pending. Test the case where the same entry is both listed and offered.
  - **Privacy:** the listing owner sees only the offered card, its grade and the offer maker's username, never the maker's collection. The offer maker sees the outcome of their offer, including the decline note.
  - **Every state change is a CSRF-protected POST** with a role check, and other collectors get a 404.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API catalog and pricing: unverified.** Both clients have been tested only against mocked responses. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Real (non-demo) collection totals** have been checked only in tests and a headless render, because demo mode has only demo prices.
- **Live image permissions:** placeholders stay until the final review.
- **"No free copy hides List for trade"** can't be checked in the browser until reservations exist (Phase 9). It's covered by a test that patches `free_copies`.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it. Use the Edit tool, or run Python from a script file.
- **Template escaping in tests:** Django escapes apostrophes as `&#x27;` in variables only, not in a template's own text. Check which one you're asserting on.
- **Messages carry over between users on one test client.** When a test switches collectors after an action that set a message, give the second collector a fresh `Client()`, or the message shows on their next page (Phase 7).
- **Test classes:** share setup through a base class with no tests of its own. Twice now (Phases 5 and 6), a first draft subclassed a TDD test class, which reruns or blanks its test.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.
- **Commit messages on Windows:** commit from a message file (`git commit -F <file>`). PowerShell 5.1 doesn't pipe a here-string to `git commit -F -` (Phase 6).

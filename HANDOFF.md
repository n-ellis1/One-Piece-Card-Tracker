# Handoff: implement Phase 9 only (Accept the offer → reservations)

**Next session goal:** implement **Phase 9** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 9**. The status block records Phases 1 to 8 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 9 covers user stories 65 (accept), 66–68, plus 26 and 43 once reservations exist. See also "Availability and concurrency" and "Testing" (the overlapping-request tests).
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 8).
- [docs/verification/phase-08.md](docs/verification/phase-08.md): how Phase 8 was built and verified, including the user's two rounds of changes. Phase 9's notes go in `docs/verification/phase-09.md`.

## Current state

- **Phases 1 to 8 are complete,** committed and pushed. The user verified Phase 8 in the browser in demo mode on 2026-12-06. 177 tests pass.
- **What Phase 8 added:**
  - **The `Offer` model** (`trading/models.py`, migration `0002_offer`): its own listing, maker, `CardVariant` and grade, and a nullable `entry` link (cleared when the entry is deleted). Statuses: pending, accepted, declined, withdrawn, closed. `decline_reason` is `owner_declined`, `listing_closed` or `accepted_another` (**defined for Phase 9, not used yet**). `status_label` gives the status in words; `resolved_at` records when it stopped being pending. A database rule allows one pending offer per maker per listing.
  - **`trading/services.py`:** `make_offer()`, `withdraw_offer()`, `decline_offer()` (refusals raise `OfferRefused`); `close_listing()` declines pending offers with `listing_closed`; `close_for_lost_entry(entry)` (replacing `close_listings_for_lost_entry()`) closes the entry's open listing, the pending offers on it and the owner's pending offers made with the entry, and returns `(listings_closed, own_offers_closed)`.
  - **`collection.services.remove_copies()`** returns `(entry, remaining, listings_closed, offers_closed)`.
  - **URLs (POST only):** `/listings/<pk>/offer/`, `/listings/offers/<pk>/withdraw/`, `/listings/offers/<pk>/decline/`.
  - **Listing detail** (`trading/templates/trading/detail.html`): the owner's "Pending offers" cards with Decline (the note "Accepting offers arrives in a later version." is where Accept goes). For anyone else: their pending offer card with Withdraw, or the decline note (only for the maker) and the offer search (`offer_q`, `pick`, at most 8 results, `OFFER_RESULT_LIMIT` in `trading/views.py`).
  - **Listings page:** "Your offers", and pending-offer counts in "Your listings".
- **Pending offers reserve nothing** (user, Phase 8). `collection.availability.free_copies()` still returns the quantity. **Phase 9 changes it in that one function** to subtract accepted trades that aren't completed or cancelled.
- **Not built yet:** `Trade`, `TradeMessage`, acceptance and reservations.

## How to work Phase 9

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviours are approved. Make each RED fail on an assertion, building scaffolding first if needed.
- **Key rules from the plan and PRD:**
  - **A `Trade` model in `trading`,** belonging to one accepted `Offer` on one `Listing`. Status accepted (Phases 10 and 11 add completed and cancelled). It keeps references to both participants, both variants and grades, and nullable links to both entries.
  - **Acceptance, in one transaction:** recheck free copies for both entries; accept the offer by a conditional update from pending; move the listing from open to in trade; decline competing pending offers with `accepted_another` ("the owner accepted another offer").
  - **Refused with "this card is currently reserved in another trade"** only when either entry has zero free copies. An entry with 2 copies and 1 reserved can still be accepted. An offer whose copy is reserved elsewhere **stays pending**.
  - **`free_copies()`** subtracts accepted trades that use the entry. Removals then respect reservations, and the List for trade control and offer search hide entries without a free copy. **The collection total still counts reserved copies.** Tile badges show reserved and available counts.
  - **Overlapping acceptances:** two threads on separate database connections compete for the last free copy, with a file-backed SQLite test database and the `IMMEDIATE` setting in force. Exactly one succeeds; the other gets the reserved message.
  - **Every state change is a CSRF-protected POST** with a role check (only the listing owner accepts), and other collectors get a 404.
- **Decide with the user:** where the owner lands after accepting (Trade Detail itself is Phase 10), and what an entry whose offered copy became reserved shows to its maker.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API catalog and pricing: unverified.** Both clients have been tested only against mocked responses. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Real (non-demo) collection totals** have been checked only in tests and a headless render, because demo mode has only demo prices.
- **Live image permissions:** placeholders stay until the final review.
- **"No free copy" cases** (List for trade hidden, an entry missing from the offer search) become checkable in the browser once reservations exist. They're covered by tests that patch `free_copies` in `collection.views`, `trading.services` or `trading.views`. **When `free_copies()` starts querying trades, check those patches still hit the right module.**
- **Offer search sort:** results sort by grading company code, so PSA lists before Ungraded, and grades sort as text ("10" before "9.5"). Fine so far; revisit if the user asks.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it, and plain `python` isn't on the Bash PATH. Use the Edit or Write tool.
- **Template escaping in tests:** Django escapes apostrophes as `&#x27;` in variables only, not in a template's own text. Check which one you're asserting on.
- **Messages carry over between users on one test client.** Give each collector their own `Client()`. In Phase 8, the owner's own "Declined usopp's offer" message also showed on the owner's next page, so a "username never shown" check must allow for the viewer's own messages.
- **Test classes:** share setup through a base class with no tests of its own (`OfferTestCase` in `trading/tests.py` is one).
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.
- **Commit messages on Windows:** commit from a message file (`git commit -F <file>`). PowerShell 5.1 doesn't pipe a here-string to `git commit -F -`.
- **PROMPTS.md code blocks:** use unlabelled code fences, because `ruff format` rewrites `python` blocks in Markdown.

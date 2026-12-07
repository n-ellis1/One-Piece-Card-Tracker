# Handoff: implement Phase 11 only (Sent, received and the exactly-once swap)

**Next session goal:** implement **Phase 11** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 11**. The status block records Phases 1 to 10 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 11 covers user stories 71 (the timeline), 72–75, 82–85, and 69 (closing when the last copy is traded away). See also "Availability and concurrency" (on completion) and "Testing" (overlapping final receipts).
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 10).
- [docs/verification/phase-10.md](docs/verification/phase-10.md): how Phase 10 was built and verified, including the three changes the user asked for after the browser review. Phase 11's notes go in `docs/verification/phase-11.md`.

## Current state

- **Phases 1 to 10 are complete,** committed and pushed. The user verified Phase 10 in the browser in demo mode on 2026-12-06. 203 tests pass.
- **What Phase 10 added:**
  - **`Trade`** (`trading/models.py`, migration `0004_trade_detail`) gains `cancelled_by`, `cancel_reason`, `cancelled_at`, `status_label` ("In progress", "Completed", "Cancelled"), `get_absolute_url()` and `other_participant(user)`. **No sent or received fields yet:** Phase 11 adds each participant's sent and received timestamps.
  - **`TradeMessage`:** `trade`, `author`, `kind` (`message` or `cancellation`), `text` (at most 1,000 characters) and `created_at`. Its `__str__` never shows the text, and it isn't in Django admin.
  - **`Offer.status_label`** follows the trade for accepted offers: "Accepted: trade in progress", "Accepted: trade cancelled", and already "Accepted: trade completed" for Phase 11.
  - **`trading/services.py`:** `participant_trades(user)` (the one lookup every trade view uses; anyone else gets a 404), `post_trade_message()` (checks the trade is still accepted inside the insert's transaction; a completed trade is refused with "This trade is over, so its thread is read-only."), `cancel_trade()` (a conditional update from accepted to cancelled, the reason posted, and the listing reopened only if it's still In trade and the listed copy is free after release), and `TradeRefused`.
  - **`trading/forms.py`:** `TradeMessageForm` and `CancelTradeForm`.
  - **`trading/trade_urls.py` and `trading/trade_views.py`** (namespace `trades`): `/trades/<pk>/`, `/trades/<pk>/message/` and `/trades/<pk>/cancel/`. `?refresh=1` on the page redirects to `#thread`; **Refresh trade must stay a GET form**, because a `#thread` link to the same page only scrolls (the Phase 10 bug).
  - **Trade Detail** (`trading/templates/trading/trade_detail.html`): both cards and grades, the status stamp, the thread, Refresh trade with "Last updated at", the message form and the Cancel section while in progress. **The sent and received timeline and buttons go here,** and Cancel must be hidden once any card is marked sent or received.
  - **Listings page** (`trading/templates/trading/index.html`): sections in this order: **Active trades** (`trading/includes/trade_summary.html`, "Offer accepted · Trade in progress", You give and You get, Open trade), Your listings, **Browse other collectors' listings** (never your own), Your offers, **Trade history**. The view splits trades on `status == accepted`, so a completed trade moves to Trade history with its "Completed" stamp without other changes.

## How to work Phase 11

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviours are approved. Make each RED fail on an assertion, building scaffolding first if needed. If a test passes on its first run because earlier work already covers it, report that rather than forcing a failure.
- **Key rules from the plan and PRD:**
  - **Sent:** each participant marks their own card sent, after a confirmation that warns this permanently locks cancellation. A sent mark can't be undone.
  - **Received:** confirmable only after the other card is marked sent. A participant can undo their own receipt until both have confirmed.
  - **Cancellation lock:** `cancel_trade()` must refuse once any card is marked sent or received. Put the check inside its conditional update, not only in the template.
  - **The swap**, once both receipts are confirmed, in one transaction, exactly once (a conditional update from accepted to completed): for each collector, one outgoing copy removed and one incoming copy added at its grade (raising a matching entry or creating one); entries at 0 deleted; the listing completed; listings and offers that needed a last copy now gone closed as "card no longer available" (`close_for_lost_entry()` already does this for removals).
  - **History:** trade, listing and offer pages must still render both printings and grades after their entries are deleted (the entry links are `SET_NULL`).
  - **Overlapping final receipts:** a `TransactionTestCase` with two threads on separate connections. `OverlappingAcceptanceTests` in `trading/tests.py` is the pattern. The swap must run exactly once.
  - **Every state change is a CSRF-protected POST,** looked up through `participant_trades()`.
- **Decide with the user:** whether "undo receipt" is a separate button or a toggle; the confirmation for "sent" (a browser `confirm()` needs JavaScript, while a server-side confirm step works without it); the timeline's wording; whether a completed trade's thread stays writable or becomes read-only; and what the reopened listing note and Trade history show for a completed trade.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API catalog and pricing: unverified.** Both clients have been tested only against mocked responses. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Real (non-demo) collection totals** have been checked only in tests and a headless render, because demo mode has only demo prices.
- **Live image permissions:** placeholders stay until the final review.
- **The test suite takes about 105–150 seconds.** `TransactionTestCase` tests flush every table afterwards, so keep them few.
- **Offer search sort:** results sort by grading company code, so PSA lists before Ungraded, and grades sort as text ("10" before "9.5"). Fine so far; revisit if the user asks.
- **Card detail refreshes prices:** a test that opens card detail with a `PriceEstimate` lacking `last_success_at` gets a demo refresh. Set `last_success_at` to now when the test needs the saved price kept.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it, and plain `python` isn't on the Bash PATH. Use the Edit or Write tool.
- **Template escaping in tests:** Django escapes apostrophes as `&#x27;` in variables only, not in a template's own text. Check which one you're asserting on.
- **Messages carry over between users on one test client.** Give each collector their own `Client()`.
- **Test classes:** share setup through a base class with no tests of its own (`OfferTestCase` and `TradeTestCase` in `trading/tests.py`). Don't subclass a class that has tests, or its tests run twice. `section(response, heading_id)` and `captured_logs()` in `trading/tests.py` are reusable helpers.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.
- **Commit messages on Windows:** commit from a message file (`git commit -F <file>`). PowerShell 5.1 doesn't pipe a here-string to `git commit -F -`.
- **PROMPTS.md code blocks:** use unlabelled code fences, because `ruff format` rewrites `python` blocks in Markdown.

# Handoff: implement Phase 12 only (Demo data command, README and the full-app check)

**Next session goal:** implement **Phase 12** of the approved plan, the last phase.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 12**. The status block records Phases 1 to 11 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 12 covers user story 90, the README requirements in CLAUDE.md, and the final review against the PRD and the assignment. "Out of Scope" and "Further Notes" feed the README's known limitations.
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, the commit and push rules, and the final-review rules (compare against the PRD and assignment, verify core workflows, validation and access rules in the browser, document scope changes and known limitations, setup steps, sample data and demo accounts in the README; the user writes REFLECTION.md in their own words).
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-07, Phase 11).
- [docs/verification/phase-11.md](docs/verification/phase-11.md): how Phase 11 was built and verified, including the DEFERRED vs IMMEDIATE comparison. Phase 12's notes go in `docs/verification/phase-12.md`.

## Current state

- **Phases 1 to 11 are complete,** committed and pushed. The user verified Phase 11 in the browser in demo mode on 2026-12-07. 212 tests pass.
- **What Phase 11 added:**
  - **`Trade`** (migration `trading/0005_trade_steps`): `owner_sent_at`, `maker_sent_at`, `owner_received_at`, `maker_received_at` and `completed_at`, plus `SIDE_FIELDS`, `side(user)`, `other_side()`, `has_started` and `timeline()`.
  - **`trading/services.py`:**
    - `mark_sent()`, `confirm_receipt()` and `undo_receipt()`, each a conditional update from accepted;
    - `cancel_trade()` now refuses once any step field is set;
    - `_complete_if_both_received()` runs inside `confirm_receipt()`'s transaction. It's a conditional update from accepted to completed, then both incoming copies are added, then both outgoing copies taken (leaving copies reserved by other trades), the listing goes to Completed, and `close_for_lost_entry()` plus deletion runs for any outgoing entry at 0.
  - **URLs:** `/trades/<pk>/sent/` (GET shows the server-side confirmation page, POST marks sent), `/trades/<pk>/received/` and `/trades/<pk>/received/undo/`.
  - **Templates:** `trading/confirm_sent.html`; a "Sent and received" section on Trade Detail (the timeline and buttons); the "Traded with … on …" note on the owner's completed listing.
- **The full trade lifecycle works:** list, offer, accept (reserve), message, cancel (before anything is sent), mark sent, confirm or undo receipt, and the exactly-once swap.

## How to work Phase 12

- `/implement` with the PRD and plan. `/tdd` fits the demo data command (rerunnable with no duplicates, and the expected users, entries, open listing and accepted trade with nothing marked sent).
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Make each RED fail on an assertion, building scaffolding first if needed. If a test passes on its first run, report that rather than forcing a failure.
- **The plan's Phase 12 scope:**
  - **The command:** safe to rerun. It creates two demo collectors with sample collections from the fictional demo catalog, including the OP99-001 regular and parallel pair; one open listing; and a separate accepted trade with neither card marked sent.
  - **The README:** setup steps, exact commands, demo mode, the demo logins, links to every project document, and the known limitations from the PRD.
  - **Docs:** the PRD and plan get any scope changes.
- **Decide with the user:**
  - the command's name;
  - the demo usernames and passwords (they'll be in the README, so they must be demo-only);
  - whether a rerun resets the demo users' data or only fills in what's missing;
  - which demo cards each collector gets;
  - whether the accepted trade should come from the regular and parallel pair;
  - whether to add `Trade` and `TradeMessage` to Django admin (`trading/admin.py` registers only `Listing` and `Offer`; `TradeMessage` was deliberately left out in Phase 10 to keep messages private).
- **Final review items in the plan:**
  - a full browser pass against the PRD and assignment: every core workflow, the validation messages, and the access rules (anonymous, another user, participant);
  - revisit live image permissions (PRD open decision 2) and whether the provider retention questions (open decision 3) affect the README's known limitations;
  - the user writes REFLECTION.md.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API catalog and pricing: unverified.** Both clients have been tested only against mocked responses. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Real (non-demo) collection totals** have been checked only in tests and a headless render, because demo mode has only demo prices.
- **Live image permissions:** placeholders stay until the final review.
- **A stuck trade:** once a card is marked sent, a trade can't be cancelled, so a collector who never sends or never confirms leaves it in progress with both copies reserved. This is out of scope (PRD) and recorded in the README's known limitations; `Trade` isn't in Django admin.
- **The test suite takes about 110–120 seconds.** `TransactionTestCase` tests flush every table afterwards, so keep them few. There are two: `OverlappingAcceptanceTests` and `OverlappingReceiptTests`.
- **Card detail refreshes prices:** a test that opens card detail with a `PriceEstimate` lacking `last_success_at` gets a demo refresh. Set `last_success_at` to now when the test needs the saved price kept.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it, and plain `python` isn't on the Bash PATH. Use the Edit or Write tool.
- **Template escaping in tests:** Django escapes apostrophes as `&#x27;` in variables only, not in a template's own text. Check which one you're asserting on.
- **Messages carry over between users on one test client.** Give each collector their own `Client()`.
- **Test classes:** share setup through a base class with no tests of its own (`OfferTestCase`, `TradeTestCase` and `TradeStepTestCase` in `trading/tests.py`). Don't subclass a class that has tests, or its tests run twice. `section(response, heading_id)` and `captured_logs()` are reusable helpers.
- **A temporary settings comparison** (for example `DEFERRED` vs `IMMEDIATE`) works from a settings module in the session scratchpad: set `PYTHONPATH` to its folder and pass `--settings=<module>`, with its own test database name. Never change `config/settings.py` for it.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.
- **Commit messages on Windows:** commit from a message file (`git commit -F <file>`). PowerShell 5.1 doesn't pipe a here-string to `git commit -F -`.
- **PROMPTS.md code blocks:** use unlabelled code fences, because `ruff format` rewrites `python` blocks in Markdown.

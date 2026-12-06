# Handoff: implement Phase 10 only (Trade Detail: access, messages, Refresh and cancellation)

**Next session goal:** implement **Phase 10** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 10**. The status block records Phases 1 to 9 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 10 covers user stories 70, 71 (cards, grades and status), and 76–81. See also "Availability and concurrency" (on cancellation) and "Requirements agreed but not shown in the prototype" (Trade Detail).
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 9).
- [docs/verification/phase-09.md](docs/verification/phase-09.md): how Phase 9 was built and verified, including the concurrency test. Phase 10's notes go in `docs/verification/phase-10.md`.

## Current state

- **Phases 1 to 9 are complete,** committed and pushed. The user verified Phase 9 in the browser in demo mode on 2026-12-06. 190 tests pass.
- **What Phase 9 added:**
  - **The `Trade` model** (`trading/models.py`, migration `0003_trade`): `offer` (one-to-one), `listing`, and each side's collector, variant, grade and nullable entry link: `owner`, `owner_variant`, `owner_grading_company`, `owner_grade`, `owner_entry` (the listed card) and `maker`, `maker_variant`, `maker_grading_company`, `maker_grade`, `maker_entry` (the offered card). `owner_grade_label` and `maker_grade_label`. `status`: accepted, completed, cancelled (**only accepted is used so far**). `accepted_at`. Database rule: one accepted trade per listing. **No sent, received or cancellation fields yet:** Phase 10 adds who cancelled, the reason and when; Phase 11 adds the sent and received timestamps.
  - **`collection.availability`:** `reserved_copies(entry)` counts accepted trades using the entry on either side; `free_copies(entry)` is the quantity minus that. Cancelling a trade (status to cancelled) releases both reservations automatically, with no other write.
  - **`trading/services.py`:** `accept_offer(owner, offer_pk)` (refusals raise `OfferRefused`) and `is_blocked_by_reservation(offer)`.
  - **URL:** `/listings/offers/<pk>/accept/` (POST only).
  - **Listing detail for the owner:** once accepted, an "Accepted offer" card (`id="accepted-offer"`) with the note "The trade page, with messages, sent and received steps and cancellation, arrives in a later version." **That's where the link to Trade Detail goes.** The maker sees the accepted offer only under Your offers ("Accepted: trade in progress"), which is the other place to link it. An in-trade listing is a 404 for everyone but its owner.
  - **The reservation note** (`trading/templates/trading/includes/reservation_note.html`) on pending offers blocked by a reservation, for both sides.
  - **Tests use a file-backed database,** `test_db.sqlite3` (git-ignored), so separate connections share one SQLite file. `OverlappingAcceptanceTests` in `trading/tests.py` is the pattern for overlapping-request tests: a `TransactionTestCase`, two threads at a `threading.Barrier`, each closing its `connection` when done, and a patched `trading.services.free_copies` with a short sleep to widen the race window.

## How to work Phase 10

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviours are approved. Make each RED fail on an assertion, building scaffolding first if needed. If a test passes on its first run because earlier work already covers it, report that rather than forcing a failure (user, Phase 9).
- **Key rules from the plan and PRD:**
  - **`/trades/<pk>/`** is visible only to the two participants; a third collector gets a 404 (or 403) for the page and every trade action. It shows both cards and grades and the trade status as a stamp-style badge in words.
  - **`TradeMessage`:** a trade, an author, text only, at most 1,000 characters. A Refresh trade button, no auto-refresh, no unread badges. **Message text must never appear in logs** (test with captured log output).
  - **Cancellation:** either participant, alone, with a required reason. A conditional update from accepted to cancelled releases both reservations, posts the reason in the thread and makes the thread read-only (posting is refused). The listing reopens (in trade → open) **with no pending offers** only if the owner still has a free copy; otherwise it stays closed. In Phase 10 cancellation is always allowed; Phase 11 locks it once a card is marked sent.
  - **Phase 9 left one check half-shown:** "an offer whose copy is reserved elsewhere … can be accepted once that other trade is gone". Phase 10's cancellation is the first way a trade goes away, so cover it directly: cancel the trade, then accept the still-pending offer.
  - **Every state change is a CSRF-protected POST** with a participant check.
- **Decide with the user:** what a reopened listing shows about the cancelled trade; whether competing offers that were declined with "the owner accepted another offer" stay declined (the plan says the listing reopens "with no pending offers"); where Trade Detail is linked from (the accepted offer card, Your offers, and perhaps a "Your trades" list); and the trade status wording.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API catalog and pricing: unverified.** Both clients have been tested only against mocked responses. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Real (non-demo) collection totals** have been checked only in tests and a headless render, because demo mode has only demo prices.
- **Live image permissions:** placeholders stay until the final review.
- **Trades in the local `db.sqlite3` never end yet,** so copies reserved during the Phase 9 browser checks stay reserved until Phase 10 can cancel them.
- **The test suite takes about 90–105 seconds** now that it uses a file. `TransactionTestCase` tests flush every table afterwards, so keep them few.
- **Offer search sort:** results sort by grading company code, so PSA lists before Ungraded, and grades sort as text ("10" before "9.5"). Fine so far; revisit if the user asks.
- **Card detail refreshes prices:** a test that opens card detail with a `PriceEstimate` lacking `last_success_at` gets a demo refresh. Set `last_success_at` to now when the test needs the saved price kept.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it, and plain `python` isn't on the Bash PATH. Use the Edit or Write tool.
- **Template escaping in tests:** Django escapes apostrophes as `&#x27;` in variables only, not in a template's own text. Check which one you're asserting on.
- **Messages carry over between users on one test client.** Give each collector their own `Client()`.
- **Test classes:** share setup through a base class with no tests of its own (`OfferTestCase` in `trading/tests.py` is one). Don't subclass a class that has tests, or its tests run twice.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.
- **Commit messages on Windows:** commit from a message file (`git commit -F <file>`). PowerShell 5.1 doesn't pipe a here-string to `git commit -F -`.
- **PROMPTS.md code blocks:** use unlabelled code fences, because `ruff format` rewrites `python` blocks in Markdown.

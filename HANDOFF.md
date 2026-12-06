# Handoff: implement Phase 5 only (Prices and card detail)

**Next session goal:** implement **Phase 5** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 5**. The status block records Phases 1 to 4 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 5 covers user stories 31, 32, 40, 47–53, and 89 for demo prices, plus "Catalog and prices (Q6, Q9, research §8)".
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 4).
- [docs/verification/phase-04.md](docs/verification/phase-04.md): how Phase 4 was built and verified. Phase 5's notes go in `docs/verification/phase-05.md`.

## Current state

- **Phases 1 to 4 are complete,** committed and pushed. The user verified Phase 4 in the browser on 2026-12-06. 89 tests pass.
- **What Phase 4 added:**
  - **`collection/availability.py`:** `free_copies(entry)`, the shared free-copy check. It returns the quantity until Phase 9 subtracts reservations. Call it in the same atomic block as the change it allows.
  - **`collection/services.py`:** `remove_copies(owner, entry_pk, count)` and `NotEnoughFreeCopies`. The owner-scoped lookup, the check, a conditional decrement and the deletion at 0 run in one transaction.
  - **`/collection/<pk>/remove/`** (POST only, `collection:remove`): 404 for an entry that isn't the collector's. Each entry on My Collection has a "Copies to remove" box and a Remove button, with no browser-side maximum.
  - Grading uses the existing flows: remove one Ungraded copy, add it again at its grade.
- **Not built yet:** prices and card detail (Phase 5), the Wanted Poster grid and total (Phase 6), and everything to do with trading.

## How to work Phase 5

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviors are approved. In Phase 4 the user once asked to see one RED and then go straight to a combined fix; follow such an instruction only when the user gives it.
- **Phase 5 will add `/collection/<pk>/`** (card detail, already in the plan's URL list). It must be owner-scoped like the remove URL.
- **Key rules from the plan:** only `market_price` (never `low_price`); TCG API Free's price is saved only as the Ungraded estimate; graded entries never borrow it; refresh when missing or more than 24 hours old; a failed refresh keeps the last price and waits 15 minutes; demo prices stay labelled; every provider call is mocked.
- Finish the phase the same way as before: the five checks, browser verification by the user, `docs/verification/phase-05.md`, a plan update, then one commit and push only after the user's go-ahead.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API response format: unverified.** The client reads rows from the response's `data` key and has been tested only against a mocked response. Before relying on live prices in Phase 5, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Live image permissions:** placeholders stay until the final review.
- **Phase 4's optional grading browser step** (remove Ungraded, add PSA 10) wasn't reported separately. It uses only the verified remove and add flows.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it, and a Python heredoc once corrupted `collection/tests.py`. Use the Edit tool, or run Python from a script file and write bytes.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.

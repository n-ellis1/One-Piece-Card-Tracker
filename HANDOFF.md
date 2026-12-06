# Handoff: implement Phase 6 only (Wanted Poster My Collection and the partial total)

**Next session goal:** implement **Phase 6** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 6**. The status block records Phases 1 to 5 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 6 covers user stories 29, 30, 34–39, 41, 42 and 44–46, plus "My Collection design (prototype decision)" and the partial total under "Requirements agreed but not shown in the prototype".
- [prototypes/README.md](prototypes/README.md) and `prototypes/my-collection-layouts.html`: the approved Wanted Poster design, its seeded wear, and the search and sort controls.
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 5).
- [docs/verification/phase-05.md](docs/verification/phase-05.md): how Phase 5 was built and verified. Phase 6's notes go in `docs/verification/phase-06.md`.

## Current state

- **Phases 1 to 5 are complete,** committed and pushed. The user verified Phase 5 in the browser in demo mode on 2026-12-06. 110 tests pass.
- **What Phase 5 added:**
  - **`catalog.models.PriceEstimate`:** one row per variant and grade, with the price, source, as-of date, `last_success_at`, `last_attempt_at` and a demo flag. TCG API Free's `market_price` is saved only as the **Ungraded** estimate; graded entries use only an estimate at their own grade.
  - **`catalog/pricing.py`:**
    - the demo, TCG API and `failing` pricing providers, chosen with `PRICING_PROVIDER`
    - `refresh_if_due(entry)`, used only by card detail
    - `attach_saved_estimates(entries)`, which sets `entry.estimate` from saved data in one query and never calls a provider
  - **`/collection/<pk>/`** (`collection:detail`): owner-only card detail with the price, its source and date, the demo label, and the no-price messages.
  - **My Collection** shows each entry's saved price, or "No price estimate available" or "No graded estimate available", and a "View card details" link. The price markup is in `collection/templates/collection/includes/price.html`.
  - **`CollectionEntry.is_graded`** property.
- **Not built yet:** the Wanted Poster grid, search and sort of My Collection, and the partial total (Phase 6), and everything to do with trading.

## How to work Phase 6

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviours are approved. Make each RED fail on an assertion, building scaffolding first if needed.
- **Key rules from the plan and PRD:**
  - **The total** multiplies each copy by the estimate for its **exact** printing and grade. It leaves out copies with no estimate and says "based on N of M copies", with the price date range. It shows "No estimate available" when no copy has a usable price.
  - **Demo prices** never count in a real total, and a demo total is labelled. `PriceEstimate.is_demo` is the flag.
  - **Sort options:** Newest added (default), Oldest added, Price high to low, Price low to high, Name A–Z and Name Z–A. Unpriced entries sort last in both price sorts. Search by name or number combines with sort.
  - **Poster wear** is seeded from the entry, so it stays the same across requests, search and sort. It stays subtle behind text that passes contrast checks, and statuses are written in words.
  - **My Collection** must keep reading saved prices only. Use `attach_saved_estimates()`, never `refresh_if_due()`.
  - **Reserved and available badges:** reservations arrive in Phase 9. Use `collection.availability.free_copies(entry)`, which returns the quantity for now.
- Finish the phase the same way as before: the five checks, browser verification by the user, `docs/verification/phase-06.md`, a plan update, then one commit and push only after the user's go-ahead.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API catalog and pricing: unverified.** Both clients have been tested only against mocked responses. The client reads rows from the response's `data` key. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Live image permissions:** placeholders stay until the final review.
- **Failed-refresh check in demo mode:** saved prices aren't due for 24 hours, so the README gives a `manage.py shell -c` command that marks them as checked 2 days ago before `PRICING_PROVIDER=failing` is tried.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it, and a Python heredoc once corrupted `collection/tests.py`. Use the Edit tool, or run Python from a script file and write bytes.
- **Template escaping in tests:** Django escapes apostrophes as `&#x27;`, so `assertContains` on text like "couldn't" needs `escape(...)`.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.

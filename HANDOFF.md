# Handoff: implement Phase 3 only (Scan Card: demo vision, then Grok)

**Next session goal:** implement **Phase 3** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 3**. The status block records Phases 1 and 2 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). The scan flow is under "Scan flow (Q5, Q11, LC-03 to LC-04a)".
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 2).
- [docs/verification/phase-02.md](docs/verification/phase-02.md): how Phase 2 was built and verified. Phase 3's notes go in `docs/verification/phase-03.md`.
- [docs/research/live-provider-checks.md](docs/research/live-provider-checks.md): LC-03 to LC-04a, for Grok's structured-output schema, the "OP05-119 R2" code cleanup and the non-English reading.

## Current state

- **Phases 1 and 2 are complete,** committed and pushed. The user verified Phase 2 in the browser on 2026-12-06. 40 tests pass.
- **What Phase 2 added:**
  - **`catalog` app:** `CardVariant` (unique per provider and provider ID, with a demo flag). `catalog/providers.py` has the provider interface (`CatalogCard`, `get_catalog_provider()`, `ProviderNotConfigured`, `ProviderError`), `DemoCatalogProvider` and `TcgApiCatalogProvider` (standard library only). The demo catalog is in `catalog/demo_catalog.py`, with self-made SVG mock images in `static/catalog/demo/`. `catalog/images.py` decides when to show an image or the placeholder.
  - **`collection` app:**
    - `CollectionEntry` with three database rules: one entry per owner, printing and grade; a grade that matches the company; and a quantity of at least 0.
    - `collection/grades.py` holds the companies and grades. Ungraded is `UNGRADED` with an empty grade.
    - `GradeForm` has the cross-field check.
    - `add_confirmed_copy` in `collection/services.py` saves the variant and adds a copy, in one atomic block.
  - **Pages:** `/collection/add/search/` (manual search) and `/collection/add/confirm/` (grade picker, what you own, the quantity it will become, and Confirm, Back and Cancel). My Collection is a plain list for now.
  - **Selection token** (`collection/selection.py`): a signed token carries the chosen candidate to the confirm step. It is tied to the collector and expires after 10 minutes. **Phase 3's scan candidates should reuse the same search results and confirm step,** so scanning and manual search follow the same rule (PRD story 21).
  - **Settings:** `CATALOG_PROVIDER` (`demo` or `tcgapi`) and `TCGAPI_KEY`. A blank key, or one still set to the `.env.example` placeholder, shows the setup message.
- **Not built yet:** vision providers and scanning (Phase 3), removing copies (Phase 4), prices and card detail (Phase 5), the Wanted Poster grid and total (Phase 6), and everything to do with trading.

## How to work Phase 3

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviors are approved.
- Phase 3 will need a `VISION_PROVIDER` setting (`demo` or `grok`) that follows the same pattern as `CATALOG_PROVIDER`: explicit choice, a setup message when the key is missing, and no fallback to demo data.
- Finish the phase the same way as Phases 1 and 2: the five checks, browser verification by the user, `docs/verification/phase-03.md`, a plan update, then one commit and push only after the user's go-ahead.

## Open items

- **Live TCG API response format: unverified.** The client reads rows from the response's `data` key and has been tested only against a mocked response. The optional Phase 2 live check wasn't run. Confirm it in a live check and record the result in `docs/research/live-provider-checks.md` before relying on live data.
- **Before any live Grok scan:** revisit xAI's retention and training terms (PRD open decision 3). The plan's "When to revisit open decisions" table still applies.
- **Live image permissions:** placeholders stay until the final review.
- **Windows encoding:** piping non-ASCII text (such as an en dash) into `uv run python -` through a heredoc garbles it. Use the Edit tool, or run Python with `PYTHONUTF8=1` from a script file.

# Handoff: implement Phase 4 only (Remove copies and the grading swap)

**Next session goal:** implement **Phase 4** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 4**. The status block records Phases 1 to 3 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 4 covers user stories 25–28 under "Grades and quantities", and the free-copy rule under "Availability and concurrency (Q1)".
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 3).
- [docs/verification/phase-03.md](docs/verification/phase-03.md): how Phase 3 was built and verified. Phase 4's notes go in `docs/verification/phase-04.md`.

## Current state

- **Phases 1 to 3 are complete,** committed and pushed. The user verified Phase 3 in the browser in demo mode on 2026-12-06. 78 tests pass.
- **What Phase 3 added:**
  - **Vision (`catalog/vision.py`):** `ScanReading`, `extract_card_codes()`, `DemoVisionProvider` (recognizes the bundled samples by SHA-256), `GrokVisionProvider` (`grok-4.3`, `store: false`, strict schema, standard library only) and `get_vision_provider()`. Settings: `VISION_PROVIDER` (`demo` or `grok`) and `XAI_API_KEY`.
  - **Uploads (`catalog/uploads.py`):** JPEG, PNG and WebP up to 5 MB, decoded in full with **Pillow** (a new dependency). `InMemoryOnlyUploadHandler` is the only upload handler, so no upload is written to a temporary file.
  - **Demo samples:** five PNG mock cards in `static/catalog/demo/scan/`, made by `scripts/make_demo_scan_samples.py`, and described in `catalog/demo_scans.py`. Regenerating them changes their bytes, which the demo scanner matches on.
  - **Pages:** `/collection/add/scan/` and the new `/collection/add/scan/results/`, which reads a signed scan token (`collection/selection.py`). The candidate list is a shared include (`collection/includes/candidate_list.html`), and the confirm step's Back link returns a scan to its results.
  - **Demo scans always search the demo catalog,** whatever `CATALOG_PROVIDER` says.
- **Not built yet:** removing copies (Phase 4), prices and card detail (Phase 5), the Wanted Poster grid and total (Phase 6), and everything to do with trading.

## How to work Phase 4

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviors are approved.
- **The free-copy helper** is shared by later phases (listings, offers, acceptance). With no trades yet, free copies equal the quantity. Keep the check and the change it allows in one atomic block, as the plan's concurrency rules say.
- Removing copies is a POST with CSRF protection, scoped to the owner. The entry is deleted when its quantity reaches 0.
- Finish the phase the same way as before: the five checks, browser verification by the user, `docs/verification/phase-04.md`, a plan update, then one commit and push only after the user's go-ahead.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses, and Phase 3 was verified in demo mode. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API response format: unverified.** The client reads rows from the response's `data` key and has been tested only against a mocked response. Confirm it in a live check before relying on live data.
- **Live image permissions:** placeholders stay until the final review.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it. In Phase 3, a Python heredoc that rewrote `collection/tests.py` also turned escape sequences into raw bytes and changed every line ending. Use the Edit tool, or run Python from a script file and write bytes.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.

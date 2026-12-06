# Handoff: implement Phase 2 only (manual search → confirm → saved entry, demo catalog)

**Next session goal:** implement **Phase 2** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 2**. The status block records Phase 1 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md).
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 1).
- [docs/verification/phase-01.md](docs/verification/phase-01.md): how Phase 1 was verified. Phase 2's notes go in `docs/verification/phase-02.md`.

## Current state

- **Phase 1 is complete,** committed and pushed. The user verified it in the browser on 2026-12-06.
- **What exists:**
  - a uv project (`pyproject.toml`, `uv.lock`) with Django 6.1.4, python-dotenv and Ruff. uv runs Python 3.14; Python isn't on the PATH, so always use `uv run`.
  - `config/settings.py`: settings from `.env`, SQLite with `transaction_mode: IMMEDIATE` and a 20-second timeout, `LOGIN_URL`, and sign-in and sign-out redirects.
  - `accounts`: `SignUpView` (signs the new collector in and goes to My Collection) and Django's `LoginView` and `LogoutView` (POST only) at `/accounts/signup/`, `/accounts/login/` and `/accounts/logout/`.
  - `collection`: an empty, sign-in-only `my_collection` view at `/collection/`. `models.py` and `admin.py` are empty stubs, ready for `CollectionEntry`.
  - `templates/base.html`, `templates/includes/form_fields.html` (form rendering with "Error:" wording) and `static/css/site.css` (the Wanted Poster palette, with contrast figures in its header comment).
  - `.env.example` with placeholders. The local `.env` holds `TCGAPI_KEY` and `XAI_API_KEY` only.
- **Not built yet:** the `catalog` app, providers, `CardVariant`, `CollectionEntry`, prices, scanning, listings and trades.

## How to work Phase 2

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviors are approved.
- Finish the phase the same way as Phase 1: the five checks, browser verification by the user, `docs/verification/phase-02.md`, a plan update, then one commit and push only after the user's go-ahead.

## Open items

- The plan's "When to revisit open decisions" table still applies. Phase 2 has an optional live TCG API check; revisit the TCG API non-commercial and retention questions (PRD open decision 3) before relying on live data.
- Live image permissions: placeholders stay until the final review.

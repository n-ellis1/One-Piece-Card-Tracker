# Handoff: implement Phase 1 only (project skeleton, accounts, signed-in shell)

**Next session goal:** implement **Phase 1** of the approved plan, and nothing past it. Phase 1 covers the project skeleton, accounts and the signed-in shell. The PRD and the 12-phase plan are written and approved.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md):
  - **The architectural decisions header.** It sets the apps, models, URLs, the SQLite `IMMEDIATE` setting, provider selection and the demo catalog. Phase 1 only needs the parts it touches.
  - **Phase 1:** stories 1, 2 and 5, with story 3 starting here. The section lists what to build, the automated checks and the browser verification.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Its change log records both drafts.
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-03, `/to-prd` and `/prd-to-plan`) has the decisions made this session.
- [prototypes/README.md](prototypes/README.md): the approved Wanted Poster look. Phase 1 only needs the base palette and readability rules. The tile grid comes in Phase 6.

## Current state

- **Approved this session:**
  - the PRD, revised once after the user's review
  - the 12-phase plan
  - grading options of Ungraded, plus PSA, BGS, CGC and Other with grades 1–10 in half steps
  - the fictional demo pair **OP99-001**, "Captain Redbeard" and "Captain Redbeard (Parallel)". Its data stays separate from the live catalog.
- **Nothing is built yet.** There's no Django project, no `pyproject.toml` and no `.env.example`. Python isn't on the PATH, so run Python through `uv`.
- **Final plan revision (2026-12-03),** made before the planning commit. It doesn't touch Phase 1, and the details are in the plan's status block and in `PROMPTS.md`:
  - **Phase 5:** TCG API Free's `market_price` is saved only as an Ungraded estimate.
  - **Phase 7:** a listing closes when its owner removes the last copy.
  - **Phase 8:** that rule extends to pending offers.
  - **Phase 10:** an impossible browser step was removed.
- **The planning checkpoint:** the user is committing `prd/`, `plans/`, `HANDOFF.md` and `PROMPTS.md` as a planning checkpoint, then clearing the session.
  - **Before starting, check with `git status` and `git log`** that the commit happened.
  - If the files are still uncommitted, ask the user before going further. Don't stage, commit or push without the user's go-ahead.

## Phase 1 scope guard

**In scope:**
- a uv-managed Django project, version 5.1 or newer so that SQLite's `transaction_mode` can be set
- Ruff configured
- SQLite with `"transaction_mode": "IMMEDIATE"` and a 20-second `timeout`
- the `accounts` app: open sign-up, plus Django's sign-in and sign-out at `/accounts/signup/`, `/accounts/login/` and `/accounts/logout/`
- a base layout in the Wanted Poster palette: no official logos, statuses written in words, and text that passes contrast checks
- an empty, sign-in-only My Collection page at `/collection/`
- README setup commands, and an `.env.example` with placeholders

**Out of scope until later phases:** the catalog, providers, entries, prices, scanning, listings and trades.

**Finishing the phase:**
1. Run the five CLAUDE.md checks.
2. Ask the user to verify Phase 1 in the browser.
3. Record the results in the verification notes. The plan doesn't pin their location yet, so agree on one with the user (for example `docs/verification/`).
4. Update the plan.
5. Ask the user before the single Phase 1 commit and push.

## Open items

- **Live provider checks:** xAI's retention and training terms, and TCG API's non-commercial and cancellation terms. Neither blocks Phase 1. The plan's "When to revisit open decisions" table gives the phase for each.
- **Live image permissions:** placeholders stay until the final review.

## Suggested skills

- **`/implement` for Phase 1 only,** with the PRD and plan. This is the next step after the planning commit and `/clear`.
- `/tdd` where it fits, for example the sign-up validation and the sign-in redirects.

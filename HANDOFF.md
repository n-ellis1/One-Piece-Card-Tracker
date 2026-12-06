# Handoff: implement Phase 7 only (Listings)

**Next session goal:** implement **Phase 7** of the approved plan, and nothing past it.

## Read first

- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): the architectural decisions header and **Phase 7**. The status block records Phases 1 to 6 as complete.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): read it before changing behaviour (CLAUDE.md). Phase 7 covers user stories 54–59, story 69 for open listings, and the start of story 4. See also "Trading", "Trade history", "Availability and concurrency" and "URL and form behaviour".
- [CLAUDE.md](CLAUDE.md): the workflow, the five checks, and the commit and push rules.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-06, Phase 6).
- [docs/verification/phase-06.md](docs/verification/phase-06.md): how Phase 6 was built and verified. Phase 7's notes go in `docs/verification/phase-07.md`.

## Current state

- **Phases 1 to 6 are complete,** committed and pushed. The user verified Phase 6 in the browser in demo mode on 2026-12-06. 121 tests pass.
- **What Phase 6 added:**
  - **The Wanted Poster grid** on My Collection (`collection/templates/collection/includes/poster.html`). Each tile has "N reserved" and "N available" badges from `free_copies()`.
  - **`collection/wear.py`:** per-entry wear seeded from the entry's pk, with all wear layers behind the text. Poster text is ink only, for contrast.
  - **`collection/browse.py`:** search by name or number, and the six sorts. One GET form (`?q=…&sort=…`) keeps both choices.
  - **`collection/totals.py`:** the partial total for the whole collection. Demo prices get their own labelled line.
  - **No new models or URLs.**
- **Not built yet:** the `trading` app and everything in it (listings, offers, trades, messages).

## How to work Phase 7

- `/implement` with the PRD and plan, and `/tdd` where it fits.
- **The user's rule for TDD (2026-12-06):** after each failing test, stop and show the test, why it failed and what passing will prove, then wait for the user's review **before writing the fix**. Don't run straight through to green, even after the behaviours are approved. Make each RED fail on an assertion, building scaffolding first if needed.
- **Key rules from the plan and PRD:**
  - **A new `trading` app with a `Listing` model.** It keeps its own FK to the `CardVariant`, the grade (company and value, with Ungraded as `UNGRADED` and an empty grade, as on entries), and an FK to the owner. It also has a nullable link to the `CollectionEntry`, so history survives when the entry is deleted.
  - **Listing statuses:** open, in trade, closed and completed. Phase 7 uses open and closed.
  - **Listing needs a free copy.** Use `collection.availability.free_copies(entry)`, in the same atomic block as the change it allows. An owner can list their only copy.
  - **At most one open listing per entry.** Consider a database constraint as well as the check.
  - **Closing** is a conditional update from open to closed. If no row changed, stop with a message. A closed listing never reopens by itself.
  - **Removing the last copy** of a listed entry closes its open listing as "card no longer available". Removing one of several copies leaves the listing open. This belongs inside `collection.services.remove_copies()`'s transaction.
  - **`/listings/`** (any signed-in collector) browses and searches open listings by name or number, showing the printing, the grade and the owner's username only. **`/listings/<pk>/`** shows only the listed card. Every state change is a CSRF-protected POST. Only the owner can create or close a listing. Never reveal anything else about another collector's collection.
  - **Wear and readability rules** from Phase 6 apply if listings reuse the poster look. Statuses are written in words.

## Open items

- **Live Grok check: pending.** The client has only been tested against mocked responses. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.
- **Live TCG API catalog and pricing: unverified.** Both clients have been tested only against mocked responses. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3).
- **Real (non-demo) collection totals** have been checked only in tests and a headless render, because demo mode has only demo prices.
- **Live image permissions:** placeholders stay until the final review.
- **Windows encoding and line endings:** piping non-ASCII text into `uv run python -` through a heredoc garbles it. Use the Edit tool, or run Python from a script file.
- **Template escaping in tests:** Django escapes apostrophes as `&#x27;`, so `assertContains` on text like "couldn't" needs `escape(...)`.
- **Test classes:** share setup through a base class with no tests of its own. Twice now (Phases 5 and 6), a first draft subclassed a TDD test class, which reruns or blanks its test.
- **`ruff check --fix`** removes imports that aren't used yet. Run it after the code that uses them is in place.

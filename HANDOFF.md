# Handoff: all 12 phases complete

**State:** the approved plan is fully built. Phase 12 (the demo data command, the README and the full-app check) was verified in the browser in demo mode on 2026-12-07. 216 tests pass.

## Read first

- [README.md](README.md): setup, demo mode, `seed_demo` and the demo logins, the checks, the project documents and the known limitations.
- [plans/one-piece-card-tracker.md](plans/one-piece-card-tracker.md): every phase's status and notes.
- [prd/one-piece-card-tracker.md](prd/one-piece-card-tracker.md): the requirements and the change log, including Phase 12's demo data decisions.
- [docs/verification/phase-12.md](docs/verification/phase-12.md): the final review.
- [PROMPTS.md](PROMPTS.md): the newest entry (2026-12-07, Phase 12).

## Demo data

- `uv run python manage.py seed_demo` creates `demo_ana` and `demo_ben` (password `demo-collector-pass`), their collections, Ben's open listing and an accepted trade. A rerun changes nothing; `--reset` rebuilds the starting state in one transaction.
- It runs only with `DEBUG` on and all three providers set to `demo`. It only changes accounts it marked (`accounts.DemoAccount`), and `--reset` refuses when a demo collector has any listing, offer or trade with a non-demo collector.

## Open items

- **REFLECTION.md:** the user writes it in their own words.
- **Live provider checks** (optional, recorded in `docs/research/live-provider-checks.md`):
  - **TCG API catalog and pricing:** checked end to end once in LC-05 (2026-12-08): OP07-109 Monkey.D.Luffy (TR), ID 704647, saved at $117.40. That check found Cloudflare blocking Python's default User-Agent; the client now sends `card-tracker/1.0`, and 401/403 show a clear, non-retryable message. Whether TCG API recommends a User-Agent format is undocumented; a draft question to their support is in the conversation, not sent. The current terms are cited in the README.
  - **Live artwork:** LC-06 (2026-12-07) found no source granting display rights. Placeholders stay; live search results and the confirm page link to the TCGplayer product page instead (PRD story 92). Embedded thumbnails wait for confirmed permission.
  - **Optional live thumbnails (LC-07, 2026-12-08, PRD story 93):** `LIVE_CARD_THUMBNAILS=True` in `.env` (off by default) shows each live printing's own image on search results, the confirm page, My Collection and card detail, with the placeholder and link as the fallback. Built and checked live with OP07-109 and OP01-120. The user verified it in the browser in both modes; see `docs/verification/post-v1-live-thumbnails.md`.
  - **Grok scanning:** not run. Revisit xAI's retention and training terms first (PRD open decision 3).
- **Local `.env` is in live mode** (`CATALOG_PROVIDER=tcgapi`, `PRICING_PROVIDER=tcgapi`) since LC-05. Set both back to `demo` and restart the server before running `seed_demo`, which refuses outside demo mode.
- **Real (non-demo) collection totals** have been checked only in tests and a headless render.
- **Known limitations** are listed in the README, including the stuck trade once a card is marked sent.

## Working notes

- The test suite takes about two minutes. `TransactionTestCase` tests flush every table, so keep them few.
- `seed_demo` tests set `DEBUG=True` through `override_settings`, because the test runner turns it off.
- Commit from a message file (`git commit -F <file>`) on Windows. Use unlabelled code fences in PROMPTS.md.

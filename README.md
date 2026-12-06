# One Piece Card Tracker

A Django web app where each collector keeps a private collection of exact One Piece Card Game printings and can trade one copy for one copy with other collectors.

**Status:** Phases 1 and 2 of 12 are complete. Sign-up, sign-in and sign-out work. Collectors can search the catalog by name or card number, pick the exact printing and grade, confirm it, and see their cards in My Collection. Adding the same printing and grade again raises the quantity. Scanning, prices, removing copies and trading come in later phases.

## Setup

You need [uv](https://docs.astral.sh/uv/). Python doesn't need to be on your PATH; uv provides it. Run every command from the repo root.

```
uv sync
copy .env.example .env      # Windows (use `cp` on macOS/Linux)
uv run python manage.py migrate
uv run python manage.py runserver
```

Open http://127.0.0.1:8000/ and choose **Sign up**. To use Django admin, create an account with `uv run python manage.py createsuperuser`.

### Providers and demo mode

`CATALOG_PROVIDER` in `.env` chooses the card catalog:

- `demo` (the default in `.env.example`): a small fictional catalog with self-made mock card images. It needs no API key. Try searching for `OP99-001` or `Redbeard`.
- `tcgapi`: the TCG API Free plan (English printings only). It needs `TCGAPI_KEY`. If the key is missing, or still the placeholder, the search page shows a setup message. The app never falls back to demo data.

Settings are read from `.env` (see `.env.example`). Local development needs no changes: `DJANGO_DEBUG` defaults to `True`, and a development-only secret key is used while it is on. Real keys and `.env` are never committed.

## Checks

Run these from the repo root before finishing a phase:

```
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py test
uv run ruff check .
uv run ruff format --check .
```

## Project documents

- [PRD](prd/one-piece-card-tracker.md): the product requirements and decisions
- [Implementation plan](plans/one-piece-card-tracker.md): the 12 phases and their checks
- [Provider research](docs/research/one-piece-api-options.md) and [live provider checks](docs/research/live-provider-checks.md)
- [Prototypes](prototypes/README.md): the approved Wanted Poster design for My Collection
- Verification notes, one per phase: [Phase 1](docs/verification/phase-01.md), [Phase 2](docs/verification/phase-02.md)
- [AI session log](PROMPTS.md)
- [CLAUDE.md](CLAUDE.md): project instructions

## Known limitations so far

- Password reset by email is out of scope. An admin can reset a password in Django admin.
- The live TCG API client hasn't been checked against a real response yet. It is tested against a mocked one. Demo mode needs no key.
- Live catalog images show a placeholder until image permissions are settled. Demo cards use self-made mock images.

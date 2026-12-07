# One Piece Card Tracker

A Django web app where each collector keeps a private collection of exact One Piece Card Game printings and can trade one copy for one copy with other collectors.

**Status:** Phases 1 to 11 of 12 are complete. Sign-up, sign-in and sign-out work. Collectors can add a card by searching the catalog by name or card number, or by scanning a photo of the card. Either way they pick the exact printing and grade and confirm it before anything is saved, then see their cards in My Collection. Adding the same printing and grade again raises the quantity. Collectors can remove one or more copies of an entry from My Collection. A removal of more copies than are free is refused, and an entry disappears when its last copy is removed. To record a graded card, remove one Ungraded copy and add it again at its grade.

Each card has a private detail page with its printing, grade, quantity and price estimate, showing the price's source and date. Graded copies show "No graded estimate available" and never borrow the Ungraded price. My Collection shows saved prices and works when a pricing provider is down.

My Collection is a grid of Wanted Posters, one per entry, each with its own worn look that stays with the card wherever it moves in the grid. Above the grid:
- **The estimated collection value** covers the whole collection, for example "Estimated collection value: $47.50 based on 4 of 9 copies", with the price dates. Copies without a price for their exact printing and grade are left out. Demo prices are never counted in it; they get their own labelled "Demo estimate" line.
- **Search my collection** filters by name or card number.
- **Sort by** offers Newest added (the default), Oldest added, Price high to low, Price low to high, Name A–Z and Name Z–A. Unpriced cards go last in both price sorts, and changing the sort keeps the search.

**Listings:** a collector can list any card they own with a free copy for a one-for-one trade, even their only copy, using **List for trade** on its poster or card detail page. Each collection entry can have one open listing at a time, and its poster then links to it. **Listings** in the header has separate sections, in this order: **Active trades** (when there are any), **Your listings**, **Browse other collectors' listings**, **Your offers** and **Trade history**. Browse shows other collectors' open listings, never your own, and is searchable by card name or number. Each shows only the listed card, its grade and the owner's username. Under "Your listings", a collector sees their own listings and their status. The owner can close a listing, and it stays closed; listing the card again creates a new listing. Removing the last copy of a listed card closes its listing as "card no longer available". Removing one of several copies leaves it open.

**Offers:** on another collector's open listing, a collector can offer one copy of one of their own cards with a free copy. Under "Your offer", they search their own cards by name or number (at most 8 results at a time, each with its printing, grade and free copies), choose one to see its full card preview, and click **Make offer**. Each collector can have one pending offer per listing. Making an offer doesn't reserve the copy. The offer maker can withdraw a pending offer. The listing owner sees each pending offer's card, grade and the maker's username, nothing else from the maker's collection, and can decline it. A declined offer maker sees "<owner> declined your offer of …" on that listing, and only they see it. Closing a listing declines its pending offers with "the owner closed this listing". Removing the last copy of a card closes its listing, the offers made with it, and the offers on its listing as "card no longer available". "Your offers" on the Listings page shows each offer's status in words.

**Accepting an offer:** the listing owner can **Accept** a pending offer. That reserves one copy of each card, puts the listing in trade, and declines the listing's other pending offers with "the owner accepted another offer". The owner returns to the listing, which shows the In trade stamp and the accepted offer's card; the offer maker sees "Accepted: trade in progress" under Your offers. Reserved copies can't be removed, listed or offered, and the poster badges and card detail show how many copies are reserved and available. Reserved copies still count in the estimated collection value. Acceptance is refused with "This card is currently reserved in another trade" only when one of the two cards has no free copy left; the offer then stays pending, and both collectors see a note on it saying a card in the offer is reserved. A card with 2 copies and 1 reserved can still be traded or removed.

**Trades:** each accepted offer has a private trade page at `/trades/<pk>/` that only its two collectors can open; anyone else gets a "not found" page. Both collectors find it under **Active trades** at the top of Listings ("Offer accepted · Trade in progress", with the card each gives and gets, the other collector's username and **Open trade**), and the owner also finds it from the listing. The page shows both cards and grades, a status stamp in words (In progress or Cancelled), and a private message thread: plain text only, up to 1,000 characters a message, never logged. Nothing updates on its own: **Refresh trade** reloads the page and shows when it was last updated.

**Cancelling a trade:** while neither card has been marked sent or received, either collector can cancel on their own, with a reason of up to 500 characters. Cancelling releases both reserved copies without swapping any cards, posts the reason in the thread, and makes the thread read-only. The listing reopens with no pending offers (offers declined when the trade was accepted stay declined), and its owner sees a note with a link to the cancelled trade; the reason stays on the trade page. A copy freed this way can be offered, and an offer that was blocked by the reservation can now be accepted. Cancelled trades stay readable under **Trade history**.

**Sent, received and the swap:** the trade page has a **Sent and received** timeline, each step with its date or "Not yet".
- **Mark my card sent** opens a confirmation page warning that confirming permanently locks cancellation for both collectors. Only its Confirm button marks the card sent, and a sent mark can't be undone. From then on neither collector can cancel.
- **Confirm receipt** appears once the other card is marked sent. **Undo my receipt** takes back a mistaken confirmation, until both collectors have confirmed.
- **When the second receipt is confirmed,** the cards swap in one database transaction, exactly once, even on a retry or when both confirm at the same moment. Each collector loses one copy of the card they sent and gains one copy of the card they received, at its grade: an existing matching entry's quantity rises, or a new entry is created. An entry whose last copy was traded away is removed, and any other listing or pending offer that needed that copy closes as "card no longer available"; copies reserved in other active trades are kept. The trade's listing ends **Completed**, and its owner sees "Traded with <collector> on <date>" with a link to the trade.
- A completed trade stays under **Trade history** with its cards, grades and dates, even after the entries are gone, and its thread is read-only.

## Setup

You need [uv](https://docs.astral.sh/uv/). Python doesn't need to be on your PATH; uv provides it. Run every command from the repo root.

```
uv sync
copy .env.example .env      # Windows (use `cp` on macOS/Linux)
uv run python manage.py migrate
uv run python manage.py runserver
```

Open http://127.0.0.1:8000/ and choose **Sign up**. To use Django admin, create an account with `uv run python manage.py createsuperuser`.

`uv sync` installs the dependencies from `uv.lock`: Django, python-dotenv and Pillow (used to check uploaded photos), plus Ruff for development.

### Providers and demo mode

`CATALOG_PROVIDER` in `.env` chooses the card catalog:

- `demo` (the default in `.env.example`): a small fictional catalog with self-made mock card images. It needs no API key. Try searching for `OP99-001` or `Redbeard`.
- `tcgapi`: the TCG API Free plan (English printings only). It needs `TCGAPI_KEY`. If the key is missing, or still the placeholder, the search page shows a setup message. The app never falls back to demo data.

`VISION_PROVIDER` in `.env` chooses the card scanner used by **Scan a card**:

- `demo` (the default in `.env.example`): recognizes only the five self-made sample cards shown on the scan page. Scan one with its button, or save its image and upload it. Any other photo gets a "try a sample or use manual search" message. Demo scans always search the demo catalog, even when `CATALOG_PROVIDER=tcgapi`.
- `grok`: xAI Grok (`grok-4.3`). It needs `XAI_API_KEY`, and shows a setup message without it. The app never falls back to demo data.

`PRICING_PROVIDER` in `.env` chooses where price estimates come from:

- `demo` (the default in `.env.example`): demo cards get demo prices, always labelled "Demo price: sample data, not market value." Live cards keep their saved price and aren't refreshed.
- `tcgapi`: live cards are refreshed from TCG API's `market_price` (never `low_price`). It needs `TCGAPI_KEY`. TCG API Free has no graded prices, so its price is saved only as the Ungraded estimate. Demo cards still get demo prices.
- `failing`: a local stub that fails every price refresh, demo cards included, with no network call and no key. Use it to check what happens during an outage.

When a card is confirmed, the catalog's price is saved as its Ungraded estimate. The card detail page (`/collection/<pk>/`) refreshes an Ungraded price when it hasn't been checked successfully for 24 hours. A successful "no price" answer counts as a check. If a refresh fails, the last known price stays on screen with its original date, and that card waits 15 minutes before trying again. My Collection only ever shows saved prices.

To see a failed refresh in demo mode: set `PRICING_PROVIDER=failing` and restart the server. Saved prices aren't due for 24 hours after a check, so make them due first:

```
uv run python manage.py shell -c "from catalog.models import PriceEstimate; from django.utils import timezone; from datetime import timedelta; t = timezone.now() - timedelta(days=2); print(PriceEstimate.objects.update(last_success_at=t, last_attempt_at=t))"
```

This changes only your local database.

Scan photos must be JPEG, PNG or WebP, up to 5 MB. They are checked by their content, kept in memory only, and discarded after the scan. They are never saved to disk, the database or the logs. After a scan, the results page (`/collection/add/scan/results/`) lists every printing with the card number read, and you confirm the exact one.

The demo sample images are generated by `uv run python scripts/make_demo_scan_samples.py`. They are committed, and the demo scanner recognizes them by their exact bytes, so regenerate them only on purpose.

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

Tests use a file-backed SQLite database, `test_db.sqlite3` at the repo root, instead of an in-memory one, so the tests of overlapping trade actions (two acceptances competing for the last copy, and two final receipts at once) can open separate connections to the same database. Django creates and deletes it on each run, and it's git-ignored. The full suite takes a minute or two.

## Project documents

- [PRD](prd/one-piece-card-tracker.md): the product requirements and decisions
- [Implementation plan](plans/one-piece-card-tracker.md): the 12 phases and their checks
- [Provider research](docs/research/one-piece-api-options.md) and [live provider checks](docs/research/live-provider-checks.md)
- [Prototypes](prototypes/README.md): the approved Wanted Poster design for My Collection
- Verification notes, one per phase: [Phase 1](docs/verification/phase-01.md), [Phase 2](docs/verification/phase-02.md), [Phase 3](docs/verification/phase-03.md), [Phase 4](docs/verification/phase-04.md), [Phase 5](docs/verification/phase-05.md), [Phase 6](docs/verification/phase-06.md), [Phase 7](docs/verification/phase-07.md), [Phase 8](docs/verification/phase-08.md), [Phase 9](docs/verification/phase-09.md), [Phase 10](docs/verification/phase-10.md), [Phase 11](docs/verification/phase-11.md)
- [AI session log](PROMPTS.md)
- [CLAUDE.md](CLAUDE.md): project instructions

## Known limitations so far

- Password reset by email is out of scope. An admin can reset a password in Django admin.
- An entry's grade can't be edited in place. To record a graded card, remove one Ungraded copy and add it again at its grade.
- The live TCG API catalog and pricing clients haven't been checked against a real response yet. They are tested against mocked ones. Demo mode needs no key.
- Graded price estimates aren't available. TCG API Free has no graded prices, and paid sources are out of scope, so graded entries show "No graded estimate available".
- Each live price refresh uses one TCG API request (a search by card number), out of the Free plan's 100 a day.
- The Grok scanner client hasn't been run against the live service from the app yet. It is tested against mocked responses, and Phase 3 was verified in demo mode. A live check is pending, after a review of xAI's data retention terms.
- Scanning covers English printings only. A non-English card is read, but its exact printing may not be in the catalog, and the app says so.
- Live catalog images show a placeholder until image permissions are settled. Demo cards use self-made mock images.
- In demo mode every price is demo data, so the real collection value always reads "No estimate available" and the labelled demo estimate shows instead. A real total needs live TCG API prices.
- Lost shipments and disputes after a card is marked sent are out of scope. Once a card is marked sent the trade can't be cancelled, so a trade where the other collector never sends their card or never confirms receipt stays in progress, and both reserved copies stay reserved. The app has no way to resolve it.
- The trade page doesn't update on its own and has no unread badges. Use **Refresh trade** to see new messages and status changes.
- A pending offer doesn't reserve its copy, so the same copy can be offered on several listings at once. If it's the only free copy, only the first of those offers to be accepted gets it; the others stay pending with a reservation note.
- Signed-in collectors only: visitors who aren't signed in can't browse listings.

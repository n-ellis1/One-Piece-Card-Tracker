# One Piece Card Tracker

A Django web app where each collector keeps a private collection of exact One Piece Card Game printings and can trade one copy for one copy with other collectors.

**Status:** all 12 planned phases are complete, verified in the browser in demo mode. Sign-up, sign-in and sign-out work. Collectors can add a card by searching the catalog by name or card number, or by scanning a photo of the card. Either way they pick the exact printing and grade and confirm it before anything is saved, then see their cards in My Collection. Adding the same printing and grade again raises the quantity. Collectors can remove one or more copies of an entry from My Collection. A removal of more copies than are free is refused, and an entry disappears when its last copy is removed. To record a graded card, remove one Ungraded copy and add it again at its grade.

Each card has a private detail page with its printing, grade, quantity and price estimate, showing the price's source and date. Graded copies show "No graded estimate available" and never borrow the Ungraded price. My Collection shows saved prices and works when a pricing provider is down.

My Collection is a grid of Wanted Posters, one per entry, each with its own worn look that stays with the card wherever it moves in the grid. Above the grid:
- **The estimated collection value** covers the whole collection, for example "Estimated collection value: $47.50 based on 4 of 9 copies", with the price dates. Copies without a price for their exact printing and grade are left out. Demo prices are never counted in it; they get their own labelled "Demo estimate" line.
- **Search my collection** filters by name or card number.
- **Sort by** offers Newest added (the default), Oldest added, Price high to low, Price low to high, Name A–Z and Name Z–A. Unpriced cards go last in both price sorts, and changing the sort keeps the search.
- **Pages:** the grid shows 12 entries a page, after the search and sort are applied. The First, Previous, Next and Last links below the grid keep the search and sort, and a new search or sort starts on page 1. The estimated collection value always covers the whole collection, not just the page.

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

Open http://127.0.0.1:8000/ and choose **Sign up**, or load the demo data below and sign in as a demo collector. To use Django admin, create an account with `uv run python manage.py createsuperuser`.

### Demo data and demo accounts

With the demo settings from `.env.example`, load two demo collectors and their walkthrough data:

```
uv run python manage.py seed_demo
```

| Username | Password | Starting collection |
|---|---|---|
| `demo_ana` | `demo-collector-pass` | Captain Redbeard (Ungraded ×2 and PSA 10 ×1), Navigator Mira ×1 (no price), Swordsman Kaito ×3 |
| `demo_ben` | `demo-collector-pass` | Captain Redbeard (Parallel) ×1, Swordsman Kaito (Reprint) ×2, Shipwright Bram ×1 (no price) |

These logins are for demo data only. Every card is from the fictional demo catalog, and every price is a labelled demo price. The command also creates:

- **one open listing:** Ben's Swordsman Kaito (Reprint), with no offers yet, so you can make, accept and complete a trade from the start;
- **a separate accepted trade:** Ana's Captain Redbeard (Ungraded) for Ben's Captain Redbeard (Parallel), the same card number in two printings. Neither card is marked sent and the thread is empty, so it can still be cancelled. Ana's Redbeard shows 1 reserved and 1 available; Ben's Parallel is his only copy, so it shows 1 reserved.

Running `seed_demo` again changes nothing: it reports that the demo data already exists, so a walkthrough in progress, its messages and any password the demo collectors changed are kept. To start the walkthrough over:

```
uv run python manage.py seed_demo --reset
```

`--reset` deletes the demo collectors' collections, listings, offers, trades and messages, sets their password back to `demo-collector-pass`, and rebuilds the starting state. Their accounts stay. Card printings and prices other collectors share are kept, and other collectors' data is never touched. It all happens in one transaction, so if the rebuild fails, the previous demo data is left as it was.

The command refuses, and changes nothing, when:

- `DJANGO_DEBUG` is off, because the demo password is published here;
- `CATALOG_PROVIDER`, `VISION_PROVIDER` or `PRICING_PROVIDER` isn't `demo`;
- `demo_ana` or `demo_ben` belongs to an account the command didn't create (it marks its own accounts and only ever changes those);
- on `--reset`, a demo collector has any listing, offer or trade with a non-demo collector, including withdrawn or declined offers, because a reset would delete that shared history.

To try the access rules as a third collector, sign up a new account. If that account makes an offer on a demo listing or lists a card the demo collectors offer on, `--reset` will refuse until that history is gone; start from a fresh database (delete `db.sqlite3`, then `migrate` and `seed_demo`) instead.

`uv sync` installs the dependencies from `uv.lock`: Django, python-dotenv and Pillow (used to check uploaded photos), plus Ruff for development.

### Providers and demo mode

`CATALOG_PROVIDER` in `.env` chooses the card catalog:

- `demo` (the default in `.env.example`): a small fictional catalog with self-made mock card images. It needs no API key. Try searching for `OP99-001` or `Redbeard`.
- `tcgapi`: the TCG API Free plan (English printings only). It needs `TCGAPI_KEY`. If the key is missing, or still the placeholder, the search page shows a setup message. The app never falls back to demo data. Requests send `User-Agent: card-tracker/1.0`, because Cloudflare in front of TCG API blocks Python's default one ([LC-05](docs/research/live-provider-checks.md)). If TCG API rejects the key (HTTP 401) or refuses the request (HTTP 403), the page says so instead of "Try again later", and the server log records only the status, Cloudflare's error code and the ray ID.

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

### Live card thumbnails (optional, off by default)

Live cards show a placeholder and a **View on TCGplayer** link on search results, the confirm page, My Collection, View card details and the trading pages. To see each printing's own catalog image there instead, for example while grading:

1. Stop the server (Ctrl+C).
2. In `.env`, set `LIVE_CARD_THUMBNAILS=True` (add the line if it isn't there).
3. Start the server again: `uv run python manage.py runserver`.

To turn them off afterwards, set `LIVE_CARD_THUMBNAILS=False` (or delete the line) and restart the server. A settings change takes effect only after a restart.

- Any live printing with a usable `https` image URL from TCG API gets its own image, not just cards that were tested.
- My Collection and card details use the image URL saved with the card, so cards already in your collection show their artwork too. A card saved without an image URL keeps the placeholder and the link.
- The browser loads each image straight from its original host (TCGplayer's CDN today), whole and uncropped, so watermarks such as "SAMPLE" stay. The app never downloads or stores image files, so none can end up in Git.
- A printing with no usable image URL shows the placeholder and the link. If an image fails to load, the page swaps in the placeholder and the link.
- **Trading pages** show the saved artwork of each card they already display: browse listings, listing details, pending and accepted offers, the card you're about to offer, and active and completed trades. Text-only rows, such as the offer search results and the trade summaries, stay text. Opening these pages makes no catalog or pricing request.
- Demo cards keep their mock images.
- Display permission for these images is unconfirmed ([LC-06](docs/research/live-provider-checks.md)), so leave it off outside local review.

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

Tests ignore the providers, keys and thumbnail setting in your `.env`. Under `manage.py test`, the settings switch to demo providers with blank keys, so a `.env` in live mode can't send test images or searches to xAI or TCG API. Tests that need a live provider set it themselves and mock the network.

## Data relationships

A collection is built from three models: Django's `User` (the collector), `CardVariant` in `catalog/models.py` (one exact printing: card number, name, set, rarity and finish), and `CollectionEntry` in `collection/models.py`, which links the two.

- **One collector has many collection entries.** `CollectionEntry.owner` is a foreign key to the user (`related_name="collection_entries"`), so `user.collection_entries` lists every card in that collector's collection.
- **One card variant appears in many collectors' entries.** `CollectionEntry.variant` is a foreign key to `CardVariant` (also `related_name="collection_entries"`), so `variant.collection_entries` lists the entries of every collector who owns that printing.
- **Together, these make a many-to-many relationship between collectors and card variants, through `CollectionEntry`.** A collector can own many printings, and a printing can be owned by many collectors. No `ManyToManyField` is declared; `CollectionEntry` is the join model: instead of a plain link table, each row also stores the details of that collector's copies of that exact printing:
  - `quantity`: how many copies they own;
  - `grading_company` and `grade`: the grade, for example Ungraded, or PSA with grade 10;
  - `added_at`: when the entry was created.

A unique constraint allows one entry per owner, printing and grade, so adding the same printing at the same grade raises its quantity instead of creating a second row. The same printing at a different grade, such as Ungraded ×2 and PSA 10 ×1, gets its own entry. Deleting a collector deletes their entries (`CASCADE`); a card variant that is still in someone's collection can't be deleted (`PROTECT`).

## Project documents

- [PRD](prd/one-piece-card-tracker.md): the product requirements and decisions
- [Implementation plan](plans/one-piece-card-tracker.md): the 12 phases and their checks
- [Provider research](docs/research/one-piece-api-options.md) and [live provider checks](docs/research/live-provider-checks.md)
- [Prototypes](prototypes/README.md): the approved Wanted Poster design for My Collection
- Verification notes, one per phase: [Phase 1](docs/verification/phase-01.md), [Phase 2](docs/verification/phase-02.md), [Phase 3](docs/verification/phase-03.md), [Phase 4](docs/verification/phase-04.md), [Phase 5](docs/verification/phase-05.md), [Phase 6](docs/verification/phase-06.md), [Phase 7](docs/verification/phase-07.md), [Phase 8](docs/verification/phase-08.md), [Phase 9](docs/verification/phase-09.md), [Phase 10](docs/verification/phase-10.md), [Phase 11](docs/verification/phase-11.md), [Phase 12](docs/verification/phase-12.md), and after the final phase, [View on TCGplayer link](docs/verification/post-v1-tcgplayer-link.md) and [optional live thumbnails](docs/verification/post-v1-live-thumbnails.md), [the first live Grok scan](docs/verification/post-v1-live-grok-scan.md), [thumbnails on the trading pages](docs/verification/post-v1-trading-thumbnails.md) and [My Collection pagination](docs/verification/post-v1-collection-pagination.md)
- [AI session log](PROMPTS.md)
- [CLAUDE.md](CLAUDE.md): project instructions
- [Final project reflection](REFLECTION.md)

## Scope changes

Scope changes are recorded in the [PRD's change log](prd/one-piece-card-tracker.md#change-log). The last ones, from the final phase:

- `seed_demo` marks the accounts it creates and only ever changes those. A rerun keeps the walkthrough's progress; `--reset` rebuilds it. It runs only with `DEBUG` on and every provider set to `demo`.
- Live catalog images stay as placeholders in this version (see below).
- After the final phase: live search results and the confirm page have a **View on TCGplayer** link that opens the exact printing's product page in a new tab, so artwork can be compared there ([LC-06](docs/research/live-provider-checks.md)).
- After the final phase: an optional `LIVE_CARD_THUMBNAILS` setting, off by default, shows each live printing's own image on search results, the confirm page, My Collection and card details, with the placeholder and link as the fallback ([LC-07](docs/research/live-provider-checks.md), see [Live card thumbnails](#live-card-thumbnails-optional-off-by-default)). It was then extended to the cards on the trading pages (PRD story 94).
- After the final phase: My Collection is paged, 12 entries a page, after search and sort (PRD story 95).

## Known limitations

### Provider terms (checked 2026-12-07)

- **TCG API's Free plan is for non-commercial use only.** Its [pricing page](https://tcgapi.dev/pricing/) lists the Free plan as "Non-commercial use only" and says "Free, Hobby, and Starter plans are for personal and non-commercial use only." The [licensing page](https://tcgapi.dev/legal/licensing/) (updated 2026-12-02) counts a product as commercial when it "generates revenue in any form — directly (subscriptions, paid features) or indirectly (ads, sponsorships, driving sales for a store)". This app has none of those. The [terms](https://tcgapi.dev/legal/terms/) (updated 2026-11-10, §2) also require the account holder to be at least 18.
- **TCG API data must be deleted within 30 days of cancelling.** The [licensing page](https://tcgapi.dev/legal/licensing/), under "When you cancel", says to "Stop serving provider-sourced records to your users, and delete cached raw records (prices, history, catalog rows sourced from us) within 30 days", and that a value saved on a user's own record "counts as a cached record and is deleted with the rest". The app keeps provider-sourced card details on its `CardVariant` rows, separate from collections and trade history, so they could be removed; collection entries and trades would then lose their card names. Demo data isn't affected.
- **Live card images aren't shown by default.** The [licensing page](https://tcgapi.dev/legal/licensing/) says "we do not and cannot grant you rights to the artwork itself" and leaves displaying images to the developer to assess; none of TCG API's pages address hotlinking. Live catalog cards show a placeholder, and images are never stored. Demo cards use self-made mock images. Bandai's site says its card images "may not be reproduced without permission", and TCGplayer's own terms couldn't be read directly in LC-06, so embedded thumbnails wait until display permission is confirmed. Live search results and the confirm page link to TCGplayer instead. The optional `LIVE_CARD_THUMBNAILS` setting shows them for local review only; it is off by default.

### The app

- Password reset by email is out of scope. An admin can reset a password in Django admin.
- An entry's grade can't be edited in place. To record a graded card, remove one Ungraded copy and add it again at its grade.
- The live TCG API catalog and pricing were checked end to end once ([LC-05](docs/research/live-provider-checks.md), 2026-12-08). One real card (OP07-109, Monkey.D.Luffy (TR)) was searched, confirmed and saved with its TCG API price. Automated tests still use mocked responses, and demo mode needs no key.
- Graded price estimates aren't available. TCG API Free has no graded prices, and paid sources are out of scope, so graded entries show "No graded estimate available".
- Each live price refresh uses one TCG API request (a search by card number), out of the Free plan's 100 a day.
- The Grok scanner has had one live run through the app (LC-08, 2026-12-08): a clear photo of OP07-109 was read correctly and saved only after Confirm. Otherwise it's tested against mocked responses. xAI's developer FAQ says API requests, including photos, are kept for 30 days and not used for training without permission. Its binding terms couldn't be read, so check them before relying on live scanning (PRD open decision 3).
- Scanning covers English printings only. A non-English card is read, but its exact printing may not be in the catalog, and the app says so.
- In demo mode every price is demo data, so the real collection value always reads "No estimate available" and the labelled demo estimate shows instead. A real total needs live TCG API prices.
- Lost shipments and disputes after a card is marked sent are out of scope. Once a card is marked sent the trade can't be cancelled, so a trade where the other collector never sends their card or never confirms receipt stays in progress, and both reserved copies stay reserved. The app has no way to resolve it.
- The trade page doesn't update on its own and has no unread badges. Use **Refresh trade** to see new messages and status changes.
- A pending offer doesn't reserve its copy, so the same copy can be offered on several listings at once. If it's the only free copy, only the first of those offers to be accepted gets it; the others stay pending with a reservation note.
- Signed-in collectors only: visitors who aren't signed in can't browse listings.
- Trades and their messages aren't in Django admin, so messages stay private to the two collectors.

### Out of scope in this version (from the PRD)

- Japanese and other non-English printings, and any scanner other than Grok.
- Graded prices from paid sources, and collector-entered prices.
- Raw card condition (near mint, played), and editing an entry's grade in place.
- Trades of more than one copy per side, counteroffers, more than one open listing per entry, listing notes, and viewing another collector's collection.
- Real-time chat, automatic refresh, unread badges and message attachments.
- Storing card photos, importing the whole catalog, and scraping any website for card data or prices.

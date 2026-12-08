# Plan: One Piece Card Collection Tracker

> Source PRD: [prd/one-piece-card-tracker.md](../prd/one-piece-card-tracker.md), revised 2026-12-03 (91 user stories)

- **Status:** The 12-phase plan was approved by the user on 2026-12-03.
  - **Phase 1: complete** (2026-12-06). The user verified it in the browser. See [docs/verification/phase-01.md](../docs/verification/phase-01.md).
  - **Phase 2: complete** (2026-12-06). The user verified it in the browser. See [docs/verification/phase-02.md](../docs/verification/phase-02.md).
  - **Phase 3: complete** (2026-12-06). The user verified it in the browser in demo mode. The optional live Grok check is pending. See [docs/verification/phase-03.md](../docs/verification/phase-03.md).
  - **Phase 4: complete** (2026-12-06). The user verified it in the browser. See [docs/verification/phase-04.md](../docs/verification/phase-04.md).
  - **Phase 5: complete** (2026-12-06). The user verified it in the browser in demo mode. See [docs/verification/phase-05.md](../docs/verification/phase-05.md).
  - **Phase 6: complete** (2026-12-06). The user verified it in the browser in demo mode. See [docs/verification/phase-06.md](../docs/verification/phase-06.md).
  - **Phase 7: complete** (2026-12-06). The user verified it in the browser in demo mode. See [docs/verification/phase-07.md](../docs/verification/phase-07.md).
  - **Phase 8: complete** (2026-12-06). The user verified it in the browser in demo mode, after two rounds of changes they asked for. See [docs/verification/phase-08.md](../docs/verification/phase-08.md).
  - **Phase 9: complete** (2026-12-06). The user verified it in the browser in demo mode. See [docs/verification/phase-09.md](../docs/verification/phase-09.md).
  - **Phase 10: complete** (2026-12-06). The user verified it in the browser in demo mode, after three changes they asked for. See [docs/verification/phase-10.md](../docs/verification/phase-10.md).
  - **Phase 11: complete** (2026-12-07). The user verified it in the browser in demo mode. See [docs/verification/phase-11.md](../docs/verification/phase-11.md).
  - **Phase 12: complete** (2026-12-07). The user verified it in the browser in demo mode. See [docs/verification/phase-12.md](../docs/verification/phase-12.md).
  - **All 12 phases are complete.**
  - **After the final phase (2026-12-07): View on TCGplayer link (PRD story 92, LC-06).** A small follow-up outside the 12 phases. Live search results and the confirm page link to the exact printing's TCGplayer product page in a new tab. Placeholders stay. **Complete:** the user approved it in the browser. See [docs/verification/post-v1-tcgplayer-link.md](../docs/verification/post-v1-tcgplayer-link.md).
  - **After the final phase (2026-12-08): optional live thumbnails (PRD story 93, LC-07).** `LIVE_CARD_THUMBNAILS` in `.env`, off by default, shows each live printing's own catalog image on search results and the confirm page, and, after the user's first browser review, on My Collection and View card details from the saved image URL. The placeholder and View on TCGplayer link are the fallback. **Complete:** the user verified it in the browser in both modes. See [docs/verification/post-v1-live-thumbnails.md](../docs/verification/post-v1-live-thumbnails.md).
  - **After the final phase (2026-12-08): first live Grok scan through the app (LC-08).** No behaviour change. One live scan of the cropped Luffy photo read OP07-109 and saved 704647 only after Confirm, for a test account. **Complete:** the user's browser check passed. See [docs/verification/post-v1-live-grok-scan.md](../docs/verification/post-v1-live-grok-scan.md).
  - **After the final phase (2026-12-08): thumbnails on the trading pages (PRD story 94).** With `LIVE_CARD_THUMBNAILS` on, each card the trading pages already show gets its saved artwork, with the same fallback. Tests now also ignore `.env`'s providers and keys. **Complete:** the user verified one trade in the browser, from listing to completion, with thumbnails on and off. See [docs/verification/post-v1-trading-thumbnails.md](../docs/verification/post-v1-trading-thumbnails.md).
  - **After the final phase (2026-12-08): My Collection pagination (PRD story 95).** 12 entries a page, after search and sort. Page links keep both, a new search or sort starts on page 1, and the totals still cover the whole collection. **Complete:** the user's browser check passed. See [docs/verification/post-v1-collection-pagination.md](../docs/verification/post-v1-collection-pagination.md).
- **Verification notes** go in `docs/verification/phase-NN.md`, one file per phase (agreed 2026-12-06).
- **TDD pauses (user request, 2026-12-06):** from Phase 2 on, stop after each failing TDD test so the user can review it before the fix is written.
- **Final revision before the planning commit (2026-12-03):**
  - **Phase 5:** TCG API Free's `market_price` is saved only as an Ungraded estimate.
  - **Phase 7:** a listing now closes when its owner removes the last copy.
  - **Phase 8:** that rule extends to pending offers.
  - **Phase 10:** dropped a browser step that reservations make impossible.
  - The phase order and Phase 1 scope are unchanged.
- **Workflow (CLAUDE.md):**
  - Work one phase at a time with `/implement`, using `/tdd` where it fits.
  - At the end of each phase, run the checks below, verify the phase in the browser, record the results in the verification notes, and update this plan.
  - Each completed phase gets one commit, pushed before the next phase starts, and only after the user's go-ahead.
- **Checks run at the end of every phase**, from the repo root:

  ```
  uv run python manage.py check
  uv run python manage.py makemigrations --check --dry-run
  uv run python manage.py test
  uv run ruff check .
  uv run ruff format --check .
  ```

- **Demo mode** is how every workflow is checked in the browser, so no phase needs API keys. Real provider clients are built alongside the demo ones, and automated tests mock their external calls. Live provider checks are optional, done by hand and recorded in `docs/research/live-provider-checks.md`, kept separate from the automated tests.

## Architectural decisions

Durable decisions that apply across all phases:

- **Owning apps:**
  - `accounts`: sign-up, plus Django's built-in sign-in and sign-out.
  - `catalog`: `CardVariant`, `PriceEstimate`, and the vision, catalog and pricing provider interfaces, each with a demo and a real implementation.
  - `collection`: `CollectionEntry`, plus the add (search and scan), confirm, remove and card detail flows.
  - `trading`: `Listing`, `Offer`, `Trade`, `TradeMessage`.
- **Models and relationships:**
  - **`CardVariant`** is the local copy of one exact printing. It holds the provider ID and `tcgplayer_id`; the full name with its suffix; the card number, set, rarity, finish and image URL; a demo flag; and the provider's timestamps. Provider-sourced fields stay separable.
  - **`CollectionEntry`** has an FK to its owner (a user) and an FK to its `CardVariant`, plus a grade, a quantity and the date it was added.
    - **The grade** is the grading company plus the grade value. The companies are Ungraded, PSA, BGS, CGC and Other. Ungraded is an explicit value with no grade. The other companies take a grade from 1 to 10 in half-point steps.
    - **Database rules:** one entry per owner, variant and grade, including Ungraded, and quantity can't go below 0.
  - **`PriceEstimate`** has one row per variant and grade. It holds the price; its source; its as-of date; the last successful check; the last attempt, which drives the cooldown; and a demo flag.
  - **`Listing`, `Offer` and `Trade`** each keep their own FK to the `CardVariant`, the grade, and an FK to the user, so history survives when an entry is deleted. Each also keeps a nullable link to the entry.
    - A `Trade` belongs to one accepted `Offer` on one `Listing`. It records each participant's sent and received timestamps, its status, and who cancelled and why.
    - A `TradeMessage` belongs to a `Trade` and has an author and text of up to 1,000 characters.
  - **Statuses:**
    - `Listing`: open, in trade, closed, completed
    - `Offer`: pending, accepted, declined, withdrawn, closed
    - `Trade`: accepted, completed, cancelled
  - **Reservations are calculated, never stored.** An entry's free copies are its quantity minus its accepted trades that aren't completed or cancelled.
- **URLs** use integer pks and app namespaces:
  - `/accounts/signup/`, `/accounts/login/`, `/accounts/logout/`
  - `/collection/`, `/collection/<pk>/`
  - `/collection/add/search/`, `/collection/add/scan/`, `/collection/add/scan/results/` (added in Phase 3), `/collection/add/confirm/`
  - `/collection/<pk>/remove/` (added in Phase 4, POST only)
  - `/listings/`, `/listings/<pk>/`
  - `/listings/new/` and `/listings/<pk>/close/` (added in Phase 7, POST only)
  - `/listings/<pk>/offer/`, `/listings/offers/<pk>/withdraw/` and `/listings/offers/<pk>/decline/` (added in Phase 8, POST only)
  - `/listings/offers/<pk>/accept/` (added in Phase 9, POST only)
  - `/trades/<pk>/`, plus `/trades/<pk>/message/` and `/trades/<pk>/cancel/` (added in Phase 10, POST only)
  - `/trades/<pk>/sent/` (added in Phase 11: GET shows the confirmation page, POST marks the card sent), `/trades/<pk>/received/` and `/trades/<pk>/received/undo/` (added in Phase 11, POST only)
  - Every state change is a POST with CSRF protection.
- **Auth and authorization:**
  - Every page except sign-up and sign-in requires sign-in.
  - **Role checks:**
    - owner, for entries, listing actions, accepting and declining
    - offer maker, to withdraw
    - participant, for anything on a trade
  - Other collectors see only usernames.
- **Concurrency:**
  - SQLite runs with `"transaction_mode": "IMMEDIATE"` and a 20-second `timeout`.
  - The free-copy check and the change it allows happen in one atomic block.
  - Every status change is a conditional update from the expected status. If no row changed, the request stops with a message.
- **Providers:**
  - `.env` selects the provider for each role, and `.env.example` sets demo as the default.
  - A real provider whose key is missing shows a setup message.
  - Grok is the only real vision provider in v1. TCG API Free provides the catalog and ungraded prices.
- **Demo catalog:** fictional cards with self-made mock images and no real artwork. It includes a regular and parallel pair that shares the fictional card number **OP99-001**: "Captain Redbeard" and "Captain Redbeard (Parallel)". The number follows the real code format so that scan code extraction is exercised. **The user confirmed OP99-001 on 2026-12-03.** Demo data stays separate from the live catalog:
  - demo variants carry the demo flag
  - demo providers serve only demo data
  - live provider results never come from or mix with the demo catalog

  The real OP07-109 results stay in the live provider notes only.
- **Images:** tiles, candidates and card detail show a placeholder wherever a live catalog image can't be displayed. Images are never stored locally. Since LC-06, live candidates and the confirm page also link to the TCGplayer product page (story 92). Since LC-07, `LIVE_CARD_THUMBNAILS=True` (off by default) shows the printing's own image on live candidates, the confirm page, My Collection tiles and card detail instead, with the placeholder and link as the fallback (story 93), and on the trading pages' cards (story 94).

---

## Phase 1: Project skeleton, accounts and the signed-in shell

**User stories:** 1, 2, 5. Story 3 starts here and is finished in Phase 2.

**Depends on:** nothing.

### What to build

A Django project set up with uv and Ruff, with SQLite configured for `IMMEDIATE` transactions. The `accounts` app has an open sign-up page and Django's built-in sign-in and sign-out. A base layout uses the Wanted Poster palette: no official logos, statuses written in words, and text that passes contrast checks. `/collection/` shows an empty My Collection page that requires sign-in. The README gets setup commands, and `.env.example` gets placeholders.

**Status: complete (2026-12-06).** Built with Django 6.1.4. New collectors are signed in automatically after sign-up and sent to My Collection (the user's decision). Results are in [docs/verification/phase-01.md](../docs/verification/phase-01.md).

### Automated checks

- [x] Sign-up creates a user and rejects invalid input, such as a duplicate username or mismatched passwords.
- [x] Anonymous requests to `/collection/` redirect to sign-in.
- [x] Sign-in and sign-out work, and a signed-in user reaches `/collection/`.

### Browser verification

- [x] Sign up a new user, sign out, and sign back in.
- [x] Open `/collection/` while signed out, and check that it redirects to sign-in.
- [x] Check that the empty My Collection page uses the base palette and is readable.

---

## Phase 2: Manual search → confirm → saved entry (demo catalog)

**User stories:** 3, 12 (how candidates are displayed), 19–24, 33, 53, 86, 91.

**Depends on:** Phase 1.

### What to build

The catalog provider interface, with a demo catalog of fictional cards and self-made mock images, and the real TCG API client. Manual search by name or number shows candidates with the full name and suffix, set, rarity, finish, and the image or a placeholder. Selecting a candidate opens the confirm step. It shows the grade picker (Ungraded, or PSA, BGS, CGC or Other with a grade from 1 to 10 in half steps) and whether you already own that printing and grade, with the quantity it will become.

Confirm saves the `CardVariant` locally and creates the entry or raises its quantity. Cancel and Back change nothing. A card with no price can still be saved. My Collection lists the signed-in user's entries in a simple form, without poster styling yet. Selecting a real provider without its key shows a setup message.

**Open decision applied:** the grading companies and half grades use the approved default list (PSA, BGS, CGC, Other, grades 1–10 in half steps), kept in one place so it is easy to change. Revisit only if the list needs to change.

**Status: complete (2026-12-06).** Results are in [docs/verification/phase-02.md](../docs/verification/phase-02.md).

- **Selection token:** the chosen search result reaches the confirm step in a signed token, so selecting writes nothing and costs no second provider request. At the user's request it is tied to the signed-in collector and expires after 10 minutes. An expired or invalid token returns to search with a message and writes nothing.
- **Ungraded** is stored as `UNGRADED` with an empty grade, never NULL. The database enforces one entry per owner, printing and grade; a grade that matches the company; and a quantity of at least 0.
- **Still unverified:** the live TCG API response format. The client reads rows from the response's `data` key and has been tested only against a mocked response. The optional live check wasn't run.

### Automated checks

- [x] There is only one entry per owner, variant and grade, including Ungraded. A database constraint enforces this.
- [x] Adding an existing printing and grade raises its quantity. A different grade creates a new entry.
- [x] Only Confirm writes to the database. Cancel and Back write nothing.
- [x] Grade validation: Ungraded has no grade, every other company requires a grade from 1 to 10 in half steps, and other values are rejected.
- [x] Owner scoping: one user can't see or confirm into another user's entries.
- [x] Saving works with no price.
- [x] Selecting a real provider without its key shows the setup message.
- [x] The TCG API catalog client maps a mocked response, including the name suffixes and null prices. No real HTTP call is made.

### Browser verification

- [x] In demo mode, search for **OP99-001**. Check that both "Captain Redbeard" and "Captain Redbeard (Parallel)" appear, each with its set, rarity and finish, and the mock image or a placeholder.
- [x] Select the regular printing, then Cancel. Check that My Collection hasn't changed.
- [x] Confirm it as Ungraded. Add it again and check that its quantity goes to 2.
- [x] Add the same printing as PSA 10. Check that it appears as a separate entry.
- [x] Add the parallel. Check that it appears as its own entry.
- [x] Search by name as well as by number.
- [x] Sign in as a second user and check that the first user's entries aren't visible.
- [x] Set a real catalog provider with no key and check the setup message.
- [ ] **Optional live check**, recorded in the live provider notes: one TCG API search through the real client. **Not run.** The live response format stays unverified.

---

## Phase 3: Scan Card (demo vision, then Grok)

**User stories:** 6–11, 13–18, 87, 88, and 89 for demo scan results.

**Depends on:** Phase 2, because the scan reuses its candidate list and confirm step.

### What to build

The vision provider interface, with a demo provider that recognizes the bundled mock sample images and the real Grok `grok-4.3` client. The client makes stateless calls (`store: false`) and asks for structured output.

**On the Scan Card page:**

- Uploads must be a supported image type, checked by actual content, up to 5 MB. Photos are processed in memory and then discarded.
- The page shows a progress state while the scan runs, and offers the samples to scan.
- Card codes are pulled from the reading:
  - one code is searched
  - more than one asks the collector which to search
  - none, or an unreadable card, sends the collector to manual search
- Scan hints never filter candidates.
- Non-English readings show the English-only message and offer manual search.
- An image outside the demo set suggests the samples or manual search.
- Demo scan results are labelled.

**Status: complete (2026-12-06), verified in demo mode.** Results are in [docs/verification/phase-03.md](../docs/verification/phase-03.md).

- **Formats:** JPEG, PNG and WebP, because WebP worked in the live photo test (LC-04). **Pillow** (new dependency) decodes each upload in full, so a truncated image with a valid signature is refused. The size is checked before decoding.
- **In memory only:** `catalog.uploads.InMemoryOnlyUploadHandler` is the only upload handler, so no upload becomes a temporary file.
- **New URL:** `/collection/add/scan/results/` shows a scan's candidates or the choice between codes. It reads a signed scan token tied to the collector that expires after 10 minutes and never holds the photo.
- **Demo scans always search the demo catalog,** even when the live catalog is configured (user request). Non-English scans label their candidates as English printings (user request).
- **Still unverified:** the live Grok request. The client has only been tested against mocked responses, and the optional live check wasn't run.

### Automated checks

- [x] Code extraction from the reading:
  - [x] "OP05-119 R2" gives OP05-119.
  - [x] Two codes leads to the choice step.
  - [x] No code leads to manual search.
- [x] Rarity, colour and parallel hints never remove a candidate.
- [x] Upload validation:
  - [x] A file that isn't an image is rejected.
  - [x] A file over 5 MB is rejected.
  - [x] A file with the wrong extension is identified by its content.
- [x] Nothing from the photo is written to disk, the database or the logs.
- [x] A non-English reading shows the English-only message.
- [x] An unknown image in demo mode shows the "try a sample or use manual search" message.
- [x] Demo scan results carry the demo label.
- [x] The Grok client maps a mocked structured response. No real HTTP call is made.

### Browser verification

- [x] Scan the regular OP99-001 sample. Check that both printings appear, then confirm the regular one.
- [x] Scan the multi-code sample and choose a code. Scan the no-code sample and check that it goes to manual search. Scan the non-English sample and check the English-only message.
- [x] Upload an image that isn't in the demo set, then a file that isn't an image, then one over 5 MB. Check each message.
- [x] Check that the progress state shows while a scan runs.
- [ ] **Revisit before the optional live Grok check:** xAI's retention and training terms (PRD open decision 3). Record any live scan in the live provider notes. **Pending:** no live Grok check was run, because Phase 3 was verified in demo mode.

---

## Phase 4: Remove copies and the grading swap

**User stories:** 25–28.

**Depends on:** Phase 2.

### What to build

The shared free-copy helper. With no trades yet, free copies equal the quantity. The owner can remove copies from an entry. A removal above the free copies is refused, and an entry is deleted when its quantity reaches 0. Grading a card uses the existing flows: remove one ungraded copy, then add one graded copy.

**Status: complete (2026-12-06).** Results are in [docs/verification/phase-04.md](../docs/verification/phase-04.md).

- **Shared helper:** `collection.availability.free_copies(entry)` returns the quantity for now. Phase 9 subtracts reservations in this one function, and Phases 7 to 9 reuse it.
- **Removal:** `collection.services.remove_copies()` runs the owner-scoped lookup, the free-copy check, a conditional decrement and the deletion at 0 in one transaction.
- **New URL:** `/collection/<pk>/remove/`, POST only. Another collector's entry, or a missing one, is a 404.
- **The Remove box has no browser-side maximum,** so the server's free-copy check, and its message, is the only limit once reservations exist.

### Automated checks

- [x] Free copies equal the quantity when there are no trades.
- [x] A removal above the free copies is refused, and nothing changes.
- [x] An entry is deleted when its quantity reaches 0.
- [x] Only the owner can remove copies.

### Browser verification

- [x] Remove one of two copies, then the last one. Check that the entry disappears.
- [x] Try to remove more copies than you own. Check that it's refused with a clear message.
- [ ] Grade a card: remove one ungraded copy, add it as PSA 10, and check that both entries are correct. **Optional in the steps given to the user and not reported separately.** It uses only the remove and add flows, which were both verified.

---

## Phase 5: Prices and card detail

**User stories:** 31, 32, 40, 47–53, and 89 for demo prices.

**Depends on:** Phase 2.

### What to build

The pricing provider interface, with a demo pricing provider and TCG API pricing. TCG API pricing reuses the search row's `market_price` and `market_price_as_of`, and never uses `low_price`. **TCG API Free's `market_price` is saved only as the variant's Ungraded `PriceEstimate`**, even when the collector is adding a graded copy, because the Free plan has no graded prices. A graded entry uses only an estimate for its exact grade. Without one, it shows "No graded estimate available" and never borrows the Ungraded price.

The card detail page at `/collection/<pk>/` shows the full printing, the grade, and the price with its source and date ("Pricing data via TCG API, as of …"). If there is no price, it shows "No price estimate available". A graded entry with no estimate for its grade shows "No graded estimate available". On view, the page refreshes a price that is missing or more than 24 hours old. When a refresh fails, the page keeps showing the last price with its original date, and that variant and grade waits 15 minutes before trying again. Demo prices are labelled permanently. Saved data stays browsable when a provider fails.

**Status: complete (2026-12-06), verified in demo mode.** Results are in [docs/verification/phase-05.md](../docs/verification/phase-05.md).

- **"Missing" means no successful check in 24 hours (user, 2026-12-06).** A successful "no price" answer counts as a check, so reopening an unpriced card uses no extra requests. A failed request records only the attempt and waits 15 minutes; the last price, its date and the last successful check are kept.
- **Refreshes happen only on Ungraded card detail.** Graded entries never call a provider. My Collection reads saved prices only and never calls a provider.
- **New setting `PRICING_PROVIDER`:** `demo` (default), `tcgapi` or `failing`. Demo cards always use demo pricing, except with `failing`, a local stub that fails every refresh with no network call and no key (user request, for the outage browser check). Live cards never fall back to demo prices.
- **Still unverified:** live TCG API pricing. It has been tested only against mocked responses.

### Automated checks

- [x] Only `market_price` is used. A null `market_price` shows "No price estimate available" and never falls back to `low_price`.
- [x] Confirming a graded copy saves TCG API Free's `market_price` only as the variant's Ungraded estimate. No graded `PriceEstimate` is created from it.
- [x] A graded entry with no exact-grade estimate shows "No graded estimate available" and never shows the Ungraded price, even when the variant has one.
- [x] A refresh happens when the price is missing or more than 24 hours old, and not otherwise.
- [x] A failed refresh keeps the old price and its date and records the attempt. No new call is made within 15 minutes, and a retry is allowed after that.
- [x] HTTP 429 and other provider errors still render the page.
- [x] Demo prices stay labelled as demo.
- [x] Every provider call is mocked.

### Browser verification

- [x] Open card detail for a priced demo card and check the price, source and date.
- [x] Open an unpriced card and check for "No price estimate available".
- [x] Add a priced demo printing as PSA 10. Check that the PSA 10 entry shows "No graded estimate available", while an Ungraded entry of the same printing shows the price.
- [x] Switch the pricing provider to a failing stub. Check that card detail and My Collection still load with the last known prices and their dates. Done with `PRICING_PROVIDER=failing` on demo cards.
- [ ] **Revisit before relying on live TCG API data:** the non-commercial confirmation and TCG API's cancellation and retention questions (PRD open decision 3). **Pending:** Phase 5 was verified in demo mode, and no live TCG API check was run.

---

## Phase 6: Wanted Poster My Collection and the partial total

**User stories:** 29, 30, 34–39, 41, 42, 44–46.

**Depends on:** Phases 4 and 5.

### What to build

My Collection becomes the approved Wanted Poster grid. Each tile shows the name and suffix, number, set, printing, grade, quantity, reserved and available badges, the price or "No price estimate available", and the artwork placeholder. Each tile's wear is seeded from its entry, so it stays the same across search and sort, and it stays subtle behind the text in an aligned grid.

**Controls above the grid:**

- **Search my collection:** filters by name or number.
- **Sort by:** Newest added (default), Oldest added, Price high to low, Price low to high, Name A–Z, Name Z–A. Entries without estimates sort last in both price sorts.
- Search and sort work together.

**The partial total:**

- It reads "Estimated collection value: $X based on N of M copies", with the price date range.
- It shows "No estimate available" when no copy has a usable price.
- Demo prices never count toward a real total, and a demo total is labelled.

**Status: complete (2026-12-06), verified in demo mode.** Results are in [docs/verification/phase-06.md](../docs/verification/phase-06.md).

- **The total covers the whole collection (user, 2026-12-06).** Search and sort never change it. It shows one price date when every price shares it, and a range when they differ.
- **Demo prices get their own labelled line,** "Demo estimate (sample data, not market value)", and never count in the real total.
- **Search and sort** use one GET form (`?q=…&sort=…`) on the server, with no JavaScript. Price-sort ties, unpriced entries included, break by name A–Z (user). An unknown sort falls back to Newest added.
- **Wear** is generated in `collection/wear.py`, a port of the prototype's generator, seeded from the entry's pk. The poster text is ink only, because red-dark fails contrast on the darkest paper.
- **New modules:** `collection/browse.py` (search and sort), `collection/totals.py` (the partial total) and `collection/wear.py`. There are no new models or URLs.

### Automated checks

- [x] The total multiplies each copy by its exact grade's estimate, leaves out copies with no estimate, and counts the copies it covers correctly.
- [x] The total shows the correct date range, and shows "No estimate available" when no copy has a usable price.
- [x] Demo prices are never mixed into a real total, and a demo total carries its label.
- [x] Each sort option returns the right order, with unpriced entries last in both price sorts.
- [x] Search filters by name and by number, and works together with sort.
- [x] A tile's wear seed stays the same across requests, searches and sorts.

### Browser verification

- [x] **UI recheck carried over from the prototype:** price high to low and low to high, with unpriced entries last in both. Search by name and by number, then change the sort.
- [x] Check that each poster's wear doesn't change when you search or sort.
- [x] Check that names, printings, grades, quantities and prices are readable, and the grid stays aligned with real data and graded entries.
- [x] Check the total's wording, coverage count and date range. Check "No estimate available" with an unpriced collection, and the demo total label. **In demo mode, every price is demo data, so the real line showed "No estimate available" next to the labelled demo total.** A real total with live prices was checked only in tests and in Claude's headless render.

---

## Phase 7: Listings

**User stories:** 54–59, and 69 for open listings (closing when the owner removes the last copy). Story 4 starts here and is finished in Phase 8.

**Depends on:** Phase 6.

### What to build

The `trading` app's `Listing` model. An owner can list any entry with a free copy, including their only copy. Each entry can have at most one open listing. `/listings/` lets any signed-in collector browse and search open listings by name or number, showing the printing, the grade and the owner's username. `/listings/<pk>/` shows only the listed card. The owner can close an open listing, and a closed listing stays closed. When the owner removes the last copy of a listed entry, its open listing closes as "card no longer available". Removing a copy while others remain leaves the listing open.

**Status: complete (2026-12-06), verified in demo mode.** Results are in [docs/verification/phase-07.md](../docs/verification/phase-07.md).

- **One listing per entry covers "in trade" too** (user approved): a database constraint allows one open or in-trade listing per entry, so a listing can reopen after a cancelled trade (Phase 10) without a duplicate.
- **Services in `trading/services.py`:** `create_listing()` looks the entry up by pk and owner and runs the free-copy check and the insert in one transaction. `close_listing()` is a conditional update from open. `close_listings_for_lost_entry()` is called by `remove_copies()` in its transaction, before the entry is deleted at 0.
- **A closed listing stays closed** (user). Listing the card again creates a new listing.
- **New URLs:** `/listings/new/` and `/listings/<pk>/close/`, POST only. A listing that isn't open is a 404 for everyone but its owner.
- **The List for trade control** on the tile and card detail links to the entry's active listing if there is one, shows the button if there's a free copy, and otherwise shows nothing (user).
- **"Your listings"** on `/listings/` shows the collector's own listings with their status in words.

### Automated checks

- [x] A listing needs a free copy, and an entry can't have a second open listing.
- [x] Only the owner can create or close a listing.
- [x] Closing a listing goes from open to closed, through a conditional update.
- [x] A closed listing never reopens by itself.
- [x] Removing the last copy of a listed entry closes its open listing as "card no longer available". Removing one of several copies leaves the listing open.
- [x] Browse and detail require sign-in, and show only the listed card and the owner's username.
- [x] Listing search works by name and by number.

### Browser verification

- [x] As user A, list your only copy of a card. Try to list the same entry again and check that it's refused.
- [x] As user B, browse and search listings. Check that only the card, its grade and A's username are shown.
- [x] As A, close the listing. Check that it no longer appears in the listings, and that nothing can reopen it.
- [x] As A, list an entry with 2 copies and remove one. Check that the listing stays open. Remove the last copy, and check that the listing closes as "card no longer available" and disappears from the listings.

---

## Phase 8: Offers: make, withdraw, decline, and closing on last-copy removal

**User stories:** 4, 60–64, 65 (decline), and 69 for pending offers (closing when the last copy is removed).

**Depends on:** Phase 7.

### What to build

The `Offer` model. A collector can offer one of their own entries that has a free copy on someone else's listing, with one pending offer per collector per listing. Offering on your own listing is blocked. The offer maker can withdraw a pending offer. The listing owner sees only the offered card, its grade and the offer maker's username, and can decline. Closing a listing declines its pending offers with "the owner closed this listing". Phase 7's last-copy rule now also covers pending offers. When a collector removes their last copy of an entry, the pending offers that depend on it close as "card no longer available", and its open listing closes as before.

**Status: complete (2026-12-06), verified in demo mode.** Results are in [docs/verification/phase-08.md](../docs/verification/phase-08.md).

- **Pending offers reserve nothing** (user). Copies are reserved only on acceptance (Phase 9).
- **The last copy closes offers in both directions** (user): the collector's own pending offers made with the card, and other collectors' pending offers on its listing, all as "card no longer available". The removal message counts only the collector's own offers.
- **Services in `trading/services.py`:** `make_offer()` (maker-scoped entry lookup and open-listing check in the same transaction as the insert), `withdraw_offer()` and `decline_offer()` (role-scoped, conditional updates from pending), and `close_for_lost_entry()`, which replaces `close_listings_for_lost_entry()`. `close_listing()` declines pending offers in its transaction.
- **Database rule:** one pending offer per maker per listing.
- **New URLs:** `/listings/<pk>/offer/`, `/listings/offers/<pk>/withdraw/` and `/listings/offers/<pk>/decline/`, POST only.
- **Changes the user asked for after browser checks:** the offer maker sees "<owner> declined your offer of …" on the listing page (visible only to them); offers are shown in the owner's Pending offers card layout; and the Make offer dropdown became a server-side search of the collector's own cards with a free copy (at most 8 results, with a refine message), where choosing a result shows the full card preview and only Make offer submits.
- **"Your offers"** on `/listings/` shows each of the collector's offers with its status in words, and "Your listings" shows pending-offer counts.

### Automated checks

- [x] An offer needs a free copy.
- [x] Offering on your own listing is blocked.
- [x] A second pending offer on the same listing is blocked.
- [x] Withdraw is allowed only for the offer maker. Decline is allowed only for the listing owner.
- [x] Each status change uses a conditional update from pending.
- [x] Closing a listing declines its pending offers with the right note.
- [x] Removing the last copy closes the pending offers that depend on it as "card no longer available". Removing one of several copies leaves them pending.
- [x] The Phase 7 listing rule still holds when the same entry is both listed and offered: removing its last copy closes both the listing and the offers.
- [x] The owner's view of an offer shows only the offered card, its grade and the offer maker's username.

### Browser verification

- [x] As B, make an offer on A's listing. Try a second offer on that listing, and an offer on one of B's own listings, and check that both are blocked.
- [x] As B, withdraw the offer and make a new one. As A, decline it.
- [x] As A, close a listing that has a pending offer. As B, check for the "owner closed this listing" note.
- [x] As B, list a card and also offer it on A's listing, then remove your last copy. Check that the offer shows "card no longer available" to both of you, and that B's own listing has closed too.
- [x] **Added after the user's review:** the decline note shows only to the offer maker; the card preview; the offer search, with its result limit and two grades of the same card.

---

## Phase 9: Accept the offer → reservations

**User stories:** 65 (accept), 66–68, plus 26 and 43 once reservations exist.

**Depends on:** Phase 8.

### What to build

Acceptance creates a `Trade` in one `IMMEDIATE` transaction. It rechecks free copies for both entries, then accepts the offer through a conditional update, moves the listing to in trade, and declines competing offers with "the owner accepted another offer". Acceptance is refused with "this card is currently reserved in another trade" only when either entry has zero free copies. The free-copy helper now subtracts accepted trades that aren't completed or cancelled, so removals respect reservations. The tile badges show reserved and available counts, and the total still counts reserved copies.

This phase also sets up the overlapping-request tests. They use a file-backed SQLite test database and separate connections, one per thread.

**Status: complete (2026-12-06), verified in demo mode.** Results are in [docs/verification/phase-09.md](../docs/verification/phase-09.md).

- **`Trade` model** (migration `trading/0003_trade`): its accepted offer and listing, and each side's collector, `CardVariant`, grade and nullable entry link. Status accepted, completed or cancelled (Phase 9 uses accepted). At most one accepted trade per listing.
- **`free_copies()`** subtracts the accepted trades that use the entry on either side. Pending offers still reserve nothing.
- **`accept_offer()`** in `trading/services.py`: one transaction, owner-scoped. It refuses before any write when the offer isn't pending, the listing isn't open, or either entry has zero free copies ("This card is currently reserved in another trade: <card>. The offer stays pending."). Then conditional updates accept the offer and move the listing to in trade, competing offers are declined, and the `Trade` is created. `remove_copies()`'s conditional update leaves reserved copies in place.
- **After accepting, the owner returns to the listing** (user decision A): the In trade stamp and an Accepted offer card.
- **A pending offer blocked by a reservation** (user decision B): both sides see a note that doesn't say which card or trade, Accept stays visible, and a refused acceptance leaves the offer pending.
- **Test database:** the whole suite uses a git-ignored file, `test_db.sqlite3` (user approved). The overlapping-acceptance test uses two different listings whose offers compete for the same last copy (user). It passed on its first run, and fails 3 of 3 times under SQLite's default `DEFERRED` mode, so it does exercise the `IMMEDIATE` lock.
- **New URL:** `/listings/offers/<pk>/accept/`, POST only.

### Automated checks

- [x] Acceptance is refused when the listed entry has zero free copies, and when the offered entry has zero free copies.
- [x] An entry with 2 copies and 1 reserved can still be accepted.
- [x] Accepting an offer that is already accepted or declined is refused through the conditional update.
- [x] Competing offers are declined with the right note.
- [x] An offer whose copy is reserved elsewhere stays pending, and can be accepted once that other trade is gone. **The "once that other trade is gone" half** is shown with a second copy freeing the entry, since trades can't end until Phases 10 and 11. Phase 10's cancellation tests should cover it directly.
- [x] A removal that would use a reserved copy is refused.
- [x] The total still counts reserved copies.
- [x] **Overlapping acceptances:** two threads on separate database connections compete for the last free copy. Exactly one succeeds, the other is refused with the reserved message, and the data stays consistent.

### Browser verification

- [x] As A, accept B's offer. Check that the tile shows the copy as reserved, and that a competing offer from C is declined with "the owner accepted another offer".
- [x] Try to remove the reserved copy and check that it's refused.
- [x] Set up an offered entry with no free copy and try to accept it. Check for the reserved message. Then repeat with an entry that has 2 copies and 1 reserved, and check that acceptance succeeds.
- [x] Check that the collection total still counts the reserved copy.

---

## Phase 10: Trade Detail: access, messages, Refresh and cancellation

**User stories:** 70, 71 (cards, grades and status), 76–81.

**Depends on:** Phase 9.

### What to build

`/trades/<pk>/` is visible only to the two participants. It shows both cards and grades and the trade status as a stamp-style badge written in words. It has a message form for text up to 1,000 characters and a Refresh trade button, with no auto-refresh and no unread badges.

Either participant can cancel with a reason. Cancelling releases both reservations, posts the reason in the thread and makes the thread read-only. The listing reopens with no pending offers if the owner still has a free copy. Message contents never appear in logs. In this phase, cancellation is always allowed. Phase 11 adds the lock once a card is marked sent.

**Status: complete (2026-12-06), verified in demo mode.** Results are in [docs/verification/phase-10.md](../docs/verification/phase-10.md).

- **Models** (migration `trading/0004_trade_detail`): `Trade` gains `cancelled_by`, `cancel_reason` and `cancelled_at`; `TradeMessage` has a trade, author, kind (message or cancellation), text and date. An accepted offer's label follows its trade ("Accepted: trade cancelled").
- **Services in `trading/services.py`:** `participant_trades()`, the one lookup every trade view uses (anyone else gets a 404); `post_trade_message()`, which checks the trade is still accepted inside the insert's transaction; and `cancel_trade()`. In one transaction, `cancel_trade()` makes a conditional update from accepted to cancelled, posts the reason, then reopens the listing **only if it's still In trade** and the listed copy is free after this trade's reservations are released (otherwise it closes as "card no longer available"). Offers declined at acceptance stay declined.
- **Forms:** messages up to 1,000 characters, reasons up to 500, whitespace-only refused, and line breaks counted as one character.
- **The reopened listing** shows its owner a note and a link to the cancelled trade, never the reason.
- **Changes the user asked for after the browser review:** **Active trades** at the top of Listings ("Offer accepted · Trade in progress", You give and You get, the other username, Open trade) with ended trades under **Trade history**; **Your listings** separated from **Browse other collectors' listings**, which no longer shows your own; and **Refresh trade** fixed. It had been a `#thread` link to the same page, which browsers only scroll to. It's now a GET form that redirects to `#thread`, with a "Last updated" time.
- **Phase 9's half-shown check** (an offer blocked by a reservation can be accepted once that trade is gone) is now covered directly by the cancellation test.

### Automated checks

- [x] A third user gets a not-found or forbidden response for the trade page and for every trade action. (A 404, the same as for a missing trade.)
- [x] Messages accept 1,000 characters and reject anything longer, and must be text only.
- [x] Posting to a cancelled trade is refused.
- [x] Cancellation needs a reason, moves the trade from accepted to cancelled through a conditional update, and frees both copies.
- [x] The listing reopens with no pending offers only if the owner still has a free copy. Otherwise it stays closed.
- [x] Message text never appears in the captured log output.

### Browser verification

- [x] As A and as B, open the trade and exchange messages, using Refresh trade to see the other person's messages. As C, try the trade URL and check that it's refused. **Refresh trade did nothing in the first round. It was fixed and passed in the second round.**
- [x] Cancel with a reason. Check that the reason appears in the thread, the thread is read-only, both reservations are released and both tiles show the copies as available again, and the original listing has reopened with no pending offers.
- [x] **Added at the user's request:** an offer blocked by the reservation on a different listing can be accepted after the cancellation; Active trades and Trade history; Your listings separate from Browse.

---

## Phase 11: Sent, received and the exactly-once swap

**User stories:** 71 (timeline), 72–75, 82–85, and 69 (closing when the last copy is traded away).

**Depends on:** Phase 10.

### What to build

**Sent and received:**

- Each participant marks their own card sent or handed over, after a confirmation dialog that warns this permanently locks cancellation. A sent mark can't be undone.
- Receipt can be confirmed only after the other card is marked sent. A participant can undo their own receipt until both have confirmed.
- Cancellation is locked once any card is marked sent or received.
- The timeline shows each step with its date.

**The swap,** once both receipts are confirmed, runs in one transaction, exactly once:

- For each collector, one outgoing copy is removed and one incoming copy is added. The incoming copy keeps its grade, and goes onto an existing matching entry or a new one.
- Entries that reach 0 are removed.
- The listing is completed.
- Any listings and offers that depended on a last copy that's now gone are closed.

Trade history keeps showing both cards and grades after their entries are gone.

**Status: complete (2026-12-07), verified in demo mode.** Results are in [docs/verification/phase-11.md](../docs/verification/phase-11.md).

- **Model** (migration `trading/0005_trade_steps`): `Trade` gains `owner_sent_at`, `maker_sent_at`, `owner_received_at`, `maker_received_at` and `completed_at`, plus `has_started` and `timeline()`.
- **The "sent" confirmation is a server-side page** (user): GET `/trades/<pk>/sent/` warns that confirming permanently locks cancellation for both participants, and only its Confirm POSTs. There is no JavaScript.
- **Undo my receipt** is a separate button (user). **The timeline** shows each step with its date or "Not yet". **A completed trade's thread is read-only** (user).
- **Services in `trading/services.py`:** `mark_sent()`, `confirm_receipt()` and `undo_receipt()`, each a conditional update from accepted. `cancel_trade()`'s conditional update now also requires every step field to be empty.
- **The swap runs inside `confirm_receipt()`'s transaction** (user): the final receipt, both collection changes, the last-copy cleanup, and the trade and listing completion commit together or not at all.
  - A conditional update from accepted to completed makes it run exactly once.
  - Both incoming copies are added before either outgoing copy is taken, and the cleanup uses the quantities after both sides (user). A same-printing, same-grade trade nets to zero and keeps its entries and their links.
  - The outgoing decrement leaves copies reserved by other active trades in place.
  - The trade's listing ends **Completed**, and its owner sees "Traded with … on …".
- **Overlapping receipts:** the test passed on its first run under `IMMEDIATE` (3 of 3). Under a temporary `DEFERRED` settings file it failed 3 of 3 with `OperationalError('database is locked')`, so it does exercise the lock.

### Automated checks

- [x] Step order: receipt can't be confirmed before the other card is marked sent, a sent mark can't be undone, and a receipt can be undone only before both are confirmed.
- [x] Cancellation is refused once any card is marked sent or received.
- [x] The swap's counts are correct: one copy out and one in for each collector, the grade carries over, an existing entry's quantity rises or a new entry is created, and entries at 0 are deleted.
- [x] Retrying a completed swap changes nothing.
- [x] Listings and offers that depended on the last copy close with "card no longer available".
- [x] Trade, listing and offer pages still render the printing and grade after their entries are deleted.
- [x] **Overlapping final receipts:** both participants confirm receipt at once, on separate database connections. The swap runs exactly once, and each collection changes by exactly one copy each way.
- [x] **Added during the phase:** the final step rolls back as a whole when any part fails; a same-printing, same-grade swap keeps both entries and their links; a copy reserved in another active trade stays reserved; access (POST only, CSRF, sign-in); the timeline and button states.

### Browser verification

- [x] As A, mark the card sent and check the warning dialog (a confirmation page). Check that Cancel is no longer available to either participant.
- [x] As B, check that receipt can't be confirmed until A's card is marked sent. Then confirm receipt, undo it, and confirm again.
- [x] Complete the trade from both sides. Check that both collections changed by one copy each way, the grade carried over, and the timeline shows every date. **Also checked (user request):** both collections stay unchanged after the first receipt and update exactly once after the second.
- [x] Trade away a last copy. Check that the trade still shows both cards, and that other offers for that card show "card no longer available".

---

## Phase 12: Demo data command, README and the full-app check

**User stories:** 90, plus the README requirements in CLAUDE.md.

**Depends on:** Phase 11.

### What to build

A management command that's safe to run more than once. It creates two demo collectors with sample collections from the fictional demo catalog, including the OP99-001 regular and parallel pair; one open listing; and a separate accepted trade with neither card marked sent.

The README gets the setup steps, the exact commands, demo mode, the demo logins, links to the PRD, plan, research, prototype and verification notes, and the known limitations from the PRD. The PRD and this plan are updated with any scope changes.

**Status: complete (2026-12-07), verified in demo mode.** Results are in [docs/verification/phase-12.md](../docs/verification/phase-12.md).

- **`uv run python manage.py seed_demo`** (in `trading/management/commands/`) creates `demo_ana` and `demo_ben` (password `demo-collector-pass`), their sample collections, Ben's open Swordsman Kaito (Reprint) listing with no offers, and an accepted trade of Ana's Captain Redbeard (Ungraded) for Ben's Captain Redbeard (Parallel) with nothing marked sent. It builds everything through the app's services, in one transaction.
- **Reruns (user):** a normal rerun reports that the demo data exists and changes nothing, keeping progress, messages and changed passwords. `--reset` clears the demo collectors' data, restores the password and rebuilds the starting state in one transaction; accounts, markers, shared printings and price estimates are kept.
- **Marked accounts (user):** new model `accounts.DemoAccount` (migration `accounts/0001_demo_account`). The command only ever changes accounts it marked.
- **Refusals before any change (user):** `DEBUG` off or any provider not `demo` (checked before the database is touched); an unmarked `demo_ana` or `demo_ben`, and on `--reset` any listing, offer (any status) or trade with a non-demo collector (checked inside the transaction, before any delete or password reset).
- **Admin:** `Trade` and `TradeMessage` stay out of Django admin (user).
- **Open decision 2:** live images stay as placeholders (user). **Open decision 3:** TCG API's current terms are cited in the README's known limitations.

### Automated checks

- [x] Running the command twice creates no duplicates and no errors. A normal rerun keeps trade progress, messages and changed passwords.
- [x] The command creates the expected users, entries, the open listing, and the accepted trade with nothing marked sent.
- [x] **Added (user):** `--reset` restores the starting state and passwords without duplicates and leaves other collectors' data alone; the refusals (13 subtests) change nothing; a reset that fails during the rebuild restores the previous records and password hashes.
- [x] The full test suite and all five checks pass (216 tests).

### Browser verification

- [x] Run the command twice. Sign in as each demo user, and find the open listing and the accepted trade.
- [x] Do a full pass against the PRD and the assignment: every core workflow, the validation messages, and the access rules (anonymous, other user, participant). This included the full workflow from listing a card through completing a trade, and cancelling the seeded trade.
- [x] **Revisit before the final review:** live image permissions (PRD open decision 2). Placeholders stay unless the user decides to show live images. Also re-check whether the provider retention questions (PRD open decision 3) affect the README's known limitations. **Placeholders stay (user). TCG API's current terms are cited in the README.**
- [ ] The user writes REFLECTION.md in their own words.

---

## When to revisit open decisions

| PRD open decision | Default used | Revisit when |
|---|---|---|
| 1. Grading companies and half grades | PSA, BGS, CGC, Other, grades 1–10 in half steps, plus Ungraded (approved 2026-12-03) | Only if the list needs to change. It is kept in one place. |
| 2. Live catalog image permissions | Placeholders wherever live images can't be displayed. Demo uses self-made mock images. | **Settled for v1 (user, 2026-12-07): placeholders stay.** LC-06 found no source granting display rights, so a View on TCGplayer link was added instead. Revisit embedded thumbnails once display permission is confirmed with TCG API and, ideally, TCGplayer. Then keep View on TCGplayer only as a fallback for missing or broken images (user). **2026-12-08 (LC-07):** an opt-in local thumbnail mode was added for grading (story 93), off by default; it uses that fallback rule. Permission for default-on or deployed use is still open. |
| 3. Provider retention: xAI | Grok client built and mocked. Demo mode in all checks. The optional live check is pending. | Before any live Grok scan (built in Phase 3, not run yet) |
| 3. Provider retention: TCG API | TCG API catalog and pricing clients built and mocked. Demo mode in all checks. Current terms cited in the README's known limitations (2026-12-07). | Before relying on live TCG API data |

Unverified provider assumptions from the PRD, such as the 90% scan target, ID stability across days and single-variant refresh cost, don't block any phase. They are checked live and recorded in `docs/research/live-provider-checks.md`.

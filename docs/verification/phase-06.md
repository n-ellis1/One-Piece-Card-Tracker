# Phase 6 verification: Wanted Poster My Collection and the partial total

- **Date:** 2026-12-06
- **Plan section:** [Phase 6](../../plans/one-piece-card-tracker.md#phase-6-wanted-poster-my-collection-and-the-partial-total)
- **User stories:** 29, 30, 34–39, 41, 42, 44–46.
- **Result:** passed. All five checks pass, and the user verified Phase 6 in the browser in demo mode: "Phase 6 looks good in my browser review."

## What was built

- **The Wanted Poster grid (`collection/templates/collection/includes/poster.html`).** Each tile shows:
  - "Wanted" across the top
  - the mock image, or the "Image not shown" placeholder
  - the name with its suffix, the number, and the set, rarity and finish
  - the grade and the quantity
  - "N reserved" and "N available" badges, written in words. They use `free_copies()`, so they show "0 reserved" until Phase 9.
  - the saved price or the no-price message, and the demo labels
  - "View card details" and the remove form

  Posters in a row share one height, so the grid stays aligned.
- **Poster wear (`collection/wear.py`)** is a Python port of the approved prototype's generator: a gently wavy outline with small nicks and fine tears, a thin soft brown rim, amber and cream mottling, an occasional faint crease, two warm stains, and a 15% chance of a barely lifted corner tip.
  - **The seed** is a CRC32 of the entry's pk, so the wear never depends on grid position, the search, the sort or the other cards. Only `random.Random(int).random()` is used, and Python guarantees that sequence across versions.
  - **One polygon per poster** (`--edge`) clips both the rim and the paper. The paper is scaled to 98.8%, which gives the prototype's inset rim with half the markup.
  - **All wear layers are absolutely positioned behind the text** and hidden from screen readers. Wear never moves or resizes anything in the tile.
- **Search and sort (`collection/browse.py`).** One GET form (`?q=…&sort=…`) holds "Search my collection" and "Sort by", so changing one keeps the other.
  - **Search** matches the name or number, ignoring case. It's separate from catalog search.
  - **Sort options:** Newest added (default), Oldest added, Price high to low, Price low to high, Name A–Z and Name Z–A. An unknown value falls back to Newest added.
  - **Both price sorts** use the exact-grade saved estimate and put unpriced entries last. Ties, unpriced entries included, are broken by name A–Z.
  - **The page** shows "Showing N of M entries". A search with no matches says "No cards in your collection match “…”." and offers a link to clear it.
- **The partial total (`collection/totals.py`, `includes/total.html`).**
  - **The real line** reads "Estimated collection value: $X based on N of M copies". Each copy is multiplied by the estimate for its exact printing and grade. Unpriced copies, demo-priced copies and graded copies with only an Ungraded estimate are left out. M counts every copy in your collection, and reserved copies count because the full quantity is used.
  - **Price dates:** "Price date: …" when every price used shares one date, or "Price dates: … to …" when they differ.
  - **No usable price:** "Estimated collection value: No estimate available", never $0.
  - **Demo prices** are totalled separately on a labelled line: "Demo estimate (sample data, not market value): $X based on N of M copies", with its own dates. They never count in the real total.
  - **The total always covers the whole collection.** Search and sort never change it.
- **No provider calls.** My Collection still reads only what `attach_saved_estimates()` loaded, in one query.

## Decisions made during the phase

- **The total covers the whole collection, not the search results (Claude proposed, user confirmed 2026-12-06):** "Keep the total based on my whole collection even when I search or sort."
- **One price date when every price shares it, a range when they differ (user, 2026-12-06).**
- **Demo prices get their own labelled line (Claude proposed, user confirmed):** "make sure demo prices never count toward the real total."
- **Price-sort ties, unpriced entries included, are broken by name A–Z (Claude proposed at the RED pause, user confirmed):** "break ties by name".
- **Search and sort run on the server, with no JavaScript (Claude).** The URL keeps both choices, and the page reloads like every other page in the app.
- **Poster text is ink only (Claude, from a contrast check).** On the darkest possible paper (the grain, both stains at their centres, the strongest amber mottling and the darkest crease line all stacked, which gives rgb(180,132,77)):
  - ink is 4.76:1, which meets AA
  - the red-dark used for the prototype's quantity would be only 2.81:1
  - the blue focus ring would be about 2.6:1

  So the quantity, the "View card details" link and the focus ring use ink on posters. The badges, demo labels and buttons sit on white.

## TDD (user approved the three behaviours and reviewed each failing test before its fix)

| # | Behaviour | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | The partial total | `PartialTotalTests.test_total_uses_exact_grade_estimates_counts_coverage_and_shows_date_range` | My Collection had no total: "Estimated collection value: $47.50 based on 4 of 9 copies" wasn't found, in all 3 subtests (no params; `q=alpha&sort=price_high`; `sort=name_za`) | `collection_totals()` totals exact-grade, non-demo estimates over the whole owner-scoped collection; `total.html` renders it with the date range |
| 2 | Price sorts keep unpriced last and combine with search | `PriceSortWithSearchTests.test_price_sorts_put_unpriced_last_and_keep_the_search` | The view ignored `sort` and `q`: got newest-first `['Middle Mo', 'Graded Gus', 'Pricey Pell', 'Unpriced Uma', 'Cheap Cora']` | `sort_entries()` sorts on (no price?, ±price, name); `search_entries()` filters by name or number; one GET form keeps both values |
| 3 | Poster wear follows its entry | `PosterWearTests.test_wear_stays_with_each_entry_across_search_sort_and_new_cards` | The stub `poster_wear()` returned empty wear: `'^--edge: \S' not found in '--edge: '` | `poster_wear()` ports the prototype's generator, seeded from the entry's pk |

**Scaffolding before RED 3:** the poster tile template, the `Wear` dataclass with a stub `poster_wear()`, and `entry.wear`, `entry.free` and `entry.reserved` attached in the view.

**Test-side repairs (reported, assertions unchanged):**
- **Phase 5's `MyCollectionSavedPricesTests`** counted `$4.20` once, but the total now shows it too. It now counts the tile's `<strong>Price estimate:</strong> $4.20` once.
- **`ConfirmStepTests.test_confirm_shows_a_success_message`** looked for the old list's `<strong>Quantity:</strong> 1`. It now looks for the tile's `Quantity: 1`.
- **The shared five-entry setup** moved into `FiveEntryCollectionTestCase`, and the total helpers moved into `TotalTestCase`. Two first drafts subclassed a TDD test class, which would have rerun or blanked its test. Claude caught both before running them; this repeats a Phase 5 slip.

## Ordinary tests

| Case | Test |
|---|---|
| Newest added (also the default and the fallback for an unknown sort), Oldest added, Name A–Z, Name Z–A | `OtherSortsAndSearchTests.test_each_remaining_sort_option_and_the_default` |
| Search by number; "Showing 1 of 5 entries"; a search with no matches keeps the total, the controls and a clear link | `OtherSortsAndSearchTests.test_search_by_number_and_a_search_with_no_matches` |
| Search text is HTML-escaped; another collector's cards never show | `OtherSortsAndSearchTests.test_search_text_is_escaped_and_never_shows_other_collectors_cards` |
| The tile shows the name, number, printing, grade (PSA 9.5), quantity, "0 reserved" and "3 available", the graded no-price message and the image placeholder | `PosterTileTests.test_tile_shows_printing_grade_quantity_and_availability_in_words` |
| One price date when every price shares it; thousands separator ($2,469.00) | `TotalWordingTests.test_one_price_date_when_every_price_shares_it` |
| "No estimate available" when no copy has a price, never $0.00 | `TotalWordingTests.test_no_estimate_available_when_no_copy_has_a_price` |
| A demo-only collection and a mixed one: the demo total is labelled and kept separate | `TotalWordingTests.test_demo_prices_get_their_own_labelled_total` |
| Search and sort never call a pricing provider or make an HTTP request, even with a long-stale price | `MyCollectionNeverCallsProvidersTests.test_search_and_sort_read_saved_prices_only` |

## Automated checks (run by Claude)

All five CLAUDE.md checks passed from the repo root on 2026-12-06, and again on the final tree before the commit:

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected (Phase 6 adds no models) |
| `uv run python manage.py test` | 121 tests, all pass (110 before the phase: 3 TDD tests and 8 ordinary tests added) |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 66 files already formatted (Ruff reformatted `collection/tests.py` once during the phase) |

**Plan checklist coverage:**

| Plan check | Tests |
|---|---|
| The total multiplies each copy by its exact grade's estimate, leaves out copies with no estimate, and counts coverage correctly | TDD 1, `test_demo_prices_get_their_own_labelled_total` |
| The total shows the correct date range, and "No estimate available" when no copy has a usable price | TDD 1, `test_one_price_date_when_every_price_shares_it`, `test_no_estimate_available_when_no_copy_has_a_price` |
| Demo prices are never mixed into a real total, and a demo total carries its label | TDD 1, `test_demo_prices_get_their_own_labelled_total` |
| Each sort option returns the right order, with unpriced entries last in both price sorts | TDD 2, `test_each_remaining_sort_option_and_the_default` |
| Search filters by name and by number, and works together with sort | TDD 2, `test_search_by_number_and_a_search_with_no_matches` |
| A tile's wear seed stays the same across requests, searches and sorts | TDD 3 |

**Claude's own render check (not the user's browser check):** a sample collection of 7 entries (real, demo, graded, unpriced and a long name) was rendered from a scratch database and screenshotted in headless Edge. It showed:
- the total ($55.30, 5 of 13 copies) and the separate demo line ($21.10, 4 of 13)
- price high to low ending with the two unpriced posters
- aligned rows, thin rims, one lifted tip, and different wear on each poster

`db.sqlite3` wasn't touched.

## Browser verification (by the user)

**Setup:** demo mode (`CATALOG_PROVIDER`, `VISION_PROVIDER` and `PRICING_PROVIDER` set to `demo` or unset in `.env`), then `uv run python manage.py runserver`. No migration is needed, because Phase 6 adds no models.

| # | Step | Expected |
|---|---|---|
| 1 | Sign up a fresh collector, so earlier test cards don't change the numbers. Add demo cards: Captain Redbeard (Ungraded, twice), Captain Redbeard (Parallel), Navigator Mira, Swordsman Kaito and Shipwright Bram, plus Captain Redbeard as PSA 10. | One Wanted Poster per entry, in aligned rows. Each shows its name, number, set · rarity · finish, grade, quantity, "0 reserved" and "N available", and its price or no-price message. |
| 2 | Read the total above the grid. | Every demo card is demo-priced, so the real line says "Estimated collection value: No estimate available". Below it: "Demo estimate (sample data, not market value): $21.25 based on 4 of 7 copies" (2 × $1.25 + $18.40 + $0.35) and "Price date: 2026-12-01". |
| 3 | Sort by **Price high to low**, then **Price low to high**. | High to low: Parallel ($18.40), Redbeard ($1.25), Kaito ($0.35), then Redbeard PSA 10, Navigator Mira and Shipwright Bram. Low to high: the priced three reversed, and the unpriced three still last, A–Z. |
| 4 | Search "redbeard", then change the sort. Search "OP99-003". Search "zzz". | The search stays when the sort changes. The number search shows only Kaito. "zzz" shows the no-match message and a clear link. The total doesn't change. |
| 5 | Note two or three posters' edges, stains and any lifted corner, then search and sort so they move. Reload. | Each poster keeps its own wear wherever it lands. |
| 6 | Check readability on every poster, and tab through the page. | Names, printings, grades, quantities and prices are easy to read over the wear. The focus ring is visible on the paper. |

**Result:** the user reported overall approval: "Phase 6 looks good in my browser review." The steps weren't reported one by one.

This includes the UI recheck carried over from the prototype (`prototypes/README.md`, PRD "UI verification"): both price sorts with unpriced entries last, and search combined with sort, now on the real template.

**Corrections requested:** none after browser verification. The choices the user made during the phase are listed under "Decisions made during the phase".

## Still open

- **Real (non-demo) totals have been checked only in tests and Claude's render,** because demo mode has only demo prices. Live TCG API pricing is still unverified (Phase 5).
- **Reserved badges and "reserved copies count in the total"** use `free_copies()`, which returns the quantity until Phase 9 adds reservations.

# Phase 5 verification: Prices and card detail

- **Date:** 2026-12-06
- **Plan section:** [Phase 5](../../plans/one-piece-card-tracker.md#phase-5-prices-and-card-detail)
- **User stories:** 31, 32, 40, 47–53, and 89 for demo prices.
- **Result:** passed. All five checks pass, and the user verified Phase 5 in the browser in demo mode: "Phase 5 looks good in my browser checks."

## What was built

- **`PriceEstimate` (`catalog/models.py`, migration `catalog/0002_price_estimate.py`):** one row per variant and grade, enforced by a unique constraint. Each row holds:
  - the price, its source and its as-of date
  - `last_success_at` (drives the 24-hour refresh) and `last_attempt_at` (drives the 15-minute wait)
  - a demo flag

  Ungraded is stored as `UNGRADED` with an empty grade, with the same grade-matches-company check as collection entries.
- **Pricing providers (`catalog/pricing.py`),** chosen with the new `PRICING_PROVIDER` setting:
  - `demo`: prices demo cards from the demo catalog. It never prices a live card.
  - `tcgapi`: searches TCG API by the card number, matches the provider ID and reads only `market_price` and `market_price_as_of`, never `low_price`. It needs `TCGAPI_KEY`.
  - `failing`: a local stub that fails every refresh, demo cards included, with no network call and no key. It is only for checking outage behaviour in the browser.
  - Demo cards always use demo pricing unless `failing` is selected. A live card never falls back to demo prices: without TCG API pricing and its key, it keeps its saved price and the page says why.
- **Saving at confirm:** `add_confirmed_copy()` saves the search row's `market_price` as the variant's **Ungraded** estimate, whatever grade is confirmed. TCG API Free has no graded prices, so no graded estimate is ever created from it.
- **`refresh_if_due(entry)`:** called only by the card detail page.
  - **Graded entries:** never call a provider.
  - **Ungraded entries:** refreshed when there's no successful check in the last 24 hours. A successful "no price" answer counts as a check and keeps any last known price and its original date.
  - **A failed refresh** records only `last_attempt_at`. The last known price, its date and the last successful check stay as they were, and the page shows "The price couldn't be refreshed just now…".
  - **After a failure,** the card waits 15 minutes before the provider is called again. The notice stays during the wait.
  - The provider is called outside any transaction, so no database lock is held during the network request.
- **Card detail at `/collection/<pk>/`:** owner-only (another collector's entry, or a missing one, is a 404). It shows:
  - the full printing and the grade, quantity and price
  - the source and date, for example "Pricing data via TCG API, as of 2026-12-03" or "Pricing data via demo prices, as of 2026-12-01"
  - the permanent "Demo price: sample data, not market value." label on demo prices
  - "No price estimate available" for an Ungraded entry with no price, or "No graded estimate available" for a graded entry with no estimate at its own grade
- **My Collection:** each entry shows its **saved** price, or the right no-price message, and a "View card details" link. `attach_saved_estimates()` loads every estimate in one query and never calls a provider, so My Collection loads whatever state the providers are in.
- **Configuration:** `PRICING_PROVIDER` is added to `config/settings.py` (default `demo`) and to `.env.example`. The key stays a placeholder there, and `.env` stays out of Git.

## Decisions made during the phase

- **A successful "no price" answer counts as a check for 24 hours (user, 2026-12-06),** so opening an unpriced card again and again doesn't use up TCG API's 100 requests a day. Claude proposed reading "missing" in the plan as "no successful check in 24 hours", and the user confirmed it.
- **A failed request uses the 15-minute retry window (user, 2026-12-06).** A failure records the attempt only. The price, its date and the last successful check are kept.
- **My Collection reads saved prices only (user, 2026-12-06).** Refreshes happen only on the Ungraded card detail page.
- **A way to simulate a failed refresh on a demo card (user, 2026-12-06):** the user asked for one that needs no live API and no key. `PRICING_PROVIDER=failing` is that stub. It also applies to demo cards, which otherwise always use demo pricing.
- **Test 1 rewritten before its fix (user, 2026-12-06):** after the first RED, the user asked for the estimates to be checked right after confirming PSA 10 (only the Ungraded $1.25 demo price) and again after confirming Ungraded (still just one estimate). The RED was rerun and approved before the fix.
- **A live card without TCG API pricing configured (Claude):** the page keeps the saved price, shows the setup message and records no attempt, because nothing was called.

## TDD (user approved the three behaviors and reviewed each failing test before its fix)

| # | Behavior | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | Graded copies never borrow the Ungraded price | `GradedPriceTests.test_confirmed_price_is_saved_only_as_ungraded_and_graded_entries_never_borrow_it` | Confirm saved no price yet: the estimates were `[] != [('UNGRADED', '', Decimal('1.25'), date(2026, 12, 1), True)]` right after the PSA 10 confirm | `save_confirmed_price()` in `add_confirmed_copy()` always writes the Ungraded estimate; the detail page reads only the estimate for the entry's own grade |
| 2 | A refresh happens only when there's no successful check in 24 hours | `RefreshTimingTests.test_refreshes_only_when_never_checked_or_last_checked_over_24_hours_ago` | `refresh_if_due()` was a stub, so the mocked provider was never called: `[] != ['never']` | `refresh_if_due()` refreshes Ungraded entries with no successful check in 24 hours and records each success, including "no price" |
| 3 | A failed refresh keeps the last price and waits 15 minutes | `FailedRefreshTests.test_failed_refresh_keeps_the_last_price_and_retries_only_after_15_minutes` | The error was caught but not recorded or explained: the notice "The price couldn't be refreshed just now." wasn't found. The earlier assertions (one call, status 200, $1.00 with its original date) already passed. | `record_failed_attempt()` updates only `last_attempt_at`; a recent attempt blocks a new call for 15 minutes; the page shows the notice |

**Scaffolding before each RED:**
- **Test 1:** the `PriceEstimate` model and migration, and a bare owner-only detail page.
- **Test 2:** the pricing providers, the `PRICING_PROVIDER` setting, and a `refresh_if_due()` stub.
- **Test 3:** behaviour 2's fix caught provider errors without recording them, so test 3 failed on an assertion and didn't crash. Claude said so at that pause.

**Test-side repairs (reported, assertions unchanged):**
- The two refresh test classes now share a base class, `PricingDetailTestCase`, for the mocked provider and helpers. A first draft subclassed the timing tests and blanked the inherited test, which was awkward.
- Django escapes the apostrophe in "couldn't" as `&#x27;`, so the notice checks now compare against `escape(...)`.
- The "failed first check" case was moved out of the TDD test into an ordinary test, keeping one test per behaviour.

## Ordinary tests

| Case | Test |
|---|---|
| A failed first check shows "No price estimate available", records only the attempt, and also waits 15 minutes | `FailedRefreshTests.test_a_failed_first_check_shows_no_price_and_also_waits_15_minutes` |
| A graded entry never calls a provider, even when the Ungraded price is stale | `GradedEntriesNeverRefreshTests.test_a_graded_entry_never_calls_a_provider_or_borrows_the_ungraded_price` |
| Confirming a BGS 9.5 copy through the TCG API clients saves `market_price` only as the Ungraded estimate, with source `tcgapi` | `TcgApiPricingFlowTests.test_confirming_a_graded_copy_saves_market_price_only_as_the_ungraded_estimate` |
| Ungraded detail shows "Pricing data via TCG API, as of 2026-12-03" and makes no new request when fresh | `TcgApiPricingFlowTests.test_ungraded_detail_shows_the_tcg_api_source_and_date` |
| A null `market_price` shows "No price estimate available" and never uses the $30,000 `low_price` | `TcgApiPricingFlowTests.test_a_null_market_price_never_falls_back_to_low_price` |
| HTTP 429, HTTP 500 and network errors still render the page with the last price | `TcgApiPricingFlowTests.test_http_429_and_other_errors_still_render_the_page_with_the_last_price` |
| A refreshed demo price keeps its demo label on detail and My Collection | `DemoPricingTests.test_a_refreshed_demo_price_keeps_its_demo_label` |
| The `failing` stub simulates an outage on a demo card with no network call | `DemoPricingTests.test_the_failing_stub_simulates_an_outage_on_a_demo_card_without_a_network_call` |
| A live card with demo pricing keeps its saved price and records no attempt | `LiveCardWithoutPricingTests.test_a_live_card_in_demo_pricing_keeps_its_saved_price_and_records_no_attempt` |
| Only the owner can open card detail; others get a 404 or sign-in, and never trigger a refresh | `CardDetailAccessTests.test_only_the_owner_can_open_a_card_and_others_never_trigger_a_refresh` |
| My Collection shows saved prices and no-price messages, links to detail, and never calls a provider | `MyCollectionSavedPricesTests.test_my_collection_shows_saved_prices_only_and_never_calls_a_provider` |
| TCG API pricing reads `market_price` for the exact printing, null stays null, and a missing printing has no price | `catalog.tests.TcgApiPricingTests.test_reads_market_price_for_the_exact_printing_and_never_low_price` |
| TCG API pricing turns 429, 500 and network errors into provider errors | `catalog.tests.TcgApiPricingTests.test_quota_and_network_errors_become_provider_errors` |
| The failing stub and demo pricing make no network call; demo pricing never prices a live card | `catalog.tests.TcgApiPricingTests.test_the_failing_stub_and_demo_pricing_never_make_a_network_call` |
| Provider choice: demo cards use demo pricing unless `failing`; live cards use TCG API with a key; they never fall back to demo | `catalog.tests.PricingProviderChoiceTests` (3 tests) |
| Prices and dates are parsed safely (rounding, negatives, NaN, bad dates, date-times) | `catalog.tests.PriceParsingTests.test_prices_and_dates_are_parsed_safely` |

Every provider call in these tests is mocked: either `catalog.pricing.get_pricing_provider` is patched with a fake, or `urllib.request.urlopen` is patched with canned TCG API responses (shaped like LC-01) and errors. No test makes a real HTTP call.

## Automated checks (run by Claude)

All five CLAUDE.md checks passed from the repo root on 2026-12-06:

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected (the new migration is `catalog/0002_price_estimate.py`) |
| `uv run python manage.py test` | 110 tests, all pass (89 before the phase: 3 TDD tests and 18 ordinary tests added) |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 61 files already formatted, after Ruff reformatted 3 files |

**Plan checklist coverage:**

| Plan check | Tests |
|---|---|
| Only `market_price` is used; a null `market_price` shows "No price estimate available" and never falls back to `low_price` | `test_a_null_market_price_never_falls_back_to_low_price`, `test_reads_market_price_for_the_exact_printing_and_never_low_price` |
| Confirming a graded copy saves TCG API Free's `market_price` only as the Ungraded estimate | `test_confirmed_price_is_saved_only_as_ungraded_and_graded_entries_never_borrow_it`, `test_confirming_a_graded_copy_saves_market_price_only_as_the_ungraded_estimate` |
| A graded entry with no exact-grade estimate shows "No graded estimate available" and never the Ungraded price | the two tests above, `test_a_graded_entry_never_calls_a_provider_or_borrows_the_ungraded_price` |
| A refresh happens when the price is missing or more than 24 hours old, and not otherwise | `test_refreshes_only_when_never_checked_or_last_checked_over_24_hours_ago` |
| A failed refresh keeps the old price and date, records the attempt, makes no call within 15 minutes, and allows a retry after | `test_failed_refresh_keeps_the_last_price_and_retries_only_after_15_minutes`, `test_a_failed_first_check_shows_no_price_and_also_waits_15_minutes` |
| HTTP 429 and other provider errors still render the page | `test_http_429_and_other_errors_still_render_the_page_with_the_last_price` |
| Demo prices stay labelled as demo | `test_confirmed_price_is_saved_only_as_ungraded_and_graded_entries_never_borrow_it`, `test_a_refreshed_demo_price_keeps_its_demo_label`, `test_the_failing_stub_simulates_an_outage_on_a_demo_card_without_a_network_call` |
| Every provider call is mocked | all of the above |

## Browser verification (by the user)

**Setup:** `uv run python manage.py migrate` for the new table, `CATALOG_PROVIDER=demo` and `PRICING_PROVIDER=demo` (or unset) in `.env`, then `uv run python manage.py runserver`, signed in.

| # | Step | Expected |
|---|---|---|
| 1 | Add **Captain Redbeard** (OP99-001) as Ungraded and open **View card details**. | $1.25, "Pricing data via demo prices, as of 2026-12-01" and "Demo price: sample data, not market value." The same price on My Collection. |
| 2 | Add **Navigator Mira** (OP99-002) and open its details. | "No price estimate available". |
| 3 | Add Captain Redbeard again as **PSA 10**. | Its detail page and My Collection entry show "No graded estimate available", never $1.25. The Ungraded entry still shows $1.25. |
| 4 | Open a card-detail URL as a second user, then signed out. | A not-found page, then the sign-in page. |
| 5 | Mark every saved price as checked 2 days ago with the `manage.py shell -c` command given in the steps, set `PRICING_PROVIDER=failing`, restart, and open Captain Redbeard (Ungraded) and Navigator Mira. | $1.25 and "as of 2026-12-01" are still shown with the notice "The price couldn't be refreshed just now…". Navigator Mira shows "No price estimate available" with the notice. My Collection still loads with the saved prices and dates. |
| 6 | Set `PRICING_PROVIDER=demo` and restart. Reopen within 15 minutes, then again after the wait (or after rerunning the step 5 command). | The notice stays and no retry happens during the wait. Afterwards the notice is gone and $1.25 shows normally. |

**Result:** the user reported overall approval: "Phase 5 looks good in my browser checks." The steps weren't reported one by one.

**Corrections requested:** none after browser verification. The changes the user asked for during the phase are listed under "Decisions made during the phase".

## Still open

- **Live TCG API pricing is unverified.** It has been tested only against mocked responses. Before relying on live prices, revisit the non-commercial confirmation and TCG API's retention questions (PRD open decision 3), and record any live check in `docs/research/live-provider-checks.md`.
- **Single-variant refresh cost:** each live refresh searches the card number and matches the ID, at 1 request. Whether a cheaper call exists is still an unverified provider assumption.
- **The 15-minute wait** is the PRD's initial value and can be tuned later.

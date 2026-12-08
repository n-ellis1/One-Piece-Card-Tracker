# Verification: View on TCGplayer link (after the final phase)

- **Date:** 2026-12-07
- **PRD:** story 92 and the "View on TCGplayer" decision under [Scan flow](../../prd/one-piece-card-tracker.md#scan-flow-q5-q11-lc-03-to-lc-04a). **Research:** [LC-06](../research/live-provider-checks.md).
- **Result:** passed. Automated checks pass (230 tests, up from 224). The user reviewed the links in the browser and approved the change: "The TCGplayer links look good in my browser review."

## The user's request

After LC-06, the user asked to keep the image placeholders and add a "View on TCGplayer" link to each live search result and its confirmation page when there's a valid `tcgplayer_id`. The link opens in a new tab so the collector can compare artwork there and come back to their selection. Embedded thumbnails wait until display permission is confirmed.

## What was built

- **`catalog/links.py`:** `tcgplayer_product_url(is_demo, tcgplayer_id)` returns `https://www.tcgplayer.com/product/<id>`, or `None` for a demo card or an ID that isn't a positive whole number of at most 12 ASCII digits.
- **`CatalogCard.tcgplayer_url` and `CardVariant.tcgplayer_url`:** properties that call it. No model field changed, so there's no migration. The selection token still carries only `to_dict()`, which is unchanged.
- **`card_summary.html`:** shows the link only when the include passes `show_tcgplayer_link=True` and the card has a URL. The link has `target="_blank"` and `rel="noopener noreferrer"`. Screen readers hear "(opens in a new tab)", and the visible ↗ is hidden from them.
- **Where it appears:** `candidate_list.html` (manual search and Scan Card results) and `confirm.html`. Other pages that use the summary (card detail, listings, offers, trades) don't pass the flag.
- **`site.css`:** `.tcgplayer-link` puts the link on its own row under the card facts.

## Product pages for the three Luffy printings (LC-06 §E)

| Printing | Link | TCGplayer's product data |
|---|---|---|
| Regular | `https://www.tcgplayer.com/product/545907` | Monkey.D.Luffy (109), OP07, SR |
| Parallel | `https://www.tcgplayer.com/product/545908` | Monkey.D.Luffy (109) (Parallel), OP07, SR |
| TR | `https://www.tcgplayer.com/product/564551` | Monkey.D.Luffy (TR), OP08: Two Legends, TR |

All three URLs returned HTTP 200 with no redirect. The product names came from TCGplayer's product-details endpoint, because the product page renders with JavaScript and this session had no browser. The user's browser check below confirms what a collector sees.

## Automated checks

- `catalog.tests.TcgplayerProductUrlTests`:
  - a live ID, given as a string or an integer, gives the exact product URL;
  - a demo card, `None`, an empty string, `0`, a negative number, letters, a decimal, surrounding spaces, a path, full-width digits and 13 digits give no link.
- `collection.tests.TcgplayerLinkTests` (TCG API mocked):
  - **live search:** each row's link points to its own product page with `target="_blank"` and `rel="noopener noreferrer"`. A row with no `tcgplayer_id` is still listed, with its placeholder and no link;
  - **confirm page:** only the selected printing's link appears, and the placeholder stays;
  - **a printing without an ID** can still be confirmed, and its confirm page shows no link.
- `collection.tests.DemoCardsHaveNoTcgplayerLinkTests`: demo search results and the demo confirm page show no TCGplayer link.

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 230 tests, OK |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 88 files already formatted |

Ruff flagged one long line and the formatting of one decorator in the new tests the first time. Both were fixed before the passing run above.

## Browser check (user): passed

The local `.env` is in live mode (`CATALOG_PROVIDER=tcgapi`) since LC-05. Each search uses 1 of TCG API's 100 daily requests.

1. Restart the server, sign in with a non-demo account and search for **OP07-109**.
2. Check that each result with a TCGplayer ID shows **View on TCGplayer ↗** under its details, and that the artwork area still says "Image not shown".
3. Open the link on **Monkey.D.Luffy (109)**, **Monkey.D.Luffy (109) (Parallel)** and **Monkey.D.Luffy (TR)**. Each should open in a new tab on that exact product, with the results tab left as it was.
4. Choose **Select this printing** on the TR. The confirm page should show one View on TCGplayer link, for the TR only. Open it, then return to the confirm tab and check that the grade and the selection are unchanged.
5. Optional, in demo mode: Captain Redbeard's results and confirm page show no TCGplayer link.

**Result (user, 2026-12-07):** "The TCGplayer links look good in my browser review." This is the user's overall approval of the steps above. Individual steps weren't reported separately.

## Direction for the follow-up (user, 2026-12-07)

> Keep the placeholders for now. Once a printing has a working thumbnail we’re allowed to display, keep View on TCGplayer only as a fallback for missing or broken images.

This is recorded in the PRD (story 92, the View on TCGplayer decision and open decision 2) and in the plan's open-decision table. Nothing was built for it yet.

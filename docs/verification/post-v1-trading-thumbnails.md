# Verification: thumbnails on the trading pages (after the final phase)

- **Date:** 2026-12-08
- **PRD:** story 94 and the trading item under "Optional live thumbnails". **Builds on:** [optional live thumbnails](post-v1-live-thumbnails.md) (LC-07).
- **Result:** passed. The automated checks pass (258 tests), and the user verified one trade in the browser, from listing to completion, in both modes.

## The user's request

After the LC-08 browser check, the user asked to extend `LIVE_CARD_THUMBNAILS` to the listings page, listing details, offer selection and confirmation, and active and completed trade pages.

- **Artwork:** wherever each side's card is already displayed, it should show the artwork for its exact printing. Use the saved image URLs, and keep the full artwork and its watermarks.
- **Fallback:** keep the placeholder and View on TCGplayer link when thumbnails are off, missing or broken.
- **Unchanged:** keep the trade visibility rules, and make no new catalog API requests when these pages open.

## What was built

- **Trading templates:** each card on a trading page is shown by the shared `card_summary.html`. The trading pages now turn on the same switches as card detail, `show_live_thumbnail` and `show_tcgplayer_link`, in:
  - `listing_card.html`: browse listings.
  - `detail.html`: the listed card, the owner's pending offers and accepted offer, the maker's own pending offer, and "The card you're offering" preview after choosing a card.
  - `trade_detail.html`: both cards, whether the trade is active, completed or cancelled.
- **How each card behaves:** the include reads only the card's saved `CardVariant` (`image_url`, `tcgplayer_id`), so no view or query changed. Each card gets:
  - the uncropped image (`object-fit: contain`), loaded with no referrer
  - the placeholder and link, hidden, and shown by `static/js/thumbnails.js` if the image fails to load
  - with thumbnails off or no saved image: the placeholder and a visible link
- **Stays text-only:** the offer search results, the "your listings" and "your offers" rows, the trade summaries and the mark-sent confirmation. They never displayed the card itself.

## Found while running the checks: a live `.env` reached the tests

- **What happened:** the first full test run failed 9 scan tests, and an identical rerun failed the same way. `.env` still had `VISION_PROVIDER=grok` from the LC-08 browser step. `ScanPageTests`, `ScanConfirmTests` and `PhotoNeverStoredTests` don't pin a provider, so they used the real xAI key. Their scan posts returned redirects, which only happen when a reading comes back.
- **What was sent:** real xAI requests were very likely made in both runs. With `CATALOG_PROVIDER=tcgapi` in `.env`, real TCG API searches were likely made too. The images were the app's own synthetic demo samples (`static/catalog/demo/scan/`), not the user's photos. The exact number of requests wasn't measured; the xAI and TCG API dashboards would show it.
- **The fix (`config/settings.py`):** under `manage.py test`, `TESTING` is true. The settings then use demo catalog, pricing and vision providers, blank `TCGAPI_KEY` and `XAI_API_KEY`, and thumbnails off, whatever `.env` says. Tests that need a provider already set it with `override_settings` and mock the network.
- **How it's checked:** `TestRunUsesDemoProvidersTests` runs inside the suite and checks those settings. It ran first on its own, and passed with `.env` still set to `grok`. The full suite then passed against that same live `.env`.

## Automated checks

All five passed on 2026-12-08, with the local `.env` in live mode (`VISION_PROVIDER=grok`, `CATALOG_PROVIDER=tcgapi`, `PRICING_PROVIDER=tcgapi`):

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 258 tests, OK |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 91 files already formatted |

**New tests:** `trading.tests.TradingThumbnailTests` (7) and `catalog.tests.TestRunUsesDemoProvidersTests` (1).

- **Provider requests:** the trading tests select live TCG API catalog and pricing and stub the network to fail. A `tearDown` check confirms that no page made a provider request.
- **Each side's artwork:** browse listings, listing detail, the chosen-offer preview, pending offers seen by both collectors, the accepted offer, and the trade page for both participants while active and once completed.
- **Privacy:** the owner's unlisted card never appears on these pages, and a third collector still gets a 404 on the trade.
- **Fallback:** a card with no saved image shows the placeholder and a visible link.
- **Thumbnails off:** every page shows placeholders and visible links, and no image URL.

**Changed test:** the collection test that said listings and trades keep the placeholder now only checks that the shared include, without its switches, shows the placeholder.

## Browser check (user)

The trade needs two collectors with live cards that have saved images. Your own account is fine for viewing, but these steps use two test collectors so that the trade doesn't change your collection.

1. In `.env`, set `LIVE_CARD_THUMBNAILS=True`. `CATALOG_PROVIDER` and `PRICING_PROVIDER` stay `tcgapi`. Restart with `uv run python manage.py runserver`.
2. **Collector A:** in one browser window, sign up as a new test collector. Use **Add a card** to search `OP07-109` and confirm **Monkey.D.Luffy (TR)**. Then **List for trade** from My Collection.
3. **Collector B:** in a private window, sign up as a second test collector. Search and confirm a different live card, for example `OP01-120`.
4. As B, open **Listings**. A's Luffy should show its artwork. Open it; the listing card shows the artwork too.
5. Still as B, search your cards under **Your offer** and **Choose** your card. "The card you're offering" should show its artwork. Click **Make offer**; your pending offer shows the artwork.
6. As A, open the listing. Both the listed card and B's pending offer show their artwork. **Accept**. The accepted offer and **Open trade** show both cards' artwork.
7. On the trade page, each collector marks their card **sent**, then confirms **received**. The completed trade page should still show both cards' artwork.
8. **Fallback:** set `LIVE_CARD_THUMBNAILS=False` and restart, then reopen the trade page. Both cards should show the placeholder and a visible **View on TCGplayer** link.
9. Optional: remove `VISION_PROVIDER=grok` from `.env` if you don't want later scans to go to xAI.

**User's result (2026-12-08): passed.** "I verified that both cards showed the correct artwork from listing through trade completion, and that the placeholders and TCGplayer links returned with thumbnails off. I've left thumbnails set to False locally."

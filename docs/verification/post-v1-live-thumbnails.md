# Verification: optional live thumbnails (after the final phase)

- **Date:** 2026-12-08
- **PRD:** story 93 and the "Optional live thumbnails" decision under [Scan flow](../../prd/one-piece-card-tracker.md#scan-flow-q5-q11-lc-03-to-lc-04a). **Research:** [LC-07](../research/live-provider-checks.md).
- **Result:** passed. Automated checks and the live check pass. The user confirmed the artwork in search, asked for it on saved cards too, and then verified My Collection and View card details in both modes.

## The user's request

Add an optional thumbnail mode, off by default, turned on in the local `.env`. With it on, show artwork for any live printing with a usable image URL from TCG API, including cards not tested yet, using the exact printing's image on the search results and confirm pages. Load images straight from the original host, keep watermarks, and keep image files out of Git. Keep the placeholder and View on TCGplayer link when thumbnails are off, or an image is missing or fails to load. Test OP07-109 and a different card number. Live Grok scanning stays a separate test.

## What was built

- **`LIVE_CARD_THUMBNAILS`** in `config/settings.py`, read from `.env`, `False` unless set to a true value. `.env.example` has `LIVE_CARD_THUMBNAILS=False`.
- **`catalog/images.py`, `live_thumbnail_url(is_demo, image_url)`:** returns the URL unchanged for a live card when the setting is on and the URL is usable: `https`, a host, no user name or password, no spaces or control characters, at most 500 characters. Any host is accepted. Otherwise `None`.
- **`CatalogCard.live_thumbnail`:** the property the templates use. `CardVariant` has none, so saved cards (My Collection, card detail, listings, trades) can't show one.
- **`card_summary.html`:** shows the thumbnail only when the include passes `show_live_thumbnail=True` (`candidate_list.html` and `confirm.html`). The `<img>` has `referrerpolicy="no-referrer"` and alt text naming the printing and number. Its placeholder and View on TCGplayer link stay in the page with `hidden`.
- **`static/js/thumbnails.js`,** loaded in `base.html`'s `<head>`: when a thumbnail fails to load, it removes the image and shows the hidden placeholder and link. A `<noscript>` style keeps the link visible without JavaScript.
- **`site.css`:** thumbnails fill the 125×175 art box with `object-fit: contain`, so the whole image, watermark included, is visible.
- **No migration.** Nothing is downloaded or stored by the server.

## Automated checks

- `catalog.tests.LiveThumbnailUrlTests`:
  - `https` URLs, on today's host and on another TCGplayer host, are returned unchanged when the setting is on;
  - the setting off, a missing setting, and an unset environment variable all mean off;
  - demo cards, and `None`, empty, relative, protocol-relative, `http`, `javascript:`, `data:`, host-less, credentialed, bad-port, padded, spaced, newline-ended, over-long and non-string URLs give no thumbnail.
- `collection.tests.LiveThumbnailTests` (TCG API mocked, setting on):
  - **OP07-109 results:** each printing shows its own image, in order, with `referrerpolicy="no-referrer"`;
  - **a different number (ST01-013) on another image host** gets its own thumbnail, and its confirm page uses that image;
  - **a shown thumbnail** keeps its placeholder and link in the page, hidden;
  - **a row with no image URL, and one with an `http` URL,** show the visible placeholder and link, and the `http` URL never reaches the page;
  - **the confirm page** shows only the selected printing's image;
  - **a printing with no image** can still be confirmed, with its placeholder and link;
  - **the server only calls TCG API,** never the image host, and confirming saves only the URL string;
  - **My Collection and card detail** show no thumbnail for the saved card.
- `collection.tests.DemoCardsKeepTheirMockImagesTests`: demo cards keep their mock images with the setting on.
- `collection.tests.TcgplayerLinkTests` now sets `LIVE_CARD_THUMBNAILS=False`, so a local `.env` can't change its result.

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 245 tests, OK |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 89 files already formatted |

Two corrections before the passing run: one new test expected six "Image not shown" texts where its fixture gives five, and Ruff flagged the new `settings` import in `catalog/tests.py` as shadowed by an older test's loop variable (renamed to `django_settings`). Ruff also reformatted one file.

## Live check (Claude, 2026-12-08)

Recorded in [LC-07](../research/live-provider-checks.md): OP07-109 returned 11 printings and OP01-120 (Shanks) 7. Every printing showed its own thumbnail, and every image URL returned HTTP 200 `image/jpeg`. The TR's confirm page showed only the TR image. 3 TCG API requests were used. Nothing was saved.

## Browser check (user): to do

Each search uses 1 of TCG API's 100 daily requests.

1. Stop the server, set `LIVE_CARD_THUMBNAILS=True` in `.env`, and start it again. Sign in with a non-demo account.
2. Search **OP07-109**. Each printing should show its own artwork, uncropped. The Parallel and TR should show their "SAMPLE" watermark. No View on TCGplayer link should show under a card that has a thumbnail.
3. Choose **Select this printing** on **Monkey.D.Luffy (TR)**. The confirm page should show the TR's image only.
4. Search a different number, for example **OP01-120**, and check that each Shanks printing shows its own image.
5. **Failed image:** open DevTools (F12) → Network → right-click any `product-images.tcgplayer.com` request → **Block request domain**, then reload. Each card should show "Image not shown" and **View on TCGplayer ↗**. Remove the block afterwards.
6. Set `LIVE_CARD_THUMBNAILS=False` and restart. Search again: placeholders and links only, as before.
7. Optional: `git status` shows no image files.

**Result (user, 2026-12-08):** "The live artwork shows correctly in search." Steps 4–7 weren't reported separately. The user then asked for the change below.

## Change after the browser review: My Collection and card details

### What the user observed and asked for

> The live artwork shows correctly in search, but my saved Monkey.D.Luffy (TR) still says "Image not shown" on its Wanted poster. Extend LIVE_CARD_THUMBNAILS to My Collection and View card details. Use the saved image URL for the exact printing, including cards already in my collection. If an older entry has no image URL, show the existing fallback. Keep the artwork uncropped and the watermark visible, and show View on TCGplayer when thumbnails are off or an image is missing or broken.

**How this redirected the work:** the first version kept thumbnails, and the View on TCGplayer link, to search results and the confirm page, and a test asserted that My Collection and card detail showed none. Saved cards now get both.

### What changed

- **`CardVariant.live_thumbnail`:** the same rule as search, applied to the `image_url` saved on the printing. Existing entries need no migration and no provider call.
- **`poster.html` (My Collection):** a live poster shows its thumbnail (100×140, `object-fit: contain`), with the placeholder and a View on TCGplayer link hidden as the fallback. Without a thumbnail, the placeholder and link show. The poster's link tells screen readers which card it's for.
- **`detail.html`:** passes `show_tcgplayer_link=True show_live_thumbnail=True` to the card summary.
- **`thumbnails.js`:** finds the fallback through a `data-thumbnail-scope` attribute on the card summary and on each poster, instead of `.card-summary` only.
- **Unchanged:** listings, offers and trades include the card summary without the flags, so they keep the placeholder and show no link.

### Automated checks

- `collection.tests.SavedCardThumbnailTests` (entries created directly, like cards saved earlier; demo pricing, so no provider call) replaced the test that expected no thumbnail outside search and confirm:
  - **My Collection, on:** the TR's poster shows its saved image, with a hidden placeholder and link;
  - **an older entry with no image URL:** the visible placeholder and link, whose hidden text names the card;
  - **card detail, on:** the saved image with the link hidden; for the older entry, the placeholder and link;
  - **off:** both pages show placeholders and visible links for both entries, and no image URL;
  - **the card summary without the flags** (listings and trades) shows no thumbnail or link.

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 250 tests, OK |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 90 files already formatted |

One new test first failed because it asserted that "thumbnail-fallback" appeared nowhere on the page, but the `<noscript>` style in `base.html` names it on every page. The assertion was narrowed to the fallback markup.

### The user's saved Luffy (TR), rendered by Claude

A script rendered the user's real My Collection and the card's detail page from the local database inside a rolled-back transaction, with demo pricing, so no price refresh or TCG API call happened. The saved printing (ID 704647, `tcgplayer_id` 564551) already stores `…/fit-in/400x400/564551.jpg`.

| Mode | Poster | Card detail |
|---|---|---|
| Thumbnails on | the TR image; placeholder and link hidden | the TR image; link hidden |
| Thumbnails off | placeholder and link visible | placeholder and link visible |

### Browser check (user): to do

1. With `LIVE_CARD_THUMBNAILS=True` and the server restarted, open **My Collection**. The Luffy (TR) poster should show the TR artwork, uncropped, with the "SAMPLE" watermark visible.
2. Choose **View card details** on it. The same image should show, with no View on TCGplayer link.
3. Block `product-images.tcgplayer.com` in DevTools (as in step 5 above) and reload both pages. Each should show "Image not shown" and **View on TCGplayer ↗**. Remove the block.
4. Set `LIVE_CARD_THUMBNAILS=False` and restart. Both pages should show the placeholder and a visible **View on TCGplayer ↗** link, which opens product 564551 in a new tab.

Card detail may refresh the Ungraded price, using one TCG API request, when it hasn't been checked for 24 hours, because `.env` has `PRICING_PROVIDER=tcgapi`.

**Result (user, 2026-12-08): passed.** "I verified that thumbnails work in both modes on My Collection and View card details." This is the user's overall result for the steps above. Individual steps, such as the blocked-image check, weren't reported separately.

# Live provider checks

Manual checks against real provider APIs. These are kept separate from the automated tests, which mock every external call (CLAUDE.md). No keys, photos or private messages are recorded here.

The test plan is in [one-piece-api-options.md §9.1](one-piece-api-options.md).

---

## LC-01: TCG API Free, search by card number OP07-109

- **Date:** 2026-12-03, at 21:24 UTC
- **Provider / plan:** TCG API (tcgapi.dev), Free plan
- **Request:** `GET https://api.tcgapi.dev/v1/search?q=OP07-109&game=one-piece-card-game`, sent with the `X-API-Key` header. The key was read from the local `.env` file (`TCGAPI_KEY`) and was not printed or logged.
- **Result:** HTTP 200 in 1.06 s. The response held 11 rows, all on one page (`meta.total` 11, `per_page` 50, `has_more` false).
- **Quota:** this used 1 of 100 requests (`X-RateLimit-Remaining: 99`). The daily limit resets at 00:00 UTC (`X-RateLimit-Reset`). The response body repeats this in a `rate_limit` object.
- **Which §9.1 step this covers:** step 1, for one number only. The user picked this number. Nobody recorded which printing they own before the search.

### Rows returned

All 11 rows have `name` "Monkey.D.Luffy …", `number` OP07-109 and `product_type` "Cards". Every `image_url` has the form `https://product-images.tcgplayer.com/fit-in/400x400/<tcgplayer_id>.jpg`.

| # | `id` | `tcgplayer_id` | Name suffix | Set | Rarity | Printing | `market_price` | `market_price_as_of` | `low_price` | `median_price` | `no_market_price_since` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 703552 | 545907 | (109) | 500 Years in the Future | SR | Foil | $0.57 | 2026-12-03 | $0.34 | $1.50 | — |
| 2 | 703664 | 545908 | (109) (Parallel) | 500 Years in the Future | SR | Foil | $15.36 | 2026-12-03 | $13.40 | $29.98 | — |
| 3 | 734091 | 656217 | - OP07-109 (Reprint) | Premium Booster -The Best- Vol. 2 | SR | Foil | $0.73 | 2026-12-03 | $0.44 | $0.84 | — |
| 4 | 704647 | 564551 | (TR) | Two Legends | TR | Foil | $117.48 | 2026-12-03 | $82.99 | $172.50 | — |
| 5 | 746138 | 650706 | (Illustration Box Vol.3) | One Piece Promotion Cards | SR | Foil | $1.77 | 2026-12-03 | $1.50 | $2.885 | — |
| 6 | 747759 | 579983 | (CS 2024 Event Pack) | One Piece Promotion Cards | SR | Foil | null | null | **$30,000.00** | null | 2026-09-17 |
| 7 | 1979802 | 649657 | (CS 25-26 Finalist Card Set 1) | One Piece Promotion Cards | SR | Foil | null | null | $75.00 | null | 2026-09-17 |
| 8 | 747978 | 649673 | (CS 25-26 Top Player Pack) | One Piece Promotion Cards | SR | Foil | null | null | $199.99 | null | 2026-09-16 |
| 9 | 748152 | 619592 | (Championship 2024 World Final 1st Place) | One Piece Promotion Cards | SR | Normal | null | null | null | null | 2026-10-01 |
| 10 | 748046 | 619591 | (Championship 2024 World Final 2nd Place) | One Piece Promotion Cards | SR | Normal | null | null | null | null | 2026-10-01 |
| 11 | 748174 | 619590 | (Championship 2024 World Final 3rd Place) | One Piece Promotion Cards | SR | Normal | null | null | null | null | 2026-10-01 |

The API returned the rows in a different order. They are grouped here so the base, parallel and reprint rows come first. Every row also has a `price_updated_at` timestamp (2026-12-03, 00:06–00:25 UTC), along with `clean_name`, `foil_only`, `total_listings`, `shipping_category_id`, `game_name`, `game_slug` and `lowest_with_shipping`.

### Findings

1. **Pricing came in the search response.** Each row carried `market_price`, `low_price`, `median_price`, `lowest_with_shipping`, `market_price_as_of` and `price_updated_at`. Getting the current price needed no separate request. Price history (`/v1/cards/{id}/prices`) would be a separate call, but it wasn't needed here.
2. **Every printing came back as its own row (pass).** The regular, parallel, reprint, TR and each promo had a different `id` and `tcgplayer_id`, and their prices differed. The regular ($0.57) and the parallel ($15.36) do not share a price. This supports Q7.
3. **The reprint was a separate row (pass).** The Premium Booster -The Best- Vol. 2 reprint is row 734091. It has its own set name, price and image.
4. **The `printing` and `rarity` fields can't tell the regular from the parallel (caution).** Both say SR / Foil. Only the name suffix "(Parallel)", the `tcgplayer_id` and the image tell them apart. The candidate list should show the full `name`, `set_name` and the image. It should not build a label from `printing` alone.
5. **Six of the 11 rows have no market price.** Those rows have `market_price: null` and a `no_market_price_since` date. Some still have a `low_price`, and one of those is an outlier listing at $30,000. **The app should show only `market_price` with `market_price_as_of`, and show "No price available" when it is null. It should not fall back to `low_price`.** This matches the rule that missing prices never block saving.
6. **The response had no graded price fields.** This was expected on Free (§5.2). It is consistent with the "No graded estimate available" decision.
7. **Images are TCGplayer CDN links** at 400×400, keyed by `tcgplayer_id`. The tcgapi.dev licence doesn't address hotlinking (§4.2). Whether to hotlink these or cache them locally is still an open question.

### ID stability baseline (§9.1 step 3): unverified

**ID stability across days is unverified.** On 2026-12-03 the user chose to skip the next-day repeat for now. LC-01's table is the baseline. A later check should repeat the same request and confirm that all 11 `id` and `tcgplayer_id` pairs match. LC-02's OP12-031 rows can serve as a second baseline.

---

## LC-02: TCG API Free, OP12-031 by number and "Tashigi" by name

- **Date:** 2026-12-03, at 21:33–21:35 UTC
- **Provider / plan:** TCG API (tcgapi.dev), Free plan. The key came from the local `.env` (`TCGAPI_KEY`) and was not printed or logged.
- **Which §9.1 steps this covers:** step 1 and step 2 for OP12-031, and step 4 (name search). The user expected OP12-031 to be Tashigi. As in LC-01, nobody recorded which printing the user owns before the search.

### A. Number search: `GET /v1/search?q=OP12-031&game=one-piece-card-game&page=1`

The request returned HTTP 200 in 1.16 s, with 6 rows on one page (`meta.total` 6, `has_more` false). **The name is confirmed:** every row is "Tashigi", number OP12-031, rarity R. **Pricing came in the same response,** in the same fields as LC-01. No price request was needed.

| `id` | `tcgplayer_id` | `name` | Set | Printing | `market_price` | `market_price_as_of` |
|---|---|---|---|---|---|---|
| 705915 | 643760 | Tashigi | Legacy of the Master | Foil | $0.16 | 2026-12-03 |
| 705982 | 643761 | Tashigi (Alternate Art) | Legacy of the Master | Foil | $17.52 | 2026-12-03 |
| 2164235 | 706321 | Tashigi | ST-32: Starter Deck 32 GREEN Roronoa Zoro | Normal | $0.09 | 2026-12-03 |
| 686072 | 656646 | Tashigi (Zoro Deck) | Learn Together Deck Set | Normal | $0.21 | 2026-12-03 |
| 746413 | 657112 | Tashigi (Store Treasure Cup 2025) | One Piece Promotion Cards | Foil | $24.86 | 2026-12-03 |
| 747284 | 657114 | Tashigi (Treasure Cup 2025) | One Piece Promotion Cards | Foil | $80.00 | 2026-12-03 |

For the Treasure Cup 2025 row, `low_price` ($99.99) and `median_price` ($1,863.97) are both above `market_price`. Those are thin-listing figures (3 listings), which is another reason to show only `market_price`.

**Findings**

1. **The regular and the parallel came back separately (pass).** They have different `id`, `tcgplayer_id`, price and image. TCG API labels this parallel **"(Alternate Art)"**, not "(Parallel)" as in LC-01. The app must not look for one fixed suffix to spot a parallel.
2. **Two rows have the exact same `name`, "Tashigi".** These are the Legacy of the Master original (705915) and the ST-32 starter deck reprint (2164235). They also share the number and rarity, and their artwork is the same (see C). Only `set_name`, `printing` (Foil vs. Normal) and the IDs tell them apart. **The candidate list must show `set_name`** beside the name, or a collector can't pick the right one.
3. All 6 rows had a market price dated 2026-12-03.

### B. Name search: `GET /v1/search?q=Tashigi&game=one-piece-card-game&page=1`

The request returned HTTP 200 in 0.97 s, with 38 rows on one page (`meta.total` 38, `per_page` 50, `has_more` false).

- **OP12-031 appears (pass).** All 6 rows from A came back, with the same `id` values.
- **The name search also returned Tashigi cards with other numbers.** There were 32 rows across 9 other numbers: ST19-003, ST06-006, OP11-007, OP02-105, EB03-018, OP10-032, OP06-050, OP14-029 and EB05-015. Two of those rows are a different card that contains the name, "Smoker & Tashigi" (EB04-003).
- The rows are sorted by name and then grouped loosely by suffix, not by number. To find one card, a name search needs a number or set filter, or the app has to group rows by number.
- **The name search also showed more labels.** Other numbers use "(Parallel)", "(Alternate Art)", "(SP)", "(Box Topper)" and "(Reprint)" in the name. One reprint keeps an older number in a newer set: OP06-050 "Tashigi (SP)" is in *Legacy of the Master*. This confirms that set and number don't map one-to-one.
- 4 of 38 rows had no market price (`null`), the same pattern as LC-01.

### C. Image check (TCGplayer CDN, not TCG API requests)

| `tcgplayer_id` | Printing | Load result | Artwork |
|---|---|---|---|
| 643760 | Regular (Legacy of the Master) | HTTP 200, `image/jpeg`, 400×400 frame, 31 KB | Standard green card frame. Tashigi has blue hair and red-framed glasses, swings her sword to the left in rain and wind, and wears a purple coat. |
| 643761 | Alternate Art (Legacy of the Master) | HTTP 200, `image/jpeg`, 37 KB | Full-art illustration that runs past the frame. Tashigi holds her katana upright in front of her face, with the glasses pushed up on her forehead, in a lighter, sketch-like palette. It is clearly different from the regular. |
| 706321 | ST-32 reprint (checked for finding A2) | HTTP 200, `image/jpeg`, 33 KB | **Looks identical to 643760.** It is the same artwork and frame, and it shows no visible set marker at 400 px. |

- **The images carry a large "SAMPLE" watermark.** These are TCGplayer stock product images. Showing them in the app needs that in mind, and hotlinking is still an open question (LC-01 finding 7).
- **The image alone can't separate the original from the same-art reprint.** The collector's confirmation step needs the set name, and the foil or normal printing.

### Requests used

| Check | API requests |
|---|---|
| LC-01: OP07-109 number search | 1 |
| LC-02 A: OP12-031 number search | 1 |
| LC-02 B: "Tashigi" name search (1 page) | 1 |
| **Total on 2026-12-03** | **3 of 100** (`X-RateLimit-Remaining` showed 97 after the last call) |

The image downloads went to `product-images.tcgplayer.com` and don't count against TCG API's quota.

---

## LC-03: Grok `grok-4.3` vision read, then TCG API search (photo P-01)

- **Date:** 2026-12-03
- **Photo P-01:** a PNG the user supplied, 455×642 px, 735 KB. It is kept outside the repo and was not committed. **Its true printing was not recorded before the test.** The user will confirm it from the candidates below.
- **Method:** a temporary Python script outside the repo read `XAI_API_KEY` and `TCGAPI_KEY` from the local `.env`. Neither key was printed or logged, and neither was the image payload.
  - Grok received only the PNG bytes as a base64 `data:image/png` URL. It did not get the filename or the expected card.
  - The script used the stateless `POST https://api.x.ai/v1/chat/completions` call with `store: false` and `temperature: 0`.
  - The image part had `detail: "high"`.
  - `response_format` was a strict `json_schema` built from the §3.4 fields, plus an `unreadable_fields` list.
  - The prompt said the photo should show a One Piece Card Game card. It asked Grok to report the name and number as printed, and to return `null` with low confidence, listing the field, instead of guessing.

### Step 1: model check

`GET https://api.x.ai/v1/language-models/grok-4.3` returned HTTP 200 in 0.21 s. The response gave the id `grok-4.3` (alias `grok-4.3-latest`), `input_modalities` ["text", "image"] and `output_modalities` ["text"]. **`grok-4.3` is available to the account and accepts image input,** so no other model was needed.

### Step 2: vision read

The request returned HTTP 200 in **16.26 s**, with `finish_reason` "stop" and `model` "grok-4.3". **Structured output worked with image input**, which closes the gap in §3.5 and §6.2. The response matched the schema exactly:

```json
{
  "readable": true,
  "unreadable_reason": null,
  "card_number": "OP07-109",
  "card_number_confidence": "high",
  "name": "Monkey.D.Luffy",
  "name_confidence": "high",
  "rarity_mark": null,
  "colors": ["Red"],
  "parallel_hints": [],
  "language": "English",
  "in_sleeve_or_toploader": false,
  "unreadable_fields": []
}
```

**Token usage, from the response's `usage` field:**

| Field | Tokens |
|---|---|
| `prompt_tokens` | 932 (text 615, **image 317**, cached 128) |
| `completion_tokens` | 71 |
| `reasoning_tokens` | **842** (billed as output) |
| `total_tokens` | 1,845 |
| `cost_in_usd_ticks` | 33,131,000, about **$0.0033** |

The cost figure was checked by hand: (804 uncached × $1.25 + 128 cached × $0.20 + 913 output × $2.50) per 1M ≈ $0.00331. Most of the cost is hidden reasoning tokens, not the image. At 455×642 px, the image cost only 317 tokens.

**Observations**

- The name and number are plausible, and TCG API confirms that OP07-109 is Monkey.D.Luffy. **The exact printing is still unconfirmed** until the user checks it.
- `rarity_mark` came back `null`, but `unreadable_fields` was empty. The model didn't follow the "list each unreadable field" instruction for rarity, so the app shouldn't rely on `unreadable_fields` alone.
- `parallel_hints` was empty, so it gave no help ranking the 11 candidates.
- 16 s is slow for an upload form. The app should show a progress state, and whether a lower reasoning setting cuts latency and cost is worth testing.

### Step 3: TCG API search with the number Grok read

`GET /v1/search?q=OP07-109&game=one-piece-card-game&page=1` returned HTTP 200 in 1.17 s, with 11 rows on one page. These are **the same 11 `id` and `tcgplayer_id` pairs as LC-01**, though that was the same day, so it doesn't count as the next-day stability check. Prices also matched LC-01.

| `id` | `tcgplayer_id` | Name | Set | Rarity | Finish |
|---|---|---|---|---|---|
| 703552 | 545907 | Monkey.D.Luffy (109) | 500 Years in the Future | SR | Foil |
| 703664 | 545908 | Monkey.D.Luffy (109) (Parallel) | 500 Years in the Future | SR | Foil |
| 734091 | 656217 | Monkey.D.Luffy - OP07-109 (Reprint) | Premium Booster -The Best- Vol. 2 | SR | Foil |
| 704647 | 564551 | Monkey.D.Luffy (TR) | Two Legends | TR | Foil |
| 746138 | 650706 | Monkey.D.Luffy (Illustration Box Vol.3) | One Piece Promotion Cards | SR | Foil |
| 747759 | 579983 | Monkey.D.Luffy (CS 2024 Event Pack) | One Piece Promotion Cards | SR | Foil |
| 1979802 | 649657 | Monkey.D.Luffy (CS 25-26 Finalist Card Set 1) | One Piece Promotion Cards | SR | Foil |
| 747978 | 649673 | Monkey.D.Luffy (CS 25-26 Top Player Pack) | One Piece Promotion Cards | SR | Foil |
| 748152 | 619592 | Monkey.D.Luffy (Championship 2024 World Final 1st Place) | One Piece Promotion Cards | SR | Normal |
| 748046 | 619591 | Monkey.D.Luffy (Championship 2024 World Final 2nd Place) | One Piece Promotion Cards | SR | Normal |
| 748174 | 619590 | Monkey.D.Luffy (Championship 2024 World Final 3rd Place) | One Piece Promotion Cards | SR | Normal |

**Result: PASS.** On 2026-12-03 the user confirmed that P-01 is **#4, Monkey.D.Luffy (TR), Two Legends**, with `id` 704647 and `tcgplayer_id` 564551. That exact variant appeared among the 11 candidates for the number Grok read.

- **Grok missed the TR mark.** It returned `rarity_mark: null`, while the catalog row's rarity is TR. Its `colors` and `parallel_hints` didn't identify the TR printing either. If the app had filtered by Grok's rarity, it would have dropped the correct row.

**Design decision (user, 2026-12-03):**
1. Use the card number Grok reads to find candidates in TCG API.
2. Show the catalog's printing details for each candidate: name with suffix, set, rarity, finish and image.
3. Require the collector to confirm the exact version.

Grok's rarity and color guesses **must not filter out any candidates**. At most they may help rank them, as §7.1 already says.

### Requests used in LC-03

| Provider | Requests | Detail |
|---|---|---|
| xAI | 2 | 1 model check (no tokens) and 1 chat completion (1,845 tokens, about $0.0033) |
| TCG API | 1 | OP07-109 search. Today's running total is **4 of 100** (`X-RateLimit-Remaining` 96) |

---

## LC-04: Grok `grok-4.3` + TCG API, four-photo batch (P-02 to P-05)

- **Date:** 2026-12-03
- **Method:** the LC-03 script, with the same model (`grok-4.3`), prompt, schema, `detail: "high"`, `temperature: 0` and `store: false`. One change: the `data:` URL's MIME type now comes from the file's signature, because one file's extension didn't match its contents.
  - Each photo got one independent request. Grok received only the image, with no filename, expected name, number or printing.
  - The keys and image payloads were kept out of the terminal output and logs.
  - The model check ran once, before P-02, and confirmed `grok-4.3` with `input_modalities` ["text", "image"]. It was skipped for P-03 to P-05.
- **Lookups:** each number Grok returned was searched in TCG API **exactly as returned**. No photo in the batch repeated another's number, so no lookup was reused. P-03 and P-05 repeat numbers from LC-02 and LC-03, and were searched again anyway.
- **Photos:** all four are kept outside the repo. Each opened locally with Pillow before it was sent.

| Case | Photo | Format sent | Size | Notes |
|---|---|---|---|---|
| P-02 | glare photo | JPEG, 1200×1200 | 396 KB | — |
| P-03 | clear photo | PNG, 455×642 | 735 KB | Same size and dimensions as P-01 (LC-03). Likely the same image, but this couldn't be confirmed by hash because the LC-03 copy has moved. |
| P-04 | clear photo | **PNG** (the file's extension is `.jpg`), 600×838 | 241 KB | Sent as `image/png` to match its real contents |
| P-05 | clear photo | **WebP**, 286×400 | 33 KB | **No conversion.** It was sent as `image/webp`, which Grok accepted. |

### Grok readings

| Case | `card_number` returned | Conf. | `name` returned | Conf. | `rarity_mark` | Other fields | Time | Tokens (prompt / image / output / reasoning / total) | Cost |
|---|---|---|---|---|---|---|---|---|---|
| P-02 (glare) | **"OP05-119 R2"** | high | **モンキー・D・ルフィ** (Japanese) | high | R | language Japanese, `in_sleeve_or_toploader` true, `parallel_hints` [foil, holo effects, special illustration] | 13.46 s | 2,061 / 1,446 / 120 / 1,134 / 3,315 | $0.0056 |
| P-03 | "OP07-109" | high | Monkey.D.Luffy | high | null | English, no hints. **Identical to P-01's reading.** | 14.20 s | 932 / 317 / 71 / 967 / 1,970 | $0.0028 |
| P-04 | **"OP01-016 R 1"** | high | Nami | high | R | English, no hints | 8.08 s | 1,130 / 515 / 72 / 698 / 1,900 | $0.0029 |
| P-05 | "OP12-031" | high | Tashigi | high | R | English, color Green, no hints | 10.13 s | 734 / 119 / 103 / 815 / 1,652 | $0.0028 |

Costs come from the response's `cost_in_usd_ticks` (10⁻¹⁰ USD per tick). The four reads together cost about **$0.0141**. Every result had `readable` true and an empty `unreadable_fields`.

### TCG API lookups (exactly the returned number)

| Case | Query sent | Result |
|---|---|---|
| P-02 | `OP05-119 R2` | HTTP 200, **0 rows** |
| P-03 | `OP07-109` | HTTP 200, 11 rows. **The same `id` values as LC-01 and LC-03** (see the LC-03 table) |
| P-04 | `OP01-016 R 1` | HTTP 200, **0 rows** |
| P-05 | `OP12-031` | HTTP 200, 6 rows. **The same `id` values as LC-02 A** (see the LC-02 table) |

**P-05 candidates (OP12-031):**

| `id` | `tcgplayer_id` | Name | Set | Finish |
|---|---|---|---|---|
| 705915 | 643760 | Tashigi | Legacy of the Master | Foil |
| 705982 | 643761 | Tashigi (Alternate Art) | Legacy of the Master | Foil |
| 2164235 | 706321 | Tashigi | ST-32: Starter Deck 32 GREEN Roronoa Zoro | Normal |
| 686072 | 656646 | Tashigi (Zoro Deck) | Learn Together Deck Set | Normal |
| 746413 | 657112 | Tashigi (Store Treasure Cup 2025) | One Piece Promotion Cards | Foil |
| 747284 | 657114 | Tashigi (Treasure Cup 2025) | One Piece Promotion Cards | Foil |

**P-03 candidates (OP07-109):** these are the same 11 rows as LC-03. If P-03 is the same card as P-01, the expected match is 704647, Monkey.D.Luffy (TR), Two Legends.

### Results

**Clear images (P-03, P-04, P-05):**

| Case | Number read | Candidates surfaced? | Exact printing pass/fail |
|---|---|---|---|
| P-03 | OP07-109 | Yes, 11 | **PASS.** On 2026-12-03 the user confirmed it is 704647, Monkey.D.Luffy (TR), Two Legends, which was among the candidates. |
| P-04 | "OP01-016 R 1" | **No.** 0 rows, because the extra text broke the search | **Fail (search didn't surface it).** The printing still needs the user's confirmation. |
| P-05 | OP12-031 | Yes, 6 | **PASS.** On 2026-12-03 the user confirmed it is 705982, Tashigi (Alternate Art), Legacy of the Master, Foil, which was among the candidates. Grok returned `parallel_hints: []` for this alternate art, so it gave no sign of the special printing. |

**Glare image (P-02), reported separately:**

| Case | Number read | Candidates surfaced? | Exact printing pass/fail |
|---|---|---|---|
| P-02 | "OP05-119 R2" (high confidence despite glare) | **No.** 0 rows | **Fail (search didn't surface it).** The user must confirm the true card. Grok did not flag glare: `readable` true, `unreadable_reason` null. |

### Findings

1. **Grok sometimes returns more than the card number** in `card_number`. It added the rarity and a trailing digit ("OP05-119 R2", "OP01-016 R 1"), and the exact-text search then returned nothing. This happened in 2 of 4 photos.
   - **App implication:** pull out the card-number pattern (for example `[A-Z]{2,3}\d{0,2}-\d{3}`) from Grok's text before searching. Also tighten the schema with a `pattern` on `card_number`, if xAI's strict schema supports it.
   - Whether the cleaned numbers (OP05-119, OP01-016) surface the right cards was **not tested**. The batch used only the exact returned text, as instructed.
2. **The glare photo was read as a Japanese card in a sleeve or toploader.** It is the only non-English reading so far. TCG API's catalog comes from TCGplayer, which lists English printings, so a Japanese printing may not be in it even with a clean number. This is untested.
3. **Grok gave "high" confidence on every field, every time,** including the glare photo and both malformed numbers. Its self-reported confidence did not predict search failure, so the app should not rely on it to skip the confirmation step.
4. **P-03 was repeatable:** its output was identical to P-01. Most of the prompt was cached the second time (896 cached prompt tokens), so it cost $0.0028 against $0.0033.
5. **Image tokens scale with resolution:** 119 tokens at 286×400, 317 at 455×642, 515 at 600×838 and 1,446 at 1200×1200. Reasoning tokens (698–1,134) still cost more than the image in every case. Latency was 8–14 s.
6. **WebP and a mislabelled PNG both worked** when sent with their true MIME type. Neither needed conversion.
7. **Same-day ID repeat:** the OP07-109 and OP12-031 searches returned the same IDs as LC-01 and LC-02 A. **Stability across days is still unverified.**

### Requests used in LC-04

| Provider | Requests | Detail |
|---|---|---|
| xAI | 5 | 1 model check, plus 4 chat completions totalling 8,837 tokens, about $0.0141 |
| TCG API | 4 | One search per photo. **Today's running total: 8 of 100** (`X-RateLimit-Remaining` 92) |

**Today's totals, LC-01 to LC-04:** 8 TCG API requests, and 7 xAI requests (2 model checks and 5 vision reads, about $0.0174).

---

## LC-04a: follow-up with cleaned card codes (P-02 and P-04)

- **Date:** 2026-12-03
- **Scope:** LC-04's original results above stand unchanged. This follow-up reuses the **existing** Grok outputs from LC-04, with no new Grok requests. It pulls the card code out of each `card_number` and runs one TCG API search per cleaned code.
- **Ground truth (from the user):** P-04 is the **Nami parallel from Romance Dawn**. P-02 is a **Japanese Monkey.D.Luffy Secret Rare**.

### Step 1: card-code extraction

The script applied the pattern `\b(?:OP|ST|EB|PRB|P)\d{0,2}-\d{3}\b` to each saved `card_number` and removed duplicate matches. This ran locally, with no API calls.

| Case | Grok `card_number` | Codes found | Extraction result |
|---|---|---|---|
| P-02 (glare) | "OP05-119 R2" | OP05-119 | **Pass.** Exactly one code |
| P-03 | "OP07-109" | OP07-109 | Pass (no change) |
| P-04 | "OP01-016 R 1" | OP01-016 | **Pass.** Exactly one code |
| P-05 | "OP12-031" | OP12-031 | Pass (no change) |

**Rule (user decision, 2026-12-03):** if a future scan contains **more than one valid card code**, the app asks the collector which one to search. It never picks one itself. If there are no codes, the app falls back to manual search by name or number.

### Step 2: TCG API search with the cleaned codes

**P-04, `GET /v1/search?q=OP01-016&game=one-piece-card-game&page=1`:** HTTP 200 in 0.97 s, with 12 rows (`has_more` false).

| `id` | `tcgplayer_id` | Name | Set | Rarity | Finish | `market_price` (2026-12-03) |
|---|---|---|---|---|---|---|
| 704952 | 454534 | Nami | Romance Dawn | R | Foil | $2.61 |
| **705293** | **454536** | **Nami (Parallel)** | **Romance Dawn** | R | Foil | $473.44 |
| 677228 | 602796 | Nami | One Piece Demo Deck Cards | R | Normal | $1.98 |
| 2164166 | 706310 | Nami | ST-31: Starter Deck 31 RED Monkey.D.Luffy | R | Normal | $0.47 |
| 686041 | 656656 | Nami - OP01-016 (Luffy Deck) | Learn Together Deck Set | R | Normal | $0.56 |
| 732069 | 587966 | Nami (OP01-016) (Manga) | Premium Booster -The Best- | R | Foil | $1,985.18 |
| 706658 | 527035 | Nami (SP) | Awakening of the New Era | R | Foil | $506.55 |
| 2322847 | 712884 | Nami (OP01-016) (SP) | Extra Booster: One Piece Heroine's Edition Vol. 2 | R | Foil | $264.26 |
| 747377 | 557286 | Nami (English Version 1st Anniversary Set) | One Piece Promotion Cards | R | Foil | $339.47 |
| 746315 | 523775 | Nami (Gift Collection 2023) | One Piece Promotion Cards | R | Foil | $56.11 |
| 746582 | 485265 | Nami - OP01-016 (Alternate Art) | One Piece Promotion Cards | PR | Foil | $62.24 |
| 746146 | 527619 | Nami - OP01-016 (Ultra Deck: The Three Captains) | One Piece Promotion Cards | R | Foil | $3.22 |

**P-02, `GET /v1/search?q=OP05-119&game=one-piece-card-game&page=1`:** HTTP 200 in 0.98 s, with 10 rows (`has_more` false).

| `id` | `tcgplayer_id` | Name | Set | Rarity | Finish | `market_price` (2026-12-03) |
|---|---|---|---|---|---|---|
| 706354 | 527024 | Monkey.D.Luffy (119) | Awakening of the New Era | SEC | Foil | $25.70 |
| 706562 | 530122 | Monkey.D.Luffy (119) (Alternate Art) | Awakening of the New Era | SEC | Foil | $147.31 |
| 706663 | 527026 | Monkey.D.Luffy (119) (Alternate Art) (Manga) | Awakening of the New Era | SEC | Normal | null |
| 747190 | 635479 | Monkey.D.Luffy (119) (English Version 2nd Anniversary Set) | One Piece Promotion Cards | SEC | Foil | $68.76 |
| 707095 | 632503 | Monkey.D.Luffy (119) (SP) | A Fist of Divine Speed | SEC | Foil | $5,624.99 |
| 707096 | 632504 | Monkey.D.Luffy (119) (SP) (Gold) | A Fist of Divine Speed | SEC | Foil | $13,000.00 |
| 732075 | 586960 | Monkey.D.Luffy (OP05-119) (Alternate Art) | Premium Booster -The Best- | SEC | Foil | $218.35 |
| 732164 | 587963 | Monkey.D.Luffy (OP05-119) (Manga) | Premium Booster -The Best- | SEC | Foil | null |
| 731660 | 594325 | Monkey.D.Luffy (OP05-119) (Reprint) | Premium Booster -The Best- | SEC | Foil | $28.10 |
| 708873 | 596915 | Monkey.D.Luffy (Wanted Poster) | Emperors in the New World | SEC | Foil | $586.98 |

### Step 3: exact-printing match (recorded separately from extraction)

| Case | Card code extraction | Candidates surfaced | Exact printing in candidates? | Result |
|---|---|---|---|---|
| P-04 (clear) | Pass (OP01-016) | Yes, 12 | **Yes:** 705293, Nami (Parallel), Romance Dawn | **PASS** after cleaning. LC-04's original exact-text result (fail, 0 rows) still stands. |
| P-02 (glare) | Pass (OP05-119) | Yes, 10 SEC rows | **No.** None of the rows is labelled Japanese, and the rows have no language field. The names point to TCGplayer's English catalog, for example "(English Version 2nd Anniversary Set)". | **Code recognition: PASS. Exact printing: missing from results.** The Japanese printing isn't among the `one-piece-card-game` results. This was recorded as a catalog gap, not a vision or search failure (user decision, 2026-12-03). |

### Findings

1. **Cleaning the code fixed both search failures.** The exact Grok text returned 0 rows for both. The cleaned codes returned 12 and 10 rows. The app must pull out the code before searching, and must ask the collector to choose when more than one code is found.
2. **The Nami parallel is a separate row with its own price.** Its `id` is 705293, and it costs $473.44 against $2.61 for the regular, 704952. Both share rarity R and finish Foil, so only the name suffix and the image separate them (as in LC-01 finding 4).
3. **Grok gave no sign of the Nami parallel.** It returned `parallel_hints: []` and `rarity_mark` "R". This confirms the LC-03 decision that Grok's hints never filter candidates.
4. **The Japanese printing wasn't in the results for OP05-119.** A collector with that card would see only English candidates.

   **Decisions (user, 2026-12-03):**
   - **The card-code cleanup rule stays.**
   - **The first version covers English printings only.**
   - **If the correct printing isn't listed,** the app offers manual search by name or number. The collector must confirm an exact catalog match before anything is saved.
   - **Broader Japanese catalog coverage is unverified.** That covers other cards and any separate Japanese game slug. This test showed only that one Japanese printing was absent from one search.
5. P-02's "special illustration" hint is unconfirmed. The user said only "Secret Rare", without naming the artwork, and no English row was chosen for comparison.

### Requests used in LC-04a

| Provider | Requests |
|---|---|
| xAI | **0.** The saved LC-04 outputs were reused. |
| TCG API | **2** (OP01-016 and OP05-119). **Today's running total: 10 of 100** (`X-RateLimit-Remaining` 90) |

---

## LC-05: the app's first live TCG API search (OP07-109), blocked by Cloudflare, then fixed

- **Date:** 2026-12-07 local (2026-12-08 01:14 UTC for the diagnostic requests).
- **Setup:** `.env` set to `CATALOG_PROVIDER=tcgapi` and `PRICING_PROVIDER=tcgapi`, with `VISION_PROVIDER` left on demo. `TCGAPI_KEY` was confirmed present (not empty, not the placeholder) by its length only. The key was never printed or logged.
- **Card:** OP07-109, the Monkey.D.Luffy (TR) printing the user owns, previously matched to ID 704647.

### What the user saw

On a fresh non-demo account, a manual search for OP07-109 showed "The catalog returned HTTP 403. Try again later."

### Diagnosis

The app's request matched LC-01/LC-04 in every way but one:

| | App (`TcgApiCatalogProvider`, before the fix) | LC-01 to LC-04a script |
|---|---|---|
| Endpoint | `GET https://api.tcgapi.dev/v1/search` | same |
| Query | `q=OP07-109&game=one-piece-card-game&page=1` | same |
| Authentication | `X-API-Key` header | same |
| `Accept` | `application/json` | same |
| `User-Agent` | not set, so urllib sent its default `Python-urllib/3.x` | `card-tracker-live-check` |

The LC notes above didn't record the `User-Agent`. It was found in the original LC script.

Two diagnostic requests were sent from a script outside the repo. They differed only in `User-Agent`, and the key was redacted from all output.

- **A, sent as the app sent it:** HTTP 403 from Cloudflare (`Server: cloudflare`, ray `a667e964ba4052e4`). The sanitized body read:
  - `"title":"Error 1010: Access denied"`, with `"error_code":1010` and `"error_name":"browser_signature_banned"`;
  - "The site owner has blocked access based on your browser's signature.";
  - `"retryable":false` and "Do not retry. Your user-agent has been banned…".

  The request was stopped before it reached TCG API, so the key was not the problem and no quota was used.
- **B, the same request with `User-Agent: card-tracker-live-check`:** HTTP 200, 11 rows, and `704647` appeared in the response. `X-RateLimit-Remaining` was 99, resetting at 2026-12-09 00:00 UTC.

**Requests used: 1 counted (B).** A and the user's browser search were blocked by Cloudflare.

### What TCG API documents about `User-Agent`

Checked 2026-12-07:
- **The docs say nothing about it.** Neither `User-Agent`, Cloudflare nor blocked clients appear in the [introduction](https://tcgapi.dev/introduction/), [authentication](https://tcgapi.dev/authentication/), [quick start](https://tcgapi.dev/quickstart/), [errors](https://tcgapi.dev/guides/errors/) or [rate limits](https://tcgapi.dev/guides/rate-limits/) pages. Their examples set only `X-API-Key`.
- **The official SDKs accept one from the caller.** The [Python SDK](https://github.com/gordy-ftw/tcgapi-python) (`tcgapi/_transport.py`) and the [JS SDK](https://github.com/gordy-ftw/tcgapi-js) (`src/client.ts`) both send a `User-Agent` only when the caller supplies one, and set no format.
- **So:** a caller-chosen `User-Agent` is supported, but no format is specified. The app uses the standard product/version form, `card-tracker/1.0`, which carries nothing personal.
- **Not yet asked:** the format question and the Ray ID could go to TCG API support. The footer's "Support" link is a Cloudflare-obfuscated email address, which would need confirming first.

### Fix (in the app)

- **Requests:** `TcgApiCatalogProvider` now sends `User-Agent: card-tracker/1.0`. Live pricing refreshes use the same client. The key is sent only in `X-API-Key`. The Grok client is unchanged.
- **401 and 403 now raise `ProviderRejected`,** which is not retryable:
  - **HTTP 401:** "TCG API rejected the API key (HTTP 401). Check TCGAPI_KEY in .env, then restart the server."
  - **HTTP 403:** "TCG API refused the request (HTTP 403, Cloudflare error 1010). Trying again won't help…"
  - **Pages** leave out "Try again later" for these.
  - **The server log** records only the status, Cloudflare's error code and the ray ID, each checked against a strict pattern. It never records the key or the response body.
  - **A refused price refresh** shows its reason, keeps the last price and still waits 15 minutes.
- **HTTP 429 is unchanged.**
- **Tests:** the outgoing headers for both catalog search and pricing, the 401 and 403 messages and log contents, and the search page's wording. With the `User-Agent` line removed, both header tests fail.

### End-to-end browser check

**Passed (2026-12-08).** After the fix and a server restart, the user searched OP07-109 in the browser on a fresh non-demo account. The user reported:

- **Search:** 11 printings.
- **Saved:** Monkey.D.Luffy (TR) from Two Legends, Ungraded, quantity 1.
- **My Collection:** $117.40 via TCG API as of 2026-12-08, with no Demo badge.
- **Artwork:** the placeholder, as expected.

A read-only database check then confirmed the save:

- **Card variant:** `provider_id` **704647**, `tcgplayer_id` 564551, name "Monkey.D.Luffy (TR)", set "OP08: Two Legends", rarity TR, finish Foil, not demo.
- **Collection entry:** one, held by the non-demo collector, Ungraded, quantity 1.
- **Price estimate:** Ungraded, $117.40, as of 2026-12-08, source `tcgapi`, not demo.

**Requests used:** 2 counted today, diagnostic B and the user's search. The confirmed card's price came from the search response, so saving it made no extra request.

**ID stability (partial §9.1 step 3):** printing 704647 is the ID the user matched on 2026-12-03, and it came back unchanged on 2026-12-08. This covers one ID only, not the full LC-01/LC-02 rerun.

**Live artwork:** kept as a separate follow-up. Placeholders stay.

---

## LC-06: reference images and product pages for OP07-109's regular, Parallel and TR printings

- **Date:** 2026-12-07 local.
- **Question:** can search results show a reference image for each exact printing, and may they? If not, can they link to each printing's product page instead?
- **TCG API requests used: 0.** The image URLs came from saved data. The image and product-page requests below went to TCGplayer, not TCG API, and needed no key.

### A. Image URLs: distinct per printing (pass)

| Printing | Provider `id` | `tcgplayer_id` | `image_url` | Source |
|---|---|---|---|---|
| Monkey.D.Luffy (109), regular | 703552 | 545907 | `https://product-images.tcgplayer.com/fit-in/400x400/545907.jpg` | LC-01 pattern; the test fixtures |
| Monkey.D.Luffy (109) (Parallel) | 703664 | 545908 | `…/545908.jpg` | LC-01 pattern; the test fixtures |
| Monkey.D.Luffy (TR) | 704647 | 564551 | `…/564551.jpg` | The `CardVariant` row saved from LC-05's live search (read-only database check) |

LC-01 recorded that every `image_url` is keyed by `tcgplayer_id`. Each printing has its own `tcgplayer_id`, so each has its own image URL.

### B. Do the pictures match the printings? (pass on what's visible)

All three images were downloaded once (HTTP 200, JPEG, 40–45 KB each) and viewed. They are not kept in the repo.

- **545907, regular:** cartoon-style artwork of Luffy grinning and pointing at the viewer, with a pastel background. OP07-109, SR. **No watermark.**
- **545908, Parallel:** different artwork, with a large red fist in the foreground. OP07-109, SR. Large **"SAMPLE"** watermark.
- **564551, TR:** different again, Luffy in a red jumpsuit against an Egghead skyline, with a small **"TR"** mark beside the card number. Large **"SAMPLE"** watermark.

The three images are different artwork and agree with each row's name and rarity. **Not checked against Bandai's official card list:** the list loaded only OP-18 cards, so OP07-109 couldn't be found there. The user's own TR copy is the quickest independent check. **Watermarking is inconsistent:** the regular image has none, while the Parallel and TR images do.

### C. Who hosts the images

`product-images.tcgplayer.com`, owned by TCGplayer and served through Amazon CloudFront (`Server: CloudFront`, `Cache-Control: max-age=31536000,public`). TCG API's [Cards reference](https://tcgapi.dev/api/cards/) shows a different TCGplayer hostname in its example (`tcgplayer-cdn.tcgplayer.com/product/...`), so the image host isn't guaranteed to stay the same.

### D. Terms for embedding and caching (checked 2026-12-07)

- **TCG API** ([licensing](https://tcgapi.dev/legal/licensing/), updated 2026-12-02; [terms](https://tcgapi.dev/legal/terms/), updated 2026-11-10):
  - "we do not and cannot grant you rights to the artwork itself."
  - Displaying card images "is common industry practice, but it's your responsibility to assess".
  - "you can build on our pricing data without displaying images at all."
  - Caching covers "API responses" during an active subscription. Storing the `image_url` string fits that rule. Hotlinking and storing image files are not addressed.
  - "Don't state or imply that TCG API, TCGPlayer, or any game publisher endorses or is affiliated with your product."
- **TCGplayer:**
  - **Couldn't be read directly:** www.tcgplayer.com loads its text with JavaScript, and help.tcgplayer.com returned HTTP 403 to the fetch tool.
  - **A search summary only (unverified wording):** the [Terms of Service](https://help.tcgplayer.com/hc/en-us/articles/205004918-Terms-of-Service) (last updated 2023-09-27) treat site graphics and card databases as TCGplayer's property, needing written permission for use elsewhere.
  - **Their [API terms](https://help.tcgplayer.com/hc/en-us/articles/360061115874-TCGplayer-API-Terms-Conditions)** apply only to their own API, which isn't taking new developers (research §4).
- **Bandai** ([official site](https://en.onepiece-cardgame.com/) footer): "©Eiichiro Oda/Shueisha … All images, text and data on this website may not be reproduced without permission." No fan-site, app or linking policy was found. The July 2026 [IP notice](https://en.onepiece-cardgame.com/news/02_382.html) covers unauthorized products, not image display.

**Finding:** no source grants permission to display or hotlink the images. The closest wording, from TCGplayer and Bandai, points toward asking first. Storing the image files is the clearest no.

### E. Product pages: does `/product/<tcgplayer_id>` open the exact printing? (pass)

- **`https://www.tcgplayer.com/product/<id>`** returned HTTP 200 with no redirect for all three IDs. The raw HTML is the same JavaScript shell for each, so the product only appears after the page's script runs. The Claude in Chrome extension wasn't connected, so this session couldn't check the page in a browser.
- **TCGplayer's product-details endpoint,** `https://mp-search-api.tcgplayer.com/v2/product/<id>/details`, is the one the product page loads its data from. It's undocumented, so it was used only for this check and isn't used by the app:

  | `tcgplayer_id` | `productName` | `setName` | Number | Rarity |
  |---|---|---|---|---|
  | 545907 | Monkey.D.Luffy (109) | OP07: 500 Years in the Future | OP07-109 | SR |
  | 545908 | Monkey.D.Luffy (109) (Parallel) | OP07: 500 Years in the Future | OP07-109 | SR |
  | 564551 | Monkey.D.Luffy (TR) | OP08: Two Legends | OP07-109 | TR |

  Each ID matches its catalog row exactly.
- **Browser check by the user:** passed (2026-12-07). See [the verification notes](../verification/post-v1-tcgplayer-link.md).

### Decision (user, 2026-12-07)

- **Placeholders stay.** Embedded thumbnails are a follow-up once display permission is confirmed with TCG API and, ideally, TCGplayer.
- **A "View on TCGplayer" link** goes on each live search result and on the confirm page when the `tcgplayer_id` is valid. It opens in a new tab so the collector can compare artwork and come back to their selection. This is PRD story 92.

---

## LC-07: optional live thumbnails across card numbers

- **Date:** 2026-12-08 local.
- **Question:** with `LIVE_CARD_THUMBNAILS` on, does every printing a TCG API search returns get its own working thumbnail on the search results and confirm pages, for a card number that was never tested before as well as OP07-109?
- **Why:** the user asked for an opt-in thumbnail mode, off by default, for grading (PRD story 93). Display permission is still unconfirmed (LC-06), which is why it is off by default.
- **Method:** a script run through `manage.py shell` signed in a throwaway collector inside a database transaction, turned the setting on for the run only, and requested the real search page for each number and the confirm page for OP07-109's TR. It read the `<img>` tags from the HTML and fetched each image URL into memory to check its status and type, then discarded it. The transaction was rolled back, and the throwaway account was confirmed gone afterwards. No image was written to disk.
- **TCG API requests used: 3.** The first run read the page context outside the test runner, where Django doesn't record it, so it saw no results; it was rerun after calling `setup_test_environment()`. The key was never printed.

### Results

| Search | Printings | Thumbnails on the page | Image URLs |
|---|---|---|---|
| OP07-109 | 11 | 11, one per printing, all different | all HTTP 200, `image/jpeg`, 39–50 KB, no redirect |
| OP01-120 (Shanks, not tested before) | 7 | 7, one per printing, all different | all HTTP 200, `image/jpeg`, 34–41 KB, no redirect |

- **Each image is the printing's own:** every URL is `product-images.tcgplayer.com/fit-in/400x400/<tcgplayer_id>.jpg` for that row's `tcgplayer_id`, for example 564551 for Monkey.D.Luffy (TR) and 454665 for Shanks (Parallel).
- **Confirm page:** selecting Monkey.D.Luffy (TR) (ID 704647) showed exactly one thumbnail, `…/564551.jpg`, with the alt text "Catalog image of Monkey.D.Luffy (TR), OP07-109".
- **Not checked here:** what the pictures look like on screen, and the fallback when an image fails to load. Both need a browser; see [the verification notes](../verification/post-v1-live-thumbnails.md).

---

## LC-08: the app's own Scan a Card flow, live Grok and TCG API (photo P-01)

- **Date:** 2026-12-08 local.
- **Question:** through the app's real views, not a standalone script, does a live Grok scan of the cropped OP07-109 photo read the right number? Does it show the matching printings, save nothing until Confirm, and then save exactly Monkey.D.Luffy (TR), Two Legends, ID 704647?
- **Photo:** P-01, the user's cropped clear Luffy PNG (455×642). It was kept outside the repo, isn't committed, and its path and bytes appear in no output or note.

### xAI terms review, before the upload

- **Read (HTTP 200, no "last updated" date):** xAI's developer [security FAQ](https://docs.grok.com/developers/faq/security). `docs.x.ai/docs/faq/security` redirects there.
  - **Retention:** "all API requests and responses are stored on our servers (encrypted at rest) for 30 days for auditing purposes in the event of suspected abuse or misuse", then deleted automatically.
  - **Training:** "SpaceXSI never trains on your API inputs or outputs without your explicit permission."
  - **Zero Data Retention:** a team admin can turn it on for the whole team in Team Settings. The FAQ adds: "For most customers, we do not recommend enabling ZDR."
  - **Gaps:** the FAQ says nothing specific about images, never mentions the `store` parameter or stateless chat completions, and names the operator only as "SpaceXSI".
- **Couldn't read (HTTP 403 to automated fetches):** [enterprise terms](https://x.ai/legal/terms-of-service-enterprise), [privacy policy](https://x.ai/legal/privacy-policy), [data processing addendum](https://x.ai/legal/data-processing-addendum) and [enterprise FAQ](https://x.ai/legal/enterprise/faq). `docs.grok.com/developers` returned 404.
- **Decision (user, 2026-12-08):** go ahead with one live scan on the FAQ as it stands. Treat the upload as subject to the default 30-day retention: the app's `store: false` isn't assumed to shorten it, and ZDR wasn't enabled. The binding terms and the operator's legal name are still unconfirmed (PRD open decision 3).

### Method

- **Script:** a scratch script outside the repo set `VISION_PROVIDER=grok` for its own process only; `.env` was not changed. Catalog and pricing were already `tcgapi`. It then used Django's test client against the local development database.
- **Test account:** it created a separate collector, `lc08_scan_check`, with an unusable password and signed in with `force_login`. The account starts with an empty collection.
- **Requests:** it posted the photo to the real Scan a Card form, followed the redirect to the scan results page, opened the confirm page for 704647, and posted Confirm as Ungraded.
- **Other collectors:** before and after each step it compared a hash of every other collector's collection entries. The counts and contents were not printed.
- **Secrets:** the key and photo were never printed, and the output was filtered for key-like strings.
- **Requests used:** 1 xAI chat completion and 1 TCG API search. Token use and cost weren't captured; LC-03 and LC-04 put one read at about $0.003.

### Results

| Step | Result |
|---|---|
| Scan upload | HTTP 302 to the scan results page in **16.89 s**. One code read: **`OP07-109`**, English, not demo. |
| Scan results | HTTP 200, provider "TCG API", **11 printings for OP07-109**, the same 11 as LC-03. Every one appeared on the page, including **704647, Monkey.D.Luffy (TR), OP08: Two Legends, TR, Foil**. |
| After the scan | The test account had **no entries**. Other collectors were unchanged. |
| Confirm page (GET) | HTTP 200 for Monkey.D.Luffy (TR), OP08: Two Legends, 704647. Still **no entries**. |
| Confirm (POST, Ungraded) | HTTP 302 to My Collection, with the message "Added Monkey.D.Luffy (TR) (Ungraded). You now have 1." |
| After Confirm | Exactly one entry: `tcgapi` 704647, Monkey.D.Luffy (TR), OP08: Two Legends, OP07-109, Ungraded, quantity 1. Other collectors were unchanged. |

**Result: PASS.** Grok read OP07-109, the results showed every matching printing without filtering, scanning and opening the confirm page saved nothing, and Confirm saved the exact printing once.

### Limits of what this verified

- **One photo, one run:** the clear, cropped P-01 only. Glare and similar-variant photos weren't rerun through the app; LC-04 covered them with a standalone script.
- **Retention isn't verified:** nothing here shows what xAI keeps. The FAQ's 30 days is assumed. The `x-zero-data-retention` response header wasn't read.
- **Pages, not a browser:** the HTML was checked through Django's test client. Layout, the thumbnails and the TCGplayer link weren't checked; the user's browser check covers those.
- **Shared catalog row:** Confirm refreshes the shared `CardVariant` row for 704647 and its saved price, as every confirm does. That row is catalog data, not anyone's collection.
- **Test account left in place:** `lc08_scan_check` keeps its one copy as evidence. It can't sign in, and an admin can delete it.

### Browser check (user, 2026-12-08)

**Passed.** The user ran the Scan a Card steps in [the verification notes](../verification/post-v1-live-grok-scan.md) with their own test collector and live Grok: "The live scan passed in my browser, and the artwork showed in the right places." This covers the layout, thumbnails and links that the test client couldn't. It was a second xAI request for P-01, which falls under the same 30-day retention.

---

## Still to do for §9.1

- **Japanese coverage (out of scope for the first version):** whether TCG API covers Japanese printings more broadly is unverified. Revisit only if the scope changes.

- **Step 1:** search the user's other chosen numbers. Record which printing each card truly is before searching. So far one regular/parallel pair (OP12-031) and two reprint cases (OP07-109, OP12-031 in ST-32) are covered.
- **Step 3 (deferred):** repeat the LC-01 and LC-02 A searches on a later day and confirm that every `id` is unchanged.
- **Step 5:** run more photos through Grok, including glare and similar-variant cases (§7.1). Only P-01 has been run so far.

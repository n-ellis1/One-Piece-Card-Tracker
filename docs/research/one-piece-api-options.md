# One Piece Card Tracker: vision, catalog and pricing provider research

- **Date researched / sources accessed:** 2026-12-01
- **Scope:** Answers the open questions in `HANDOFF.md` using the criteria from the 2026-12-01 /grill-me entry in `PROMPTS.md` (Q5, Q6, Q7, Q9, Q11, Q14).
- **Method:** Only first-party pages (official docs, pricing pages, terms, privacy pages) are cited. Where a fact could not be found on a primary page, this file says so. Nothing has been tested live yet. No keys were used.
- **Revision (2026-12-01, same day):**
  - TCG API's variant claims now cite its own domain (`tcgapi.dev`). The `tcgapi-site.pages.dev` mirror is no longer relied on and is marked unverified.
  - Added what the app could still show after cancelling TCG API (§4.5) and one alternative catalog with clearer retention terms (§4.6).
  - Resolved the daily vs. every-3-days refresh conflict (§5.3).
  - Graded pricing stays unavailable for now. Paid graded options are kept for reference only (§5.5).
  - Added a same-number variant test and a list of costs to approve (§9).

---

## 1. Summary and recommended shortlist

| Role | Recommendation | One-line reason |
|---|---|---|
| Vision, primary | **xAI Grok, `grok-4.3`** | The user's preference. It accepts images and supports structured outputs, it's the cheapest current Grok model ($1.25 in / $2.50 out per 1M tokens), and xAI says it doesn't train on API data without permission. |
| Vision, backup | **Anthropic Claude, `claude-haiku-5-5`** | Image cost is documented and very low (about $0.0001–$0.0005 per photo in input). JSON-schema output is guaranteed. API data isn't used for training by default and is deleted within 30 days. |
| Catalog + ungraded pricing, primary | **TCG API (tcgapi.dev, Spellmark LLC), Free plan** | It is the only free option found that offers name and card-code search, one row per printing (its own docs say parallel, alt art, SP and manga rare printings are separate products), image URLs, daily ungraded prices with a timestamp, and licence terms that allow display and caching on non-commercial plans. **Caveat:** after cancelling, its card rows must be deleted, which would strip card details from saved collections (§4.5). |
| Graded pricing | **Unavailable for now (user decision)** | No free source with permitted graded One Piece prices was found. The app shows "No graded estimate available" (Q6). Paid options are listed in §5.5 for reference only. |

Alternative with clearer retention terms: **JustTCG** on a paid plan (§4.6).

Runners-up: **JustTCG** (good data model, but the free tier gives no caching rights, returns no images, and needs a paid plan to show prices to other people), **Scrydex** (graded prices on every plan, but paid only, from $29/month, and its display/caching terms aren't confirmed), and **PriceCharting** (paid, and its data is licensed for internal use only). **TCGplayer** and **Cardmarket** don't accept new API applicants. **OPTCG API** publishes no terms or price source, so it doesn't meet the no-scraping/terms rule.

---

## 2. Research questions (from HANDOFF.md)

**Vision**
- V1. Which providers read the card number and name reliably under glare, sleeves, angles and low light?
- V2. Do they give a confidence signal or a clean "can't read" result?
- V3. Can they report hints that narrow same-number variants (rarity mark, parallel/alt-art cues)?
- V4. Cost per image, latency, free tier/trial, rate limits?
- V5. Image retention and training? Can it be turned off?

**Catalog**
- C1. Are regular, parallel/alt-art and reprint versions that share a card number separate entries with stable IDs?
- C2. Search by name and by card number? How current is set coverage?
- C3. Do the terms allow a local copy of variant details and showing/linking images?
- C4. Is there an openly licensed full dataset (revisit Q9 option C)?
- C5. Access (keys, sign-up, limits, cost)? Do catalog IDs map to a pricing source?

**Pricing**
- P1. Ungraded price per exact variant, not per card number?
- P2. Graded prices per company and grade for the exact variant? Which grades?
- P3. Date/recency on each price? Attribution requirements?
- P4. Do the terms allow display and caching the last known price?
- P5. Which marketplace/pricing APIs accept new developers, and what do they cost?

---

## 3. Vision: Grok vs. Claude

### 3.1 Why Claude Haiku 5.5 as the backup (and not Gemini or OpenAI)
- **Cost:** Claude Haiku 5.5 costs $0.10 per 1M input tokens and $0.50 per 1M output tokens for prompts up to 100k tokens ([Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)). Anthropic publishes an exact image-token formula, so cost per photo can be predicted before testing ([Claude vision](https://platform.claude.com/docs/en/build-with-claude/vision)).
- **Structured output:** Claude's structured outputs "guarantee schema-compliant responses through constrained decoding", and `claude-haiku-5-5` is on the supported list ([structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)).
- **Retention/training:** API inputs and outputs are deleted within 30 days, and commercial/API data isn't used for training by default ([retention](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data), [training](https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training)).
- **Gemini was not chosen:** It has a free tier, but on the free tier "Used to improve our products" is **Yes** for every Flash/Flash-Lite model listed (it is No on paid) ([Gemini pricing](https://aistudio.google.com/docs/pricing); the old URL `ai.google.dev/gemini-api/docs/pricing` redirects there). That conflicts with Q11, because free-tier photos could be used for training. On the paid tier, Gemini's cheapest listed model with image input is `gemini-2.5-flash-lite` at $0.10 in / $0.40 out per 1M tokens, which is comparable. It's a reasonable third option if Claude doesn't work out.
- **OpenAI was not researched** in this pass because of time. That is a gap, not a finding.

### 3.2 Findings table

| Fact | xAI Grok (`grok-4.3`; `grok-4.7` for comparison) | Anthropic Claude (`claude-haiku-5-5`) |
|---|---|---|
| Image input | Yes. `grok-4.3`: "text, image → text" ([model page](https://docs.grok.com/developers/models/grok-4.3)). `grok-4.7` likewise ([model page](https://docs.grok.com/developers/models/grok-4.7)) | Yes. Haiku 5.5 is on the vision supported-models list ([vision](https://platform.claude.com/docs/en/build-with-claude/vision)) |
| How images are sent | `image_url` content part holding a base64 data URL or a public HTTPS URL (the URL must download within 5 s). Optional `"detail": "high"`, but its meaning is **not documented** ([image understanding](https://docs.grok.com/developers/model-capabilities/images/understanding)) | base64, URL, or Files API `file_id` ([vision](https://platform.claude.com/docs/en/build-with-claude/vision)). For in-memory photos (Q11), use base64, not the Files API, because Files API storage is retained under the customer's control |
| Formats | JPEG, PNG, WebP, ICO ([image understanding](https://docs.grok.com/developers/model-capabilities/images/understanding)) | JPEG, PNG, GIF, WebP ([vision](https://platform.claude.com/docs/en/build-with-claude/vision)) |
| Size limits | 25 MiB per image; min 8 px per side and 512 px total ([image understanding](https://docs.grok.com/developers/model-capabilities/images/understanding)) | 10 MB base64 per image on the Claude API; max 8000×8000 px ([vision](https://platform.claude.com/docs/en/build-with-claude/vision)). Both fit the app's 5 MB cap |
| Token price | `grok-4.3`: $1.25 in / $0.20 cached / $2.50 out per 1M (<200k prompt). `grok-4.7`: $2.00 / $0.50 / $6.00 ([pricing](https://docs.grok.com/developers/pricing)) | $0.10 in / $0.50 out per 1M (≤100k prompt) ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)) |
| How image tokens are counted | **Not documented.** The pricing page lists "image tokens" as a billed type but gives no formula ([pricing](https://docs.grok.com/developers/pricing)). Must be measured from the `usage` field | `⌈w/28⌉ × ⌈h/28⌉` visual tokens. Claude 4.7+ models cap at 2,576 px long edge / 4,784 tokens; others at 1,568 px / 1,568 tokens. A 1000×1000 image = 1,296 tokens ([vision](https://platform.claude.com/docs/en/build-with-claude/vision)) |
| Estimated cost per photo | Unknown until measured. If an image costs ~1,000–2,000 tokens (an assumption, not documented), input is about $0.0013–$0.0025, plus ~300 output tokens ≈ $0.0008 | Input 1,296–4,784 tokens × $0.10/M ≈ **$0.00013–$0.00048**, plus ~300 output tokens ≈ $0.00015. **Under $0.001 per photo** (calculated from the documented figures) |
| Structured output | "Structured outputs: Yes" on both model pages. The guide says responses are "guaranteed to match your schema" for supported schema features ([structured outputs](https://docs.grok.com/developers/model-capabilities/text/structured-outputs)). The guide does **not** say whether this works with image input | Guaranteed via constrained decoding. Haiku 5.5 is supported. Docs name image extraction as a use case. Limits: no `minimum`/`maximum`, no `minLength`, first request with a new schema has extra latency ([structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)) |
| Confidence / "can't read" | No built-in confidence. It must be requested as a schema field (V2) | No built-in confidence. Docs warn the model "might hallucinate or make mistakes when interpreting low-quality, rotated, or very small images" ([vision](https://platform.claude.com/docs/en/build-with-claude/vision)). Must be requested as a schema field |
| Latency | **No published figures** on the model pages | **No published per-request latency figures** in the pages read |
| Rate limits | `grok-4.3`: 37 req/s, 10M tokens/min at Tier 0 ([rate limits](https://docs.grok.com/developers/rate-limits)) | Tiered (Start/Build/Scale). The rate-limits page was not read in detail ([pricing → rate limits](https://platform.claude.com/docs/en/about-claude/pricing)) |
| Free credits / trial | **Not confirmed.** The rate-limits page says tiers come from prepaid credit purchases or invoices. No current free-credit offer was found on a primary page | **None.** "The Claude API has no free tier or self-serve trial". Minimum purchase is $5 ([pricing FAQ](https://platform.claude.com/docs/en/about-claude/pricing)) |
| Retention | Inputs/outputs stored encrypted for 30 days for auditing, then deleted automatically ([security FAQ](https://docs.grok.com/developers/faq/security)) | Deleted within 30 days. Usage-policy-flagged content may be kept up to 2 years ([retention](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data)) |
| Training on API data | "never trains on your API inputs or outputs without your explicit permission" ([security FAQ](https://docs.grok.com/developers/faq/security)). The page doesn't single out images | Not used by default. Exceptions: feedback, or opting in to the Development Partner Program ([training](https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training)) |
| Can retention be turned off? | Yes. Zero Data Retention can be toggled by a team admin in Team Settings "where available" (xAI says most customers shouldn't need it). With ZDR, the stateful Responses API is blocked ([security FAQ](https://docs.grok.com/developers/faq/security)) | ZDR only "by agreement" with Anthropic, not self-serve ([retention](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data)) |

Notes:
- `docs.x.ai` now returns 301 redirects to `docs.grok.com`, and the security FAQ names the operator "SpaceXSI". The legal entity behind the API terms should be confirmed before relying on them. `x.ai/legal/enterprise/faq` returned HTTP 403 and could not be read.
- For Grok, use the stateless chat call (not the stateful Responses API) and don't store completions, so the 30-day audit copy is the only one kept.

### 3.3 Third option worth noting: TCG API `/v1/identify`
TCG API (the recommended catalog source) also sells photo identification. It returns `status` (`matched`, `ambiguous`, `retake`, `not_found`, `unsupported`), a `read` object (name, number, set, finish, stamp, grade), and up to 10 `candidates`, each with a `card_id` and `tcgplayer_id`. It costs $0.02/photo pay-per-request, 25 free scans, or packs from 1.5¢ to 0.8¢ per scan. It says "We do not store the photos you send" and that photos are read by an unnamed third-party AI model and not used for training ([identify](https://tcgapi.dev/api/identify/)). Its `retake` status maps directly to "can't read". It isn't recommended over Grok because it costs ~10–100× more per photo and the AI provider underneath isn't named. It is a useful comparison point if Grok's misses turn out to be search-side.

### 3.4 Suggested structured fields to request (both providers)
```
card_number          string|null   e.g. "OP05-119"; null if not legible
card_number_confidence  "high"|"medium"|"low"
name                 string|null
name_confidence      "high"|"medium"|"low"
colors               string[]      card frame colour(s)
rarity_mark          string|null   printed rarity code (C, UC, R, SR, SEC, L, SP, TR, P...)
set_code_hint        string|null   set/block text if printed separately
parallel_hints       string[]      e.g. "alt art / different illustration", "textured/foil frame",
                                    "manga panel background", "gold/red signature", "SP badge"
language             string|null
in_sleeve_or_toploader  boolean
readable             boolean       false = route to manual search, don't guess
unreadable_reason    string|null   "glare", "blur", "angle", "too dark", "cropped", "not a card"
```
Instruct the model to return `null` plus low confidence instead of guessing, and to set `readable=false` when neither the number nor the name can be read. Claude's schema subset can't use `minimum`/`maximum`, so enums are used instead of numeric scores ([structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)).

### 3.5 Gaps (vision)
- Grok image-token counting, the effect of `detail`, whether structured outputs work together with image input, free credits, and latency. None of these were found on primary pages. All must be measured.
- Real-world accuracy under glare, sleeves, angles and low light (V1) and usefulness of parallel hints (V3) can't come from docs. They must be tested (§7).

---

## 4. Card data (catalog)

### 4.1 Candidates surveyed

| Candidate | Accepts new developers? | One Piece? | Name + number search | Variants separate? | Images | Prices | Terms fit | Cost |
|---|---|---|---|---|---|---|---|---|
| **TCG API** (tcgapi.dev) | Yes. Free sign-up, `X-API-Key` ([quickstart](https://tcgapi.dev/quickstart/)) | Yes. "70+ sets, 6,000+ cards", daily ([intro](https://tcgapi.dev/introduction/)) | Yes. `/v1/search` "matches card numbers like `OP01-060` as well as names" ([One Piece guide](https://tcgapi.dev/blog/one-piece-api-guide/)) | Yes, per its own docs: "one per printing"; parallel, alt art, SP and manga rare printings are "tracked as separate products" ([One Piece guide](https://tcgapi.dev/blog/one-piece-api-guide/), [game page](https://tcgapi.dev/games/one-piece-card-game)). Separate IDs and reprints **not stated** | `image_url` (TCGplayer CDN) ([home example](https://tcgapi.dev/)) | Ungraded daily on all plans. Graded on Pro+ | Display and cache allowed on non-commercial plans during the subscription ([licensing](https://tcgapi.dev/legal/licensing/)) | Free: 100 req/day |
| **JustTCG** | Yes. Free plan, no card needed ([pricing](https://justtcg.com/pricing)) | Yes ([docs](https://justtcg.com/docs)) | Yes. `q` and `number` filters on `/v1/cards` ([OpenAPI spec](https://justtcg.com/docs/swagger.json)) | Each card has `uuid`; each variant `uuid` by condition/printing ([card schema](https://justtcg.com/docs/schema/card)) | **No image field** in the Card schema ([spec](https://justtcg.com/docs/swagger.json)) | Ungraded per variant; graded in v2 **beta** | Free tier: personal, non-commercial; **no caching/display rights** (§7.1 is paid only) ([terms](https://justtcg.com/terms)) | Free 100/day, 1,000/month; $19/$49/$149 per month |
| **Scrydex** | Paid plans only. No free trial mentioned ([pricing](https://scrydex.com/pricing)) | Yes ([One Piece cards](https://scrydex.com/docs/onepiece/cards)) | Name: `name:luffy`. Number search not shown in docs ([API ref](https://scrydex.com/docs/onepiece/api-reference)) | Variants nested under one card per number (Normal, Alt Art, Special Alt Art, Manga Alt Art); variant has `name` only ([API ref](https://scrydex.com/docs/onepiece/api-reference)) | `images` on card and variant ([cards](https://scrydex.com/docs/onepiece/cards)) | Raw + graded on all plans | Caching recommended in docs; ToS display terms not confirmed | From $29/month |
| **PriceCharting** | Yes, with $49/mo Legendary ([Pro](https://www.pricecharting.com/pricecharting-pro)) | On site; the API docs don't confirm it | `q` full-text search, up to 20 results ([API docs](https://www.pricecharting.com/api-documentation)) | Products per variant on the site; not documented for the API | Not in product API | Ungraded + many graded fields | **Internal use only.** Showing data in an app others use needs a commercial licence and written permission ([API docs](https://www.pricecharting.com/api-documentation)) | $49/month |
| **TCGplayer API** | **No.** "We are no longer granting new API access at this time" ([docs](https://docs.tcgplayer.com/docs/getting-started)) | — | — | — | — | — | — | — |
| **Cardmarket API** | **No.** "Currently, we are not accepting applications" ([help](https://help.cardmarket.com/en/cardmarket-api)) | — | — | — | — | EUR only | — | — |
| **OPTCG API** (optcgapi.com) | No key needed | Yes | By ID `/api/sets/card/OP01-001/`. No name search documented ([docs](https://optcgapi.com/documentation)) | Not documented | Not documented | Has price fields per TCG API's write-up, but OPTCG's own docs give **no price source** | No terms or licence published. Only "try not to do an insane amount of API calls" ([docs](https://optcgapi.com/documentation)) | Free |
| **API TCG** | Free key (per TCG API's guide, which is a secondary source) | — | — | — | — | No prices | Not researched | — |

### 4.2 Recommended: TCG API (tcgapi.dev)
Verified from primary pages:
- **Search (C2):** `GET https://api.tcgapi.dev/v1/search?q=...&game=one-piece-card-game`, with the `X-API-Key` header ([quickstart](https://tcgapi.dev/quickstart/)). Name search example: `q=Luffy&game=one-piece-card-game` ([game page](https://tcgapi.dev/games/one-piece-card-game)). Full-text search "matches card numbers like `OP01-060` as well as names" ([One Piece guide](https://tcgapi.dev/blog/one-piece-api-guide/)), and "Card codes such as OP03-045 are searchable directly" ([game page](https://tcgapi.dev/games/one-piece-card-game)).
- **Coverage (C2):** TCG API's pages disagree on the count. The game page says 8,016 cards in 90 sets, the One Piece guide says 87 sets and 7,367 cards, and the intro says "70+ sets, 6,000+ cards" ([game page](https://tcgapi.dev/games/one-piece-card-game), [One Piece guide](https://tcgapi.dev/blog/one-piece-api-guide/), [intro](https://tcgapi.dev/introduction/)). Whether the newest set is included must be checked with a key.
- **Variants (C1), from tcgapi.dev only:**
  - "Search returns flat rows — one per printing" ([One Piece guide](https://tcgapi.dev/blog/one-piece-api-guide/)).
  - "Parallel, alternate art, SP, and manga rare printings are tracked as separate products with independent per-condition pricing", with "their own TCGPlayer, Cardmarket, and eBay graded price rows" ([game page](https://tcgapi.dev/games/one-piece-card-game)).
  - **Not stated on tcgapi.dev:** whether each of those products has its own stable ID, and how reprints of the same card number in later sets appear. No One Piece example record is published; the JSON examples on the home page are Pokémon ([home](https://tcgapi.dev/)).
  - **Unverified for TCG API:** the `tcgapi-site.pages.dev` copy of the game page was cited in the first draft. It is a different host from `tcgapi.dev`, so it isn't relied on here. Its claims are covered by the tcgapi.dev game page above.
- **Fields:** The search row has `id`, `name`, `set_name`, `rarity`, `product_type`, `foil_only`, `total_listings`, `printing`, `market_price`, `market_price_as_of`, `low_price`, `median_price`, `lowest_with_shipping`, `image_url` ([intro](https://tcgapi.dev/introduction/)). The home-page example also shows `tcgplayer_id`, `number` and `price_updated_at`, e.g. `"image_url": "https://product-images.tcgplayer.com/fit-in/400x400/226395.jpg"` ([home](https://tcgapi.dev/)). These examples are Pokémon. **No One Piece example record was found.**
- **ID mapping (C5):** Rows carry `tcgplayer_id`, which JustTCG (`tcgplayerId`) and PriceCharting (`tcg-id`) also expose. A later switch of pricing source can map IDs.
- **Access (C5):** Free plan is 100 requests/day, non-commercial, no card needed. Paid plans: Hobby $9.99/mo (1,000/day), Starter $19.99 (2,500/day), Pro $49.99 (10,000/day, graded, commercial), Business $99.99 (50,000/day). Over-quota requests get HTTP 429 with no overage charge ([pricing](https://tcgapi.dev/pricing/)). The terms require users to be 18+ ([terms](https://tcgapi.dev/legal/terms/)).
- **Local copy (C3):** "You may cache responses and serve users from your cache during an active subscription". The licence is "active-subscription-scoped". What happens after cancellation is covered in §4.5 ([licensing](https://tcgapi.dev/legal/licensing/)).
- **Images (C3):** "The API returns image URLs for cards." "Card artwork is copyrighted by the respective game publishers — we do not and cannot grant you rights to the artwork itself." Displaying images "is common industry practice, but it's your responsibility to assess". Hotlinking isn't addressed ([licensing](https://tcgapi.dev/legal/licensing/)).

Not verified (must test with a key, §9): whether each parallel row has its own stable `id` that never changes, how reprints in later sets appear, and the exact One Piece `printing`/`rarity`/name strings (for example, whether the name carries "(Parallel)").

### 4.3 Runner-up notes
- **JustTCG:** Clean schema. Card `uuid` is a "Stable, canonical identifier (UUID v5)" ([card schema](https://justtcg.com/docs/schema/card)). `/v1/cards` filters include `q`, `game`, `set`, `number`, `printing`, `condition`, `updated_after` ([spec](https://justtcg.com/docs/swagger.json)). Variant fields include `uuid`, `condition`, `printing`, `language`, `price`, `lastUpdated`, `priceStatus`, `lastKnownPrice` ([spec](https://justtcg.com/docs/swagger.json)). It is blocked for this app on the Free plan: the terms say the free tier "is intended solely for personal, non-commercial use", and the §7.1 caching and display rights don't apply to it ([terms](https://justtcg.com/terms), updated 11/17/2026). The commercial-use guide says "If you're putting a product in front of other people, you need a paid plan" ([commercial use](https://justtcg.com/docs/commercial-use)). It also has no images. On a paid plan the stored-data licence ends when the subscription ends ([terms](https://justtcg.com/terms)).
- **Scrydex:** One card per number with nested variants (Normal, Alt Art, Special Alt Art, Manga Alt Art). `printings` lists every expansion a card or variant appeared in ([API ref](https://scrydex.com/docs/onepiece/api-reference)). A stable variant key would be card `id` + variant `name`. Reprints may be folded into the same variant via `printings`, which could hide the reprint distinction the app needs. This needs testing.

### 4.4 Open dataset (C4)
No openly licensed full One Piece catalog was found. Bandai's official card list has no public API (noted only by a secondary source, so not relied on). OPTCG API publishes no licence. Community JSON datasets on GitHub (for example `buhbbl/punk-records`, filled by the `coko7/vegapull` tool) are built by scraping the official card list. `vegapull`'s GPL-3.0 licence covers its code, not Bandai's card data, so these don't meet the no-scraping/terms rule. They were found by web search and their repo pages weren't read. **Q9 option C (import the whole catalog) is not supported by anything found.** Keep the "save confirmed variants locally" design.

### 4.5 What the app could still show after cancelling TCG API
This is about **cancelling** TCG API. A provider **outage** is different: while the subscription is active, the app may serve its cache, so Q9's "browsable when providers are unavailable" rule still holds during an outage.

TCG API's licence says, on cancellation ([licensing](https://tcgapi.dev/legal/licensing/), updated 2026-11-30):
- "Stop serving provider-sourced records to your users", then "delete cached raw records (prices, history, catalog rows sourced from us) within 30 days."
- "A value that came from us and is stored on a user's own record, such as the market price saved with a purchase, counts as a cached record and is deleted with the rest."
- Kept: "What the user paid, when and how many is their own record and stays", plus "your user accounts, first-party transactions, your own catalog mappings, your formulas, and derived analytics", as long as those "can't be used to reconstruct our dataset".
- It also advises keeping its "identifiers and timestamps so provider-sourced records stay separable (you'll want this at cancellation anyway)".

For this app, that means:

| Still shown after cancellation | Removed within 30 days (and not shown from the day of cancellation) |
|---|---|
| Accounts and usernames | Card name, number, set, rarity and printing label copied from TCG API |
| Each collection entry's quantity and grade (Ungraded or company + grade, which the collector entered) | Card image URLs |
| Trades: participants, status timeline (sent/received dates), and chat messages | All cached prices, price dates and the collection total built from them |
| Listings and offers, and their statuses | The provider ID and `tcgplayer_id`, **unless** they count as "your own catalog mappings" (not defined; must be confirmed) |
| Anything the collector typed themselves (for example, a manual search query) | |

**Effect:** collections and trades would still work, but entries could lose their card names and would show as unnamed cards. The licence doesn't say whether the card number and name the vision API read from the collector's own photo count as first-party data. If they do, the app could keep a "collector-confirmed" name and number on each entry. That is an interpretation to confirm with TCG API, not a finding.

**Not stated:** whether downgrading from a paid plan to Free counts as cancelling, or whether the Free plan counts as an "active subscription" ([licensing](https://tcgapi.dev/legal/licensing/), [terms](https://tcgapi.dev/legal/terms/)). The two pages also list the plans differently: the terms say "(Free, Pro, Business)" and the licensing page names Free, Hobby and Starter. The licensing page says "If anything here seems to conflict with the Terms, the Terms win." Ask TCG API before relying on the Free plan long term.

### 4.6 Alternative with clearer retention terms: JustTCG (paid plan)
JustTCG's terms ([terms](https://justtcg.com/terms), updated 11/17/2026) state the retention rules more plainly than TCG API's:
- Terms §7.1 allows caching and storing data "for as long as your subscription remains active".
- Terms §7.2: "We do not impose a maximum retention period on data stored under Section 7.1". There is **no deletion deadline** after the subscription ends.
- But the licence "terminates when your subscription ends", and you "may not thereafter use the accumulated data to provide a service to others".

**Clearer, not more permissive.** After ending a JustTCG subscription, the app could keep the data but not show it to other collectors, so the practical effect is close to TCG API's. Other drawbacks (§4.3):
- The free tier carries none of the Terms §7.1 rights, so the app would need a paid plan, from **$19/month** ([pricing](https://justtcg.com/pricing)). Terms §9.3 gives a 14-day money-back guarantee, which ends the subscription and its API access ([terms](https://justtcg.com/terms)).
- No image field.
- The terms name prices and "API responses" for storage but don't list card names, numbers or sets explicitly.

Others checked, and why they weren't chosen:
- **Scrydex** ([terms](https://scrydex.com/terms), no last-updated date): it only says it "may delete or render inaccessible account data following termination". There is no clause on caching, display or card images.
- **API TCG** ([apitcg.com](https://apitcg.com/)): it covers One Piece with a free tier of 1,000 requests a month. No terms link was found on its home page or its platform login page. Its docs site, `docs.apitcg.com`, wasn't read.

**Recommendation:** keep TCG API Free as the primary choice. Its terms are the only ones found that allow showing data on a free plan. Confirm two points with TCG API before building: the cancellation rules in §4.5, and whether it is safe to rely on the Free plan long term. Consider JustTCG only if you'd pay $19/month for plainer terms.

---

## 5. Pricing

### 5.1 Ungraded per exact variant (P1)
- **TCG API:** Yes. Each printing row has its own `market_price`, `low_price`, `median_price` and `market_price_as_of` ([intro](https://tcgapi.dev/introduction/)). Per-printing history is at `/v1/cards/{id}/prices` ([One Piece guide](https://tcgapi.dev/blog/one-piece-api-guide/)). The source is TCGplayer and other marketplaces ([terms §6](https://tcgapi.dev/legal/terms/)).
- **JustTCG:** Yes. Per variant (condition × printing) with `lastUpdated` ([spec](https://justtcg.com/docs/swagger.json)). Not usable on the free tier for this app (§4.3).

### 5.2 Graded (P2)

| Source | Plan needed | Companies / grades | How computed | Freshness |
|---|---|---|---|---|
| TCG API `?include=ebay` | **Pro $49.99/mo** or Business ([pricing](https://tcgapi.dev/pricing/), [eBay use case](https://tcgapi.dev/use-cases/ebay-sold-prices/)) | PSA, BGS, CGC, SGC, TAG, ACE, including half grades, CGC 10 Pristine, BGS 10 Black Label. Keyed by label, e.g. `graded["PSA 10"]` | `median_30d` of completed eBay sales. Excludes lots, proxies, other languages, other printings and different card numbers | `as_of`, `last_sold`. Busy cards re-read daily, quiet cards less often. One Piece: 5,625 cards with eBay data, about 74.4% ([eBay use case](https://tcgapi.dev/use-cases/ebay-sold-prices/)) |
| TCG API `/v1/identify` | Any plan (per scan) | Identify "includes eBay prices on every plan" ([eBay use case](https://tcgapi.dev/use-cases/ebay-sold-prices/)) | Same | Same. Only applies to scanned cards, not re-pricing |
| JustTCG v2 (beta) | Plan **not stated** | PSA, BGS, CGC, BCCG, BVG, SGC + numeric grade, optional label/qualifier ([graded](https://justtcg.com/docs/api/cards-v2/graded)) | "only from recorded sales of that exact slab". Null until first sale; expires 90 days after the last sale | `updated_at` per market. v2 is beta and only the NA region returns data ([v2](https://justtcg.com/docs/api/cards-v2)) |
| Scrydex | **Starter $29/mo** (graded on every plan) ([pricing](https://scrydex.com/pricing)) | Site pages show PSA 10/PSA 9 per variant, e.g. [OP09-061 alt art](https://scrydex.com/onepiece/cards/monkeydluffy/OP09-061?variant=altArt). API grade fields for One Piece not documented in the pages read | Not documented in pages read | Docs say prices change at most once per day ([best practices](https://scrydex.com/docs/getting-started/best-practices)) |
| PriceCharting | $49/mo Legendary **plus** a commercial licence with written permission ([API docs](https://www.pricecharting.com/api-documentation)) | `loose-price` = ungraded; `manual-only-price` = grade 10 (PSA); `bgs-10-price`; `condition-17/18/19` = CGC 10, SGC 10, CGC 10 Pristine; grades 7–9.5 in other fields ([API docs](https://www.pricecharting.com/api-documentation)) | eBay and other sales | CSV every 24 h; API interval not stated |

### 5.3 Freshness and attribution (P3)
- TCG API refresh rate:
  - "Prices for every game are refreshed daily." Sales data is refreshed daily for the top 9 games, which include One Piece, and "every 3 days for all other games" ([home](https://tcgapi.dev/)).
  - The game page says "One Piece Card Game prices and sales data refresh daily across every set" ([game page](https://tcgapi.dev/games/one-piece-card-game)).
  - So the "every 3 days" wording on the comparison page ([compare](https://tcgapi.dev/compare/justtcg/)) applies to other games, not One Piece.
  - Treat the timestamp on each row as the truth either way.
- TCG API timestamps: the examples show `market_price_as_of`, `last_updated_at`, `sales_as_of` and `price_updated_at`, but don't say which endpoint returns which ([home](https://tcgapi.dev/)). Each matches the app's "source and date" rule (Q9).
- TCG API attribution: "appreciated but not required". Suggested text: "Pricing data via TCG API". Don't imply endorsement by TCGplayer or the publisher ([licensing](https://tcgapi.dev/legal/licensing/)).
- The 24-hour refresh in Q9 fits all of these sources.

### 5.4 Display and caching (P4)
- **TCG API:** Showing card-level prices is "exactly what the API is for" on the plan that matches your use. Non-commercial (no ads, subscriptions or paid features) fits Free/Hobby/Starter. Caching is allowed during an active subscription, with no maximum cache age, as long as it is refreshed "at least as often as your product claims the data is current". Delete within 30 days of cancelling ([licensing](https://tcgapi.dev/legal/licensing/), updated 2026-11-30). **The Q9 design is permitted.**
- **JustTCG:** Free tier: no rights. Paid: caching and display allowed while subscribed ([terms](https://justtcg.com/terms)).
- **PriceCharting:** Caching encouraged, but display to others needs a commercial agreement, and all data must be purged when the subscription ends ([API docs](https://www.pricecharting.com/api-documentation)).
- **Scrydex:** Caching is recommended in the docs ([best practices](https://scrydex.com/docs/getting-started/best-practices)). The ToS display/caching clauses were **not verified**.

### 5.5 Paid options for graded prices (reference only, P5)
Graded pricing stays **unavailable for now**, by the user's decision. These options are listed so their cost and coverage are on record. None is being proposed.

| Option | Monthly cost | Graded coverage | Notes |
|---|---|---|---|
| Scrydex Starter | **$29** (5,000 credits; overage $0.006/credit) | Raw + graded, PSA/BGS/CGC/TAG/ACE "& more" per site | Cheapest graded option. No free trial mentioned. Terms and per-credit cost per call unverified. Would be a second catalog to map |
| TCG API Pro | **$49.99** (10,000 req/day; annual billing saves 17%) | PSA, BGS, CGC, SGC, TAG, ACE incl. half grades | Same provider as the catalog, so no ID mapping. Includes a commercial licence |
| JustTCG Starter/Pro | $19 / $49 | v2 beta graded; plan availability not stated | Would also need to replace TCG API to avoid two catalogs |
| PriceCharting Legendary | $49 + commercial licence (price not published) | Widest grade field list | Needs written permission. Not recommended |

**Decision:** Don't buy. Build with TCG API Free (ungraded) and show "No graded estimate available" for graded entries (Q6). If graded prices come back into scope later, TCG API Pro ($49.99/mo) is the simplest because it uses the same IDs and the same terms. Scrydex ($29/mo) is cheaper, but its terms have no caching or display clause (§4.6) and its reprint handling is untested.

---

## 6. Verified vs. still needs testing with real cards

### 6.1 Verified from documentation
- Grok `grok-4.3` and `grok-4.7` accept images and support structured outputs. Prices, image formats and size limits, rate limits, 30-day retention, no training without permission, and self-serve ZDR are as cited in §3.2.
- Claude Haiku 5.5 accepts images. Its image-token formula, price, guaranteed JSON schema output, 30-day deletion and no default training are as cited.
- Gemini free tier content is used to improve Google's products. Paid tier content is not.
- TCGplayer and Cardmarket are closed to new API applicants.
- TCG API, all from tcgapi.dev:
  - free plan of 100 requests/day
  - name and card-code search
  - one row per printing, with parallel, alt art, SP and manga rare printings as separate products with their own prices ([game page](https://tcgapi.dev/games/one-piece-card-game))
  - `image_url`, with no rights granted to the artwork
  - daily One Piece prices with a timestamp
  - display and caching allowed on non-commercial plans during the subscription
  - stop serving and delete provider-sourced rows within 30 days of cancelling; first-party records and "your own catalog mappings" may be kept
  - graded eBay prices only on Pro ($49.99) or above
- JustTCG: no maximum retention period and no deletion deadline, but no right to serve the data to others after the subscription ends.
- JustTCG free tier gives no caching or display rights, and the Card schema has no image field.
- PriceCharting data is internal-use only without a commercial licence.
- Scrydex is paid only (from $29), includes graded on all plans, and nests variants under the card number.

### 6.2 Still needs testing with real cards (or a live key)
- Vision accuracy on clear vs. hard photos, and whether parallel/alt-art hints are useful (V1, V3).
- Whether each model returns `readable=false` / nulls instead of inventing a number (V2).
- Grok image-token usage per photo, real cost and latency for both providers (V4). Read `usage` on each response and time each call.
- Whether Grok structured outputs work together with an image in the same request.
- TCG API: whether One Piece regular/parallel/manga/SP rows each have their own stable `id`, how reprints appear, the exact name/`printing`/`rarity` strings, whether `q=OP05-119` returns every printing, and how new the newest set is.
- **Unverified for TCG API:** anything sourced only from `tcgapi-site.pages.dev`, which is not tcgapi.dev's own domain. The first draft also mentioned "API TCG" and OPTCG price fields based on TCG API's own write-ups. Those describe other providers and aren't relied on.
- TCG API's cancellation rules: what "your own catalog mappings" covers, whether collector-confirmed names and numbers count as first-party data, and whether the Free plan counts as an "active subscription" (§4.5). Ask the provider; these can't be settled by testing.
- Whether same-number pairs get different `market_price` values (true per-variant pricing).
- Graded coverage for the ~10 test cards, only if a paid plan is approved.
- Whether TCGplayer image URLs load reliably from the app (hotlinking).

---

## 7. Test plan

Photos stay **outside the repo**. Only case IDs, descriptions and results go into the verification notes. Use the stateless request mode and no stored completions.

### 7.1 Vision + catalog, end to end
1. **Set:** 20–30 photos. About 10 clear fronts, plus glare (3), sleeve/top-loader (3), angled 30–45° (3), low light (3), 2–3 same-number regular/parallel pairs (photograph both), and 2–3 reprints. Give each a case ID like `C01` or `G02`, and write down the true variant (set, number, printing) **before** running.
2. **Run** each photo through Grok `grok-4.3` and Claude `claude-haiku-5-5` with the same prompt and the schema in §3.4. Downscale to ≤1,568 px long edge first, as JPEG under 5 MB.
3. **Search:** Query TCG API `/v1/search` with `card_number` (`game=one-piece-card-game`). If no hit, fall back to `name`. Show up to ~10 candidate rows. Use the parallel hints only to **rank** candidates, never to filter them out.
4. **Record per photo:** case ID, category, provider, `readable`, number/name read vs. truth, confidences, candidate count, whether the exact variant is present (pass/fail), its rank, `usage` tokens, cost (tokens × price), wall-clock latency, and any API error.
5. **Label every miss:** **AI misread** (wrong or missing number and name), **catalog lacked variant** (the true variant isn't in TCG API at all; check by manual search), or **search didn't surface it** (the variant exists, but this query didn't return it).
6. **"Can't read" check:** Include 2 deliberately unreadable photos (heavy glare over the number, motion blur). Pass if the model returns `readable=false` or null with low confidence, rather than a confident wrong number.
7. **Pass bar:** the exact variant is in the candidates for **≥ 90% of clear photos**, per provider. Report the hard categories separately with their own rates. Report median and p95 latency, and cost per photo.
8. **Decision rule:** If Grok passes, keep it. If Grok fails and Claude passes, discuss with the user. If both fail mostly on "search didn't surface it", fix the search logic before blaming vision.

### 7.2 Pricing check (~10 cards)
1. Pick ~10 variants, including the 2–3 same-number regular/parallel pairs and 1–2 reprints.
2. For each, call TCG API (free) and record: row `id`, `printing`, `rarity`, `market_price`, `market_price_as_of`, and whether each pair member has its **own** price.
3. Record the daily requests used (`rate_limit.daily_remaining`) and confirm 100/day is enough with the 24-hour cache.
4. Graded: record "No graded estimate available" unless the user approves a paid trial. If one is approved, record which of PSA/BGS/CGC grades come back per variant, plus `sales_30d` and `last_sold`.
5. Re-confirm the licence clauses on the test date (the terms pages were updated in November 2026).

---

## 8. Decisions these findings support, and open questions

**Decisions supported**
- **Vision:** Grok `grok-4.3` as primary, Claude Haiku 5.5 as backup, behind one provider interface plus the demo provider (Q14). Send base64, stateless, no stored completions (Q11). Request the §3.4 schema.
- **Catalog + ungraded price:** TCG API Free. Store provider `id`, `tcgplayer_id`, name, number, set, rarity, printing label and `image_url` locally (Q9). Licensing allows this during an active subscription.
- **Cache:** 24-hour refresh / 15-minute cooldown is within TCG API's "refresh as often as you claim" rule. Show "Pricing data via TCG API" with the `market_price_as_of` date.
- **Graded:** Unavailable for now. Show "No graded estimate available" (Q6).
- **Cancellation:** Store TCG API's IDs and timestamps on each local variant so provider-sourced fields stay separable (§4.5). If TCG API confirms collector-confirmed names and numbers are first-party, keep those in separate fields.
- **Q9 option C** (full catalog import): not supported. No openly licensed dataset was found.
- **Images:** Use `image_url` for display. Artwork rights are not granted by the provider, so a local copy of images should not be stored.
- **Photo-to-candidate flow (user decision, 2026-12-03, after [LC-03](live-provider-checks.md)):**
  - Search TCG API by the card number Grok reads.
  - Show each candidate's catalog printing details: name with suffix, set, rarity, finish and image.
  - The collector confirms the exact version.
  - Grok's rarity, colour and parallel guesses never filter candidates. In LC-03, Grok missed the TR mark on the correct row.
  - **Code extraction (user decision, 2026-12-03, [LC-04a](live-provider-checks.md)):** pull the card code (for example `OP01-016`) out of Grok's `card_number` before searching. Grok added rarity text to 2 of 4 reads, and the exact text found nothing.
    - If more than one valid code is found, the collector chooses which one to search.
    - If none is found, the app falls back to manual search.
  - **Scope (user decision, 2026-12-03, LC-04a):** the first version covers **English printings only**.
    - If the correct printing isn't listed, the app offers manual search by name or number.
    - The collector must confirm an exact catalog match before saving.
    - Broader Japanese catalog coverage is unverified. One Japanese OP05-119 printing was absent from the results.

**Open questions for the user**
1. **Non-commercial status:** Is the app a class/portfolio project with no ads or paid features? That's needed to stay on TCG API Free. TCG API also requires the account holder to be 18+.
2. **After cancellation:** Is it acceptable that, after cancelling TCG API, saved entries would keep quantity, grade and trade history but lose provider card details (§4.5)? Should we email TCG API to confirm the cancellation rules in §4.5?
3. **Costs:** Which of the costs in §9.2 do you approve?

---

## 9. Same-number variant test and costs

### 9.1 Small test: regular, parallel and reprint cards that share a number
**Goal:** check the claims that docs can't settle:
- each printing has its own stable ID and its own price
- reprints come back as separate rows
- Grok's reading gets the exact variant into the matches

**Cards:** pick from your own cards:
- 2 same-number pairs (regular and parallel)
- 1 card with a reprint in a later set or product

That makes about 5 cards. Write down each card's true set, number and printing before running anything. Photos stay outside the repo.

**Steps:**
1. **Search by number** (TCG API Free): `GET /v1/search?q=<card number>&game=one-piece-card-game` for each number. Record every row returned: `id`, `tcgplayer_id`, name, set, `rarity`, `printing`, `image_url`, `market_price` and its date field.
2. **Check separation.** Pass if:
   - the regular, the parallel and the reprint each appear as their own row with a different `id`
   - each row has its own price, or a clearly missing price
   - the labels are enough for a collector to tell the rows apart
3. **Check stability:** repeat step 1 on the next day (a later date). Pass if every `id` is unchanged.
4. **Search by name:** search one of the names and confirm the same rows appear (paginate if needed).
5. **Vision:** photograph each card (clear photo, no sleeve) and run it through Grok `grok-4.3` with the §3.4 schema. Then run steps 1–2 using the number it read. Pass if the exact variant is in the candidates. Label any miss as AI misread, catalog lacked the variant, or search didn't surface it. Record the `usage` tokens and the time each call takes.
6. **Record results** in the verification notes with case IDs only. Include any failure. If a pair shares one row or one price, Q7 can't rely on TCG API to keep variants apart, and §4.6 should be revisited.

**Request budget:** about 5 number searches × 2 days, plus 1–2 name searches and 5 searches from vision readings. That's under 25 TCG API requests, well inside the 100/day free limit.

### 9.2 Costs before approval
Nothing below has been bought or signed up for.

| Item | Needed for | Cost | Status |
|---|---|---|---|
| TCG API Free | §9.1 steps 1–4, and the build | **$0** (100 requests/day; non-commercial; account holder 18+) | Needs sign-up |
| xAI Grok API credit | §9.1 step 5 and the §7.1 photo test | **Unknown minimum.** No free credits were confirmed. Per-photo cost is unknown until measured. At an assumed 1,000–2,000 image tokens, about $0.002–$0.004 per photo, so 5–30 photos would cost well under $1 in usage | Needs your approval of a prepaid purchase |
| Claude API credit (backup) | Only if Grok misses the 90% bar | **$5 minimum purchase**; under $0.001 per photo | Not needed unless Grok fails |
| TCG API `/v1/identify` (optional comparison) | Optional | 25 free scans, then $0.02 each | Optional |
| JustTCG paid plan (§4.6 alternative) | Only if you choose the plainer retention terms | **$19/month**, 14-day money-back guarantee | Not proposed |
| Graded pricing (§5.5) | — | $29–$49.99/month | Unavailable for now; not proposed |

---

## Sources (all accessed 2026-12-01)

**xAI / Grok**
- https://docs.grok.com/developers/models (redirect target of docs.x.ai/developers/models)
- https://docs.grok.com/developers/pricing
- https://docs.grok.com/developers/models/grok-4.3
- https://docs.grok.com/developers/models/grok-4.7
- https://docs.grok.com/developers/model-capabilities/images/understanding
- https://docs.grok.com/developers/model-capabilities/text/structured-outputs
- https://docs.grok.com/developers/rate-limits
- https://docs.grok.com/developers/faq/security
- https://x.ai/legal/enterprise/faq (HTTP 403, not read)

**Anthropic**
- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/build-with-claude/vision
- https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data
- https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training

**Google**
- https://aistudio.google.com/docs/pricing (redirect target of ai.google.dev/gemini-api/docs/pricing)

**TCG API (Spellmark LLC)**
- https://tcgapi.dev/
- https://tcgapi.dev/introduction/
- https://tcgapi.dev/quickstart/
- https://tcgapi.dev/pricing/
- https://tcgapi.dev/legal/licensing/
- https://tcgapi.dev/legal/terms/
- https://tcgapi.dev/api/identify/
- https://tcgapi.dev/use-cases/ebay-sold-prices/
- https://tcgapi.dev/blog/one-piece-api-guide/
- https://tcgapi.dev/compare/justtcg/
- https://tcgapi.dev/games/one-piece-card-game
- https://api.tcgapi.dev/openapi.json (HTTP 401, needs a key)
- https://tcgapi-site.pages.dev/games/one-piece-card-game (different host; **unverified for TCG API**, not relied on)

**JustTCG**
- https://justtcg.com/docs
- https://justtcg.com/docs/swagger.json
- https://justtcg.com/docs/schema/card
- https://justtcg.com/docs/api/cards
- https://justtcg.com/docs/api/cards-v2
- https://justtcg.com/docs/api/cards-v2/graded
- https://justtcg.com/pricing
- https://justtcg.com/terms
- https://justtcg.com/docs/commercial-use

**Scrydex**
- https://scrydex.com/pricing
- https://scrydex.com/docs/onepiece/api-reference
- https://scrydex.com/docs/onepiece/cards
- https://scrydex.com/docs/getting-started/best-practices
- https://scrydex.com/onepiece/cards/monkeydluffy/OP09-061?variant=altArt
- https://scrydex.com/terms

**Others**
- https://www.pricecharting.com/api-documentation
- https://www.pricecharting.com/pricecharting-pro
- https://docs.tcgplayer.com/docs/getting-started
- https://help.cardmarket.com/en/cardmarket-api
- https://optcgapi.com/documentation (https://optcgapi.com/about returned 404)
- https://apitcg.com/ (no terms link found; docs.apitcg.com not read)
- GitHub `buhbbl/punk-records` and `coko7/vegapull` (found by web search only; repo pages not read)

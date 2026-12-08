# PRD: One Piece Card Collection Tracker

- **Status:** Approved and built in 12 phases. First written 2026-12-03, revised the same day before the phased plan, and updated 2026-12-07 for the demo data command, live image placeholders and re-checked provider terms, and again for the View on TCGplayer link (LC-06). Updated 2026-12-08 for optional live thumbnails (LC-07), the first live Grok scan (LC-08) and thumbnails on the trading pages (story 94), and My Collection pagination (story 95). See the [change log](#change-log).
- **Sources:**
  - The 2026-12-01 /grill-me interview in `PROMPTS.md` (Q1–Q16)
  - The 2026-12-03 live provider checks and prototype sessions in `PROMPTS.md`
  - `docs/research/one-piece-api-options.md`, especially §8
  - `docs/research/live-provider-checks.md` (LC-01 to LC-07)
  - `prototypes/README.md`
- **Open decisions and unverified provider assumptions** are collected in [Further Notes](#further-notes).

## Problem Statement

I collect One Piece Card Game cards, and keeping track of them is harder than it looks. One card number can have a dozen printings: the regular card, a parallel, an alternate art, a reprint in a later set, and several promos. They often share the same number, rarity and finish, and their prices range from under a dollar to hundreds of dollars. Typing card details in by hand is slow, and it's easy to save the wrong printing. That makes any price I look up wrong too.

I also want to trade one-for-one with other collectors. Arranging that over general chat apps is messy. Nothing stops me from promising the same copy to two people. Nothing records whether a card was shipped or received. And my collection doesn't update itself when a trade finishes.

## Solution

A Django web app where each collector keeps a private collection of exact card printings and can trade one copy for one copy with other collectors.

- **Adding cards:** I can scan a card by uploading a photo. An AI vision service reads the card number from the photo, and the app shows every catalog printing with that number. I can also search the catalog by name or card number. Either way, I pick the exact printing and confirm it before anything is saved. The app never saves a guess.
- **My collection:** My Collection shows my cards as a grid of worn "Wanted Poster" tiles. Each tile has the card's name, printing, set, quantity, grade, reserved and available copies, and a price estimate with its source and date. A partial total says how much of my collection it covers. Saved cards stay browsable when the providers are down.
- **Trading:** I can list any card I own for trade, including my only copy. Other signed-in collectors can offer one of their own cards. When I accept an offer, both copies are reserved, the listing closes to other offers, and we get a private trade page with a message thread. We each mark our card sent and confirm what we received. When both of us confirm receipt, the app moves one copy each way in a single transaction, exactly once.

## User Stories

### Accounts and access

1. As a new collector, I want to sign up with a username and password, so that I can keep my own collection.
2. As a collector, I want to sign in and sign out, so that only I can change my collection.
3. As a collector, I want my collection to be visible only to me, so that other people can't see what I own.
4. As a collector, I want other collectors to see only my username, so that I don't share any other personal details.
5. As a visitor who isn't signed in, I want to be sent to the sign-in page when I open any collection, listing or trade page, so that private data is never shown to anonymous users.

### Scanning a card

6. As a collector, I want to upload a photo of a card from the Scan Card page, so that I don't have to type its details.
7. As a collector, I want the upload to be refused with a clear message if it isn't a supported image or is larger than 5 MB, so that I know why the scan didn't run.
8. As a collector, I want to see a progress state while the scan runs, so that I know the app is working. The live vision reads took 8–16 seconds.
9. As a collector, I want the app to find the card number in what the scan read, even when extra text such as a rarity mark comes with it, so that the catalog search still finds my card.
10. As a collector, I want to choose which code to search when the scan finds more than one valid card code, so that the app never picks one for me.
11. As a collector, I want to go to manual search when the scan finds no card code or can't read the card, so that I can still add it.
12. As a collector, I want to see every English catalog printing with the scanned number, with its full name and suffix (for example "(Parallel)" or "(Reprint)"), set, rarity, finish and image, so that I can tell printings with the same number apart.
13. As a collector, I want the scan's guesses about rarity, colour or parallel status never to hide a candidate, so that the correct printing is always in the list when the number was read correctly.
14. As a collector, I want to open a confirmation step for the printing I select, which shows whether I already own it and what my quantity will become, so that I can check before saving.
15. As a collector, I want only Confirm to save the card, and Cancel or Back to change nothing, so that nothing is saved by accident.
16. As a collector, I want the photo to be discarded once the scan finishes, so that my photos are never stored in the app, its logs or Git.
17. As a collector whose printing isn't in the candidate list, I want to be pointed to manual search, so that I can look for it another way. Only English printings are covered in this version.
18. As a collector who scans a card the scan reads as non-English, I want the app to explain that only English printings are covered and offer manual search for an English printing, so that I understand why my exact card may not be listed.

### Manual search

19. As a collector, I want to search the catalog by card name or card number, so that I can add a card without a photo.
20. As a collector, I want manual search results to show the same printing details as scan candidates, so that I can choose the exact version.
21. As a collector, I want selecting a manual search result to open the same confirmation step as Scan Card, so that both ways of adding a card follow the same rule.
92. As a collector choosing between live printings, I want a "View on TCGplayer" link on each search result and on the confirm page, opening that exact printing's product page in a new tab, so that I can compare artwork and come back to my selection while the app itself shows placeholders. Once thumbnails are allowed, the link stays only as a fallback for missing or broken images. (Added 2026-12-07 after LC-06; numbered 92 so that existing story references don't change.)
93. As a collector or grader running the app locally, I want an optional thumbnail mode, off by default and turned on in my `.env`, that shows each live printing's own catalog image on search results, the confirm page, My Collection and View card details, so that I can compare similar printings by their artwork and recognize my saved cards. When it's off, or a printing's image is missing or fails to load, I still see the placeholder and the View on TCGplayer link. (Added 2026-12-08, LC-07; extended the same day to My Collection and card detail.)
94. As a collector trading with that thumbnail mode on, I want each card shown on the trading pages to show its exact printing's artwork, so that I can see what I'm trading. That covers browse listings, listing details, offers, the offer I'm about to make, and active and completed trades. The same fallback applies: with thumbnails off, or an image missing or broken, I see the placeholder and the View on TCGplayer link. (Added 2026-12-08, after LC-08; numbered 94 so that existing story references don't change.)
95. As a collector with a large collection, I want My Collection to show 12 entries a page, after my search and sort are applied, with page links that keep my search and sort, so that the page stays manageable. A new search or sort starts on page 1, and the estimated collection value still covers my whole collection. (Added 2026-12-08; numbered 95 so that existing story references don't change.)

### Grades and quantities

22. As a collector, I want to set the grade when I confirm a card: Ungraded, or a grading company plus a grade, so that graded copies are tracked separately from raw copies.
23. As a collector, I want each printing and grade combination, including Ungraded, to be exactly one collection entry, so that a PSA 10 and an ungraded copy of the same printing are never mixed and no printing appears twice at the same grade.
24. As a collector, I want adding a printing and grade I already own to raise that entry's quantity, so that I don't get duplicate entries.
25. As a collector, I want to remove copies of an entry, so that my collection matches what I own.
26. As a collector, I want a removal to be refused if it asks for more copies than I have free, so that I can't remove copies that are reserved for a trade.
27. As a collector, I want an entry to disappear when its quantity reaches zero, so that my collection shows only cards I own.
28. As a collector who gets a card graded, I want to remove one ungraded copy and add one graded copy, so that my collection reflects the slab. The normal removal rule still blocks a reserved copy.

### My Collection (Wanted Poster)

29. As a collector, I want My Collection to show my entries as a grid of Wanted Poster tiles, so that the collection feels like One Piece without official art or logos.
30. As a collector, I want each tile to show the card name with its suffix, card number, set, printing, grade, quantity, and reserved and available copies, so that I can tell entries apart at a glance.
31. As a collector, I want each tile to show the price estimate for its exact printing and grade, with its date, so that I know what my copies are worth and how current that is.
32. As a collector, I want tiles without an estimate to say "No price estimate available", so that a missing price isn't mistaken for $0.
33. As a collector, I want a placeholder wherever a live catalog image can't be displayed, so that tiles, candidates and card detail keep their layout without the artwork.
34. As a collector, I want to search my collection by name or card number, separately from catalog search, so that I can find a card I already own.
35. As a collector, I want to sort My Collection by Newest added (the default), Oldest added, Price high to low, Price low to high, Name A–Z or Name Z–A, so that I can browse it the way I want.
36. As a collector, I want entries without estimates to sort last in both price sorts.
37. As a collector, I want search and sort to work together, so that I can sort a filtered list.
38. As a collector, I want each poster's worn look to stay the same when I search or sort, so that the grid doesn't reshuffle its appearance.
39. As a collector, I want the poster wear to stay subtle behind the text and the grid to stay aligned, so that names, printings, quantities and prices are easy to read.
40. As a collector, I want My Collection to load from saved data when the catalog or pricing provider is down, so that I can always browse what I own.

### Collection total

41. As a collector, I want a summary such as "Estimated collection value: $142.50 based on 9 of 12 copies", so that I know the total and how much of my collection it covers.
42. As a collector, I want the total to multiply each copy by the estimate for its exact printing and grade, and to leave out copies without a matching estimate, so that it never invents numbers.
43. As a collector, I want reserved copies to count in the total until their trade completes, so that the total matches what I still own.
44. As a collector, I want the total to show the date range of the prices it uses, so that I know how current it is.
45. As a collector, I want "No estimate available" when none of my copies has a usable price, so that I don't see a misleading $0.
46. As a collector, I want demo prices kept out of any real total, and any demo total clearly labelled, so that sample data is never mistaken for market value.

### Prices and card detail

47. As a collector, I want a card detail page for each entry, so that I can see its full printing details and price information.
48. As a collector, I want the ungraded estimate to show its source and date, for example "Pricing data via TCG API, as of 2026-12-03", so that I know where it came from.
49. As a collector with a graded entry, I want "No graded estimate available" when no permitted source has a price for that exact printing and grade, so that the app never substitutes the ungraded price.
50. As a collector, I want the card detail page to refresh a price that is missing or hasn't been checked successfully in 24 hours, so that prices stay reasonably current.
51. As a collector, I want the last known price to stay on screen with its original date if a refresh fails, so that a provider outage doesn't erase what I knew.
52. As a collector, I want a failed refresh to wait 15 minutes before it retries, so that reloading during an outage doesn't keep calling the provider.
53. As a collector, I want to save a card even when it has no price, so that missing prices never block adding a card.

### Listings

54. As a collector, I want to list any entry that has a free copy for a one-for-one trade, including my only copy, so that I can trade any card I own.
55. As a collector, I want only the listed card to be shown to others, so that the rest of my collection stays private.
56. As a collector, I want each entry to have at most one open listing, so that the same copy isn't advertised twice.
57. As a signed-in collector, I want to browse open listings and search them by card name or number, showing the exact printing, grade and owner's username, so that I can find cards I want.
58. As a listing owner, I want to close my open listing before accepting an offer, which declines its pending offers with "the owner closed this listing", so that I can change my mind.
59. As a listing owner, I want a listing I closed myself to stay closed, so that it doesn't come back unexpectedly.

### Offers

60. As a collector, I want to offer one of my own entries that has a free copy on someone else's listing, so that I can propose a one-for-one trade.
61. As a collector, I want to be blocked from offering on my own listing, so that I can't trade with myself.
62. As a collector, I want at most one pending offer per listing, and to withdraw it before making a different offer, so that each listing's offers stay clear.
63. As an offer maker, I want to withdraw my pending offer, so that I can take it back before it's accepted.
64. As a listing owner, I want to see only the offered card, its grade and the offer maker's username, so that neither of us sees the other's collection.
65. As a listing owner, I want to accept or decline each pending offer, so that I choose who I trade with.
66. As a listing owner, I want accepting to be refused with "this card is currently reserved in another trade" when either the listed entry or the offered entry has zero free copies, so that no copy is promised twice. A reservation on another copy of the same entry doesn't block acceptance while the entry still has a free copy.
67. As an offer maker whose offered entry has no free copy because of another trade, I want my offer to stay pending, so that it can still be accepted if that other trade is cancelled.
68. As a collector whose offer lost out, I want my offer declined with "the owner accepted another offer", so that I know why.
69. As a collector, I want my pending offers and open listings for a card to close as "card no longer available" only when I lose my last copy of it, through a completed trade or a removal, so that offers don't close just because a copy is temporarily reserved.

### Accepted trades and Trade Detail

70. As a trade participant, I want a Trade Detail page that only the two participants can open, so that the trade stays private.
71. As a trade participant, I want Trade Detail to show both cards and grades, the trade status, and a timeline of sent and received steps with dates, so that we both know where the trade stands.
72. As a trade participant, I want to mark my card sent or handed over, after a confirmation dialog warning that this permanently locks cancellation, so that I don't lock the trade by accident.
73. As a trade participant, I want my "sent" mark to be permanent, so that the other person can't cancel once my card is on its way.
74. As a trade participant, I want to confirm receipt only after the other person has marked their card sent, so that the steps happen in order.
75. As a trade participant, I want to undo my own receipt confirmation until both of us have confirmed, so that I can fix a mistaken click.
76. As a trade participant, I want either of us to be able to cancel alone, with a short reason, while no card has been marked sent or received, so that someone who stops replying can't hold my copy forever.
77. As a trade participant, I want cancellation to release both reservations without swapping any cards, post the reason in the thread, and make the thread read-only, so that the record shows why the trade ended.
78. As a listing owner whose accepted trade was cancelled, I want the original listing to reopen with no pending offers if I still have a free copy, so that I don't have to list the card again.
79. As a trade participant, I want a private message thread on the trade page where each message is text only and up to 1,000 characters, so that we can arrange a meetup or shipping.
80. As a trade participant, I want a Refresh trade button, so that I can check for new messages and status changes without automatic updates.
81. As a trade participant, I want message contents kept out of the app's logs, so that our private arrangements stay private.
82. As a trade participant, I want the swap to run once both of us confirm receipt: one outgoing copy removed and one incoming copy added for each of us, in one transaction, so that both collections update together.
83. As a trade participant, I want the incoming card to keep its grade and grading company, and to raise my matching entry's quantity or create a new entry, so that my collection is correct after the trade.
84. As a trade participant, I want the swap to apply exactly once, even if either of us retries or both confirm at the same moment, so that no copies are duplicated or lost.
85. As a collector, I want my listings, offers and trades to keep showing the exact printing and grade after the collection entry they came from reaches zero, so that my trade history stays readable.

### Demo mode and grading

86. As a grader without API keys, I want the app to run in an explicit demo mode, so that I can try every workflow without a provider account.
87. As a grader, I want to scan from a set of self-made mock card images on the scan page, including a regular and parallel pair with the same number, so that I can see why the confirmation step exists without any copyrighted artwork.
88. As a grader who uploads a photo outside the demo set, I want to be told to try a sample or use manual search, so that I'm not stuck.
89. As a grader, I want demo scan results and demo prices labelled everywhere, including later on saved cards, so that demo data is never mistaken for real data.
90. As a grader, I want a demo data command that is safe to rerun, which creates two demo collectors with sample collections, one open listing, and a separate accepted trade with neither card marked sent, so that I can try both the listing and the trade workflows quickly.
91. As an operator who selects a real provider without setting its key, I want a clear setup message, so that the app never quietly falls back to demo data.

## Implementation Decisions

### Components

- **Accounts:** Django's built-in username and password authentication, with an open sign-up page. Every collection, listing, offer and trade view requires sign-in.
- **Catalog:** a local card variant table. A row is saved when a collector confirms a printing. It stores:
  - the provider's ID and `tcgplayer_id`
  - the full name with its suffix, the card number, set name, rarity and finish
  - the image URL
  - the provider's identifiers and timestamps, kept separable from other fields so that provider-sourced data can be removed if required (research §4.5)
- **Collection:** a collection entry is **owner + variant + grade**, with a quantity and the date it was added. The grade is "Ungraded" or a grading company plus a grade. Matching an existing entry uses variant and grade together.
  - **Database rules:** quantity can't go below zero, and there is exactly one entry per owner, exact printing and grade, **including Ungraded**. Ungraded is stored as an explicit value, not as empty company and grade fields, because a uniqueness rule doesn't treat two empty (NULL) values as equal and would allow duplicate ungraded entries.
- **Pricing:** stored price records per variant and grade. Each records the price, its source, its as-of date, the last successful check, and the last attempt (used for the cooldown). It also marks whether the price is demo data. Demo prices keep their demo label permanently.
- **Trading:** listings, offers, trades and trade messages.
  - **Listing statuses:** open, in trade, closed, completed.
  - **Offer statuses:** pending, accepted, declined, withdrawn, closed (card no longer available).
  - **Trade:** each participant's sent and received timestamps, a status (accepted and in progress, completed, cancelled), and the cancellation reason and who cancelled.
- **Trade history:** listings, offers and trades keep their own reference to the exact printing (the local variant row) and the grade, and to the collectors involved. They don't depend on the collection entry still existing, so history stays readable after an entry reaches zero and is removed. Provider-sourced fields stay on the variant row, separable from first-party trade records, so the provider's retention rules can still be honoured.
- **Providers:** vision, catalog and pricing each sit behind a small interface with a real implementation and a demo implementation. In v1 the only real vision provider is Grok. The provider is chosen explicitly in configuration (for example a `demo` setting). A real provider with a missing key shows a setup message. An `.env.example` with placeholders is committed. Real keys never are.

### Availability and concurrency (Q1)

- **Reservations are calculated, not stored.** An entry's free copies are its quantity minus the accepted trades, not yet completed or cancelled, that use it.
- One shared free-copy check is used for accepting an offer, creating a listing or offer, and removing copies.
- **Acceptance reserves the copies.** Acceptance is refused only when the listed entry or the offered entry has zero free copies. An entry with two copies, one already reserved in another trade, still has one free copy and can be accepted.
- **SQLite locking:** the database uses `IMMEDIATE` transaction mode with a 20-second timeout, which needs Django 5.1 or newer. Django ignores `select_for_update()` on SQLite. With `IMMEDIATE`, each atomic block takes the write lock before it reads free copies, so a second request waits and then sees the updated count.
- **Conditional status changes.** Every status change updates the row only if it is still in the expected state, for example pending to accepted. If no row changed, the request stops with a message. The same pattern keeps the completion swap to one run on retries and overlapping requests.
- **On acceptance,** in one transaction: recheck free copies for both entries, mark the offer and trade accepted, put the listing in trade, and decline competing pending offers with "the owner accepted another offer".
- **On completion,** which runs exactly once after both participants confirm receipt, in one transaction: subtract one outgoing copy and add one incoming copy for each participant. Raise an existing matching entry or create one, carrying the grade across. Remove entries that reach zero. Then close listings and pending offers that depended on a last copy that's now gone.
- **On cancellation:** the trade is cancelled and both reservations disappear with it. The reason is posted to the thread, which becomes read-only. The listing reopens with no pending offers only if the owner still has a free copy.

### Scan flow (Q5, Q11, LC-03 to LC-04a)

- **Upload:** a supported image type, up to 5 MB. It is handled in memory, sent server-side as base64, and then discarded, including any temporary upload file. Photo contents never reach the database, logs or Git. The image's real MIME type is detected from its contents, because a mislabelled file was found in LC-04.
- **Vision:** xAI Grok `grok-4.3`, with a stateless request (`store: false`) and a strict structured-output schema based on research §3.4. The schema includes `readable`, `card_number`, `name`, the confidences, `rarity_mark`, `parallel_hints`, `language` and `unreadable_reason`. Structured output with an image was confirmed to work in LC-03.
- **Code extraction:** the app pulls card codes out of the returned `card_number` with a pattern such as `\b(?:OP|ST|EB|PRB|P)\d{0,2}-\d{3}\b` and removes duplicates.
  - One code: search it.
  - More than one: the collector chooses.
  - None, or `readable` false: go to manual search.
- **Candidates:** search the catalog by the extracted code and show every row. Rarity, colour and parallel hints from the scan never filter candidates. At most they may be used to rank them.
- **Labels:** each candidate shows the full catalog name with its suffix, the set, rarity, finish and image. The label is never built from `printing` alone, because regular and parallel rows often share rarity and finish (LC-01, LC-04a).
- **Confidence:** Grok's self-reported confidence isn't used to skip confirmation. It reported "high" on every field, including the glare photo and the malformed numbers.
- **Catalog scope:** English printings only, from TCG API's `one-piece-card-game` catalog.
- **Non-English scans:** when the scan reports a language other than English, the app explains that only English printings are covered and offers manual search for an English printing. It still shows any candidates the code search found.
- **Images:** candidates, tiles and card detail show a placeholder wherever a live catalog image can't be displayed. Whether TCGplayer's watermarked images may be displayed or hotlinked is still open, so the placeholder is the default until that's settled. Embedded thumbnails are a follow-up once display permission is confirmed.
- **View on TCGplayer (story 92, LC-06):** each live search result (manual search and Scan Card) and the confirm page show a "View on TCGplayer" link to `https://www.tcgplayer.com/product/<tcgplayer_id>`. It opens in a new tab (`target="_blank"`, `rel="noopener noreferrer"`), and screen readers hear "(opens in a new tab)". It appears only for a live card whose `tcgplayer_id` is a positive whole number in ASCII digits. Demo cards and rows with a missing or malformed ID show no link. It is a plain link: nothing is fetched or embedded from TCGplayer. LC-07 later added it to My Collection and card detail, and story 94 to the trading pages' card layouts (see Optional live thumbnails).
  - **When thumbnails are allowed (user, 2026-12-07):** once a printing has a working thumbnail the app is permitted to display, that printing shows the thumbnail. The link then stays only as a fallback, for a printing whose image is missing or fails to load.
- **Optional live thumbnails (story 93, LC-07, user 2026-12-08):**
  - **Switch:** `LIVE_CARD_THUMBNAILS` in `.env`, `False` by default and in `.env.example`. Display permission is still unconfirmed (open decision 2), so it is meant for local review and grading only, not a deployment.
  - **Where:** live search results (manual search and Scan Card), the confirm page, My Collection's Wanted posters and View card details. (My Collection and card detail were added after the user's browser review; see the change log.)
  - **Trading (story 94, user 2026-12-08):** each card that a trading page already shows in the card layout gets the same thumbnail and fallback, from its saved `CardVariant` image URL. That covers:
    - **Listings:** the browse listings cards and the listed card on listing details.
    - **Offers:** the owner's pending offers and accepted offer, the "card you're offering" preview, and the maker's own pending offer.
    - **Trades:** both cards on the trade page, whether the trade is active, completed or cancelled.
  - **Trading pages that stay text-only:** the offer search results, the "your listings" and "your offers" rows, the trade summaries and the mark-sent confirmation. The change adds artwork only where a card is already displayed. Who can see each listing, offer and trade is unchanged, and opening these pages makes no catalog or pricing request.
  - **Saved cards:** My Collection and card detail use the `image_url` saved on the entry's `CardVariant`, so cards saved before thumbnails existed show their artwork too, with no migration or provider call. An older entry with no saved image URL shows the placeholder and the link.
  - **View on TCGplayer on saved cards:** My Collection and card detail now also show the link for a live printing with a valid `tcgplayer_id`, visible when thumbnails are off or the image is missing, hidden as the fallback when a thumbnail is shown. On a poster, screen readers hear the card's name in the link, since a grid holds many.
  - **Which image:** the exact printing's own `image_url` from TCG API, for any printing, not a list of tested cards. It is usable when it is an `https` URL with a host, no user name or password, no spaces or control characters, and at most 500 characters. Any host is accepted, because TCG API's docs show a different TCGplayer hostname from the one it returns today.
  - **How it loads:** the browser loads the URL unchanged, straight from the original host, with `referrerpolicy="no-referrer"`. The server never downloads, resizes, proxies or stores image files, so none can reach Git. The image is shown whole (`object-fit: contain`), so watermarks such as "SAMPLE" stay visible.
  - **Fallback:** when thumbnails are off, or a printing has no usable image URL, the placeholder and the View on TCGplayer link show as before. When a thumbnail is shown, the page still holds its placeholder and link, hidden. If the image fails to load, `static/js/thumbnails.js` removes it and shows them. Without JavaScript, the link stays visible.
  - **Demo cards** keep their self-made mock images.

### Catalog and prices (Q6, Q9, research §8)

- **Catalog and ungraded prices:** TCG API Free, server-side, with the key from the environment. Search by number or name uses `/v1/search`. Pricing arrives in the same search response (LC-01), so the confirmed row's price can be saved when the card is confirmed.
- **Which price field:** the app shows only `market_price`, with `market_price_as_of`. It never falls back to `low_price`, which can be an outlier (one was $30,000 in LC-01).
- **No-price wording:**
  - an unpriced entry: "No price estimate available"
  - a graded entry with no estimate for its exact grade: "No graded estimate available"
  - a collection total with no usable prices: "No estimate available"
- **Graded prices:** none on the Free plan. Graded entries show "No graded estimate available".
- **Refresh:** the card detail page refreshes a price that is missing or hasn't been checked successfully in 24 hours. A failed refresh keeps the last known price with its original date. After a failed refresh, the app waits **15 minutes** before trying that variant and grade again. This is the initial value and can be tuned later.
- **Attribution:** "Pricing data via TCG API", with the as-of date.
- **Quota:** 100 TCG API requests a day. Responses are cached and stored, and the 24-hour refresh keeps usage low. HTTP 429 shows the stored price, or "No price estimate available".

### My Collection design (prototype decision)

- **Wanted Poster is the approved My Collection design**, as recorded in `prototypes/README.md` on 2026-12-03. It replaces the user's earlier lean (Q15) toward Straw Hat Clean with Wanted Poster touches. The user chose Wanted Poster outright after comparing all three layouts. Straw Hat Clean and Ship's Log are not carried into the app.
- **Tile grid:** each tile is a poster with the card's name and suffix, number, printing and set, grade, quantity, price estimate, and reserved and available badges. An artwork area holds a placeholder wherever a live catalog image can't be displayed.
- **Controls above the grid:**
  - **Search my collection:** filters by name or card number. It is separate from catalog search.
  - **Sort by:** Newest added (default), Oldest added, Price high to low, Price low to high, Name A–Z, Name Z–A. Entries with no estimate sort last in both price sorts. Search and sort combine.
- **Poster look:** a thin, soft brown edge; gently wavy edges with small nicks and fine tears; amber and cream mottling; occasional faint creases; and on a few posters a barely lifted corner tip. Each poster's wear comes from a seed tied to that entry, so it stays the same across search and sort.
- **Readability rules (Q15):** wear stays restrained behind the text, and the grid stays aligned. Text must pass contrast checks. Statuses are written in words, not shown only by colour. No official logos, Jolly Roger or copied fonts.
- The prototype's extra layers inside each tile must not cost legibility or alignment in the real templates.

### Requirements agreed but not shown in the prototype

The prototype used invented cards and prices, had no card art, and didn't show these. They stay in scope for v1 and are designed directly in the templates, with **no further prototype pass** before planning:

- **Graded entries (Q7):** the grade is shown on the tile and on card detail. Graded entries show "No graded estimate available".
- **Partial collection total (Q16):** shown above the grid in the form "Estimated collection value: $X based on N of M copies", with the price date range. It leaves out copies with no estimate, counts reserved copies, keeps demo prices out of real totals and labels demo totals. It shows "No estimate available" when there are no usable prices.
- **Trade Detail (Q2, Q3, Q10):** shows both cards and grades, the status, the sent and received timeline, the sent and received buttons (with the sent confirmation dialog), Cancel with a reason (only while allowed), the message thread with its 1,000-character limit, and the Refresh trade button. Q15 suggested stamp-style status badges as the playful detail, written in words, which fits the Wanted Poster direction.

### Demo data command (story 90, decided 2026-12-07)

- **`manage.py seed_demo`** creates two demo collectors, `demo_ana` and `demo_ben`, with the published password `demo-collector-pass`; their sample collections from the fictional demo catalog; Ben's open listing of Swordsman Kaito (Reprint) with no offers; and a separate accepted trade, Ana's Captain Redbeard (Ungraded) for Ben's Captain Redbeard (Parallel), with neither card marked sent. It builds everything through the app's own services, in one transaction.
- **Marked accounts:** each account the command creates gets a `DemoAccount` marker. The command only ever changes marked accounts. If either username belongs to an unmarked account, it refuses before any change.
- **Reruns:** a normal rerun reports that the demo data already exists and changes nothing, so a walkthrough in progress, its messages and changed passwords are kept. `seed_demo --reset` deletes the demo collectors' collections, listings, offers, trades and messages, restores the published password, and rebuilds the starting state, in one transaction, so a failed rebuild leaves the previous state intact. Accounts, markers, shared card printings and price estimates are kept.
- **Refusals, before any change:** `DEBUG` off; any of `CATALOG_PROVIDER`, `VISION_PROVIDER` or `PRICING_PROVIDER` not `demo`; and, on `--reset`, any listing, offer (whatever its status) or trade between a demo collector and a non-demo one, since a reset would delete that shared history.

### URL and form behaviour

- All state changes are POST forms with CSRF protection. Pages reload after each action, with no live updates or polling.
- Status-changing actions check the role first:
  - signed in, to browse listings
  - the owner, to list, accept, decline or close
  - the offer maker, to withdraw
  - a participant, to view Trade Detail, post messages, mark sent or received, or cancel
- Access to another collector's entry, listing management or trade returns a not-found or forbidden response and never reveals collection contents.

### Testing

- Every external call (vision, catalog, pricing) is mocked in automated tests through the provider interfaces. Live provider checks stay documented separately in `docs/research/live-provider-checks.md`.
- Automated tests never read the providers, keys or thumbnail setting from the local `.env`: under `manage.py test` the settings use demo providers and blank keys (added 2026-12-08, after a live `.env` was found to reach the scan tests; see the change log).
- Tests cover:
  - the free-copy rule
  - refusal of accepting an offer that is already accepted
  - the quantity rule
  - each status transition and its access check
  - cancellation locking
  - the receipt undo
  - the exactly-once swap
  - code extraction (one, several or no codes)
  - price display rules (null `market_price`, graded, demo)
  - the partial total
  - uniqueness of ungraded entries
  - trade history after an entry reaches zero
- **Overlapping trade actions must be verified using separate database connections,** not only by calling the same code twice in one test. At minimum:
  - two acceptances competing for the last free copy: exactly one succeeds, and the other is refused with the reserved message
  - overlapping final receipt confirmations: the swap runs exactly once, and each collection changes by one copy each way
- These checks use a file-backed SQLite test database, so the connections really share and lock the same database, with the `IMMEDIATE` setting in force. External provider calls stay mocked in these tests too.

## Out of Scope

- **Japanese and other non-English printings.** Broader Japanese catalog coverage is unverified, and one Japanese OP05-119 printing was missing from the results.
- **Any vision provider other than Grok,** including the researched Claude Haiku 5.5 backup and TCG API's `/v1/identify`.
- **Graded prices from paid sources** (TCG API Pro, Scrydex, JustTCG, PriceCharting). Graded estimates stay unavailable unless the user later approves a paid plan.
- **Collector-entered values or "your note" prices.**
- **Raw card condition** (near mint, played) and editing an entry's grade in place.
- **Trades of more than one copy per side,** counteroffers, and viewing another collector's collection.
- **More than one open listing per entry,** and listing notes.
- **Public listing browsing** for visitors who aren't signed in.
- **Real-time chat,** automatic refresh, unread badges, and attachments in messages.
- **Storing card photos** in any form.
- **Importing the whole catalog.** No openly licensed dataset was found.
- **Password reset by email.** This is a known limitation, and an admin can reset passwords.
- **Lost shipments and disputes after a card is marked sent.** These are a documented known limitation.
- **Scraping any website** for card data or prices.

## Further Notes

### Open decisions

These don't block planning. Each one has a default the plan can build on.

1. **Grading companies and grade values:** Q7 proposed PSA, BGS, CGC and "Other" with a numeric grade. The user confirmed that companies and grades are kept separate, but not the exact list, or whether half grades are allowed. Until decided, the plan should keep the list and grade values easy to change. **Settled 2026-12-03:** PSA, BGS, CGC and Other, grades 1–10 in half steps, plus Ungraded, kept in `collection/grades.py`.
2. **Live catalog image permissions:** TCGplayer images carry a large "SAMPLE" watermark (LC-02), the provider grants no rights to the artwork, and TCG API's licence doesn't address hotlinking. Whether to display or hotlink them is open. Until it's settled, the app shows placeholders. Images are never stored locally. **Settled for v1 (user, 2026-12-07): placeholders stay.** Re-checked on 2026-12-07: TCG API's [licensing page](https://tcgapi.dev/legal/licensing/) (updated 2026-12-02) still says "we do not and cannot grant you rights to the artwork itself", and none of its pages address hotlinking. **Re-checked again in LC-06 (2026-12-07):** the regular, Parallel and TR images for OP07-109 are distinct and match their printings, but no source grants display rights. TCGplayer's own terms couldn't be read directly, and Bandai's site says its images "may not be reproduced without permission". Placeholders stay. A "View on TCGplayer" link was added instead (story 92). Embedded thumbnails wait until display permission is confirmed with TCG API and, ideally, TCGplayer. When they're allowed, the link stays only as a fallback for missing or broken images (user, 2026-12-07). **Optional local thumbnails (user, 2026-12-08, LC-07):** permission is still unconfirmed, but the user asked for an opt-in thumbnail mode, off by default, to use during grading (story 93). The default experience is unchanged: placeholders and the View on TCGplayer link.
3. **Provider retention questions:**
   - **TCG API, re-checked 2026-12-07:** the [pricing page](https://tcgapi.dev/pricing/) lists the Free plan as "Non-commercial use only"; the [licensing page](https://tcgapi.dev/legal/licensing/) (updated 2026-12-02) says that after cancelling you must "delete cached raw records (prices, history, catalog rows sourced from us) within 30 days"; and the [terms](https://tcgapi.dev/legal/terms/) (updated 2026-11-10, §2) require account holders to be at least 18. These are recorded in the README's known limitations. Still to do before relying on live data: confirm that the app is non-commercial, which the Free plan requires along with an account holder aged 18 or older. Decide whether to email TCG API about the cancellation rules (research §4.5): whether card IDs count as "your own catalog mappings", whether collector-confirmed names and numbers count as first-party data, and whether the Free plan counts as an "active subscription". After cancelling, provider-sourced card details would have to be deleted within 30 days, leaving entries unnamed. Trade history keeps its first-party records either way.
   - **xAI:** the 30-day photo retention, the zero-retention option for admins, and the no-training claim come from the research agent's first draft and weren't re-checked. xAI's docs now name "SpaceXSI" as the operator, which needs confirming. **Re-checked 2026-12-08 (LC-08):** the developer [security FAQ](https://docs.grok.com/developers/faq/security) still says API requests and responses are kept for 30 days, that API data isn't used for training without explicit permission, and that a team admin can enable ZDR. The binding terms, privacy policy and DPA returned HTTP 403 and couldn't be read, and the operator is still named only "SpaceXSI". **User decision (2026-12-08):** one live scan was allowed on the FAQ as it stands, treating the upload as kept for the default 30 days. Still open: reading the binding terms and confirming the operator before relying on live scanning.

### Unverified provider assumptions

None of these blocks planning. Each is checked live and recorded in `docs/research/live-provider-checks.md`, separately from the automated tests.

- **Scan test counts so far (LC-03, LC-04 and LC-04a):**

  | Measure | Count |
  |---|---|
  | Grok scan runs | **5** (P-01 in LC-03, P-02 to P-05 in LC-04). All 5 returned a schema-valid reading. |
  | Unique test images | **4 confirmed, possibly 5.** P-03 matched P-01's size, dimensions and reading but couldn't be confirmed by hash, so they are most likely the same image. |
  | Clear-photo runs | **4** (P-01, P-03, P-04, P-05), on most likely 3 unique images |
  | Clear runs with the exact printing in the candidates | **3 of 4** with the exact text Grok returned (P-04 found 0 rows). **4 of 4** after code cleanup in LC-04a, which reused the saved P-04 reading and made no new scan. |
  | Glare runs | **1** (P-02). Its code was correct after cleanup, but the Japanese printing isn't in the English catalog, so it was recorded as a catalog gap. |
  | Planned test set | **20–30 unique images** |

- **The 90% target on clear photos stays unverified.** Too few unique images have been run to measure it.
- **ID stability across days is unverified.** The same IDs came back within one day only. LC-01 and LC-02 are the baselines.
- **Single-variant price refresh:** which TCG API call refreshes one variant's price cheaply hasn't been tested. Searching by number and matching the ID costs 1 request.
- **Lower Grok reasoning settings** might cut the 8–16 s latency and the ~$0.003 per scan. This hasn't been tested.
- **Broader Japanese coverage** is unverified and out of scope for v1.

### UI verification

- **Search and sort on Wanted Poster** passed the user's browser checks in the prototype before the final styling passes, and weren't re-run afterwards. Recheck them in the browser once the real My Collection template exists: the price sorts with entries without estimates last, and search combined with sort.
- Check that poster wear stays readable and the grid stays aligned with real card names, graded entries and the partial total.
- Record the checks, steps, results and any corrections in the verification notes.

### Sample data

Confirmed catalog rows from the live checks can seed realistic examples, such as OP07-109 (11 printings, including a reprint and TR), OP12-031 (regular and alternate art) and OP01-016 (regular and parallel). Demo mode uses self-made mock card images, including a same-number regular and parallel pair, and no real card artwork.

### Change log

- **2026-12-03, first draft:**
  - Written from the /grill-me interview, the provider research and live checks, and the approved prototype.
  - Records Wanted Poster as the My Collection design, replacing the Q15 lean toward Straw Hat Clean.
  - Records the English-only scope and card-code extraction from LC-04a.
  - Includes graded entries, the partial total and Trade Detail as requirements, even though the prototype didn't show them.
- **2026-12-03, revision after the user's review:**
  - **Trade history approved:** listings, offers and trades keep the exact printing and grade after the collection entry reaches zero. Provider-sourced data stays separable for retention rules. Restated that acceptance reserves copies and the swap runs exactly once after both receipts.
  - **Uniqueness:** one entry per owner, exact printing and grade, including Ungraded, with Ungraded stored as an explicit value.
  - **Acceptance wording corrected:** acceptance is refused only when either entry has zero free copies. A reservation on another copy doesn't block an entry that still has one free.
  - **Concurrency testing:** replaced "tests can't run two requests at the same moment" with a requirement to verify overlapping trade actions using separate database connections, covering competing acceptances and overlapping final receipts. Provider calls stay mocked.
  - **Scope settled:** Trade Detail, graded entries and the partial total stay in v1 with no further prototype pass. Demo mode uses self-made mock card images. Placeholders appear wherever live catalog images can't be displayed. Grok is the only vision provider in v1.
  - **Prices:** the 15-minute failed-refresh cooldown is the initial value. The three no-price messages are fixed.
  - **Non-English scans:** the app explains the English-only scope and offers manual search for an English printing.
  - **Test counts reconciled** with LC-03, LC-04 and LC-04a, separating scan runs from unique images. The earlier "3 of 3 clear photos" figure was wrong. The 90% target stays unverified.
  - **The search and sort recheck** moved from provider assumptions to UI verification. The price-sort story (34 in the first draft, now 36) was simplified.
  - **Open decisions reduced** to grading companies and half grades, live image permissions, and provider retention questions. The rest were settled above. Three stories were added (non-English scans, image placeholders and trade history), so the stories were renumbered, 1 to 91.
- **2026-12-07, Phase 12 (the final phase):**
  - **Demo data command:** added the [Demo data command](#demo-data-command-story-90-decided-2026-12-07) section. Story 90 asked only for a command "safe to rerun". The user decided how: a rerun keeps the walkthrough's progress and changed passwords; an explicit `--reset` rebuilds the starting state in one transaction; the command marks the accounts it creates (`DemoAccount`, a new model) and only ever changes those; and it refuses, before any change, outside `DEBUG` and demo mode, on an unmarked demo username, or when a reset would delete history shared with a non-demo collector. **Why:** the demo password is published in the README, so the command must never touch a real account, run beside live data, or delete another collector's trade history.
  - **Open decision 2 settled for v1:** live catalog images stay as placeholders (user). **Why:** TCG API still grants no rights to the artwork, and hotlinking isn't addressed.
  - **Open decision 3:** TCG API's non-commercial, 30-day deletion and age terms were re-checked against the current pages, cited above, and recorded in the README's known limitations. xAI's terms weren't re-checked, because no live scan was run.
- **2026-12-07, after the final phase: View on TCGplayer link (LC-06):**
  - **What changed:** story 92 and the [View on TCGplayer](#scan-flow-q5-q11-lc-03-to-lc-04a) decision were added. Live search results and the confirm page link to the exact printing's TCGplayer product page in a new tab. Placeholders stay everywhere.
  - **Why:** the user wanted a way to compare artwork between similar printings, such as OP07-109's regular, Parallel and TR, without the app displaying images it has no permission to show. LC-06 confirmed that each `tcgplayer_id` maps to its exact product. It also found no source granting display or hotlinking rights.
  - **Not changed:** embedded thumbnails stay out until display permission is confirmed (open decision 2). Once they're allowed, the link becomes a fallback for missing or broken images only (user).
  - **Verified:** the user approved it in the browser. See [the verification notes](../docs/verification/post-v1-tcgplayer-link.md).
- **2026-12-08, after the final phase: optional live thumbnails (LC-07):**
  - **What changed:** story 93 and the [optional live thumbnails](#scan-flow-q5-q11-lc-03-to-lc-04a) decision were added. With `LIVE_CARD_THUMBNAILS=True` in `.env`, live search results and the confirm page show each printing's own catalog image, loaded from its original host. The placeholder and View on TCGplayer link become the fallback for a missing or broken image, as the user asked on 2026-12-07.
  - **Why:** the user wanted to compare artwork in the app while grading, for any printing, without waiting for display permission to be confirmed.
  - **Not changed:** the default is off, so the app still shows placeholders unless a local `.env` turns thumbnails on. Images are never stored. Listings, offers and trades keep the placeholder. Open decision 2 stays open for any default-on or deployed use.
  - **Extended after the user's browser review (same day):** the user saw the artwork in search, but their saved Monkey.D.Luffy (TR) still said "Image not shown" on its Wanted poster. They asked for thumbnails on My Collection and View card details too, from the saved image URL of the exact printing, including cards already saved, with the placeholder and View on TCGplayer link as the fallback. Card detail and the posters therefore also gained the View on TCGplayer link, which story 92 had kept to search and confirm.
  - **Verified:** the user verified search, then My Collection and View card details, in both modes. See [the verification notes](../docs/verification/post-v1-live-thumbnails.md).
- **2026-12-08, after the final phase: first live Grok scan through the app (LC-08):**
  - **What changed:** no behaviour or scope changed. Open decision 3's xAI item was re-checked and updated, and the first live scan through the app is recorded.
  - **Why:** the Grok scanner had only been tested against mocked responses and demo mode. The user allowed one live scan after reviewing the retention terms (LC-08).
  - **Verified:** the user's browser check passed. One live scan of P-01 read OP07-109 and listed all 11 printings. Nothing was saved until Confirm, which saved 704647 once, for a separate test account. See [the live checks](../docs/research/live-provider-checks.md) and [the verification notes](../docs/verification/post-v1-live-grok-scan.md).
- **2026-12-08, after the final phase: thumbnails on the trading pages:**
  - **What changed:** story 94 was added, and the optional live thumbnails decision now covers trading. With `LIVE_CARD_THUMBNAILS` on, each card that a trading page already shows in the card layout gets its exact printing's saved artwork, with the placeholder and View on TCGplayer link as the fallback. With it off, those cards show the placeholder and a visible link.
  - **Why:** after the LC-08 browser check, the user wanted card artwork throughout trading, so both collectors can see what they're trading.
  - **Not changed:** who can see each listing, offer and trade. Opening a trading page still makes no catalog or pricing request. Text-only rows stay text. The default is still off, and open decision 2 stays open.
  - **Found while running the checks:** with `VISION_PROVIDER=grok` left in `.env` from the LC-08 browser check, nine scan tests failed. Those tests don't pin a provider, so they used the real Grok key and, through the live catalog setting, TCG API; real requests were very likely sent with the app's synthetic demo sample images. The test settings now ignore `.env`'s providers and keys (see Testing), and a test checks this.
  - **Verified:** automated tests and the five checks. The user verified one trade in the browser, from listing to completion: both cards showed the correct artwork, and the placeholders and links returned with thumbnails off. See [the verification notes](../docs/verification/post-v1-trading-thumbnails.md).
- **2026-12-08, after the final phase: My Collection pagination:**
  - **What changed:** story 95 was added. My Collection shows 12 entries a page. Search and sort run on the whole collection first, then the results are split into pages. The First, Previous, Next and Last links keep the search and sort. The search and sort form has no page field, so a new search or sort starts on page 1. A missing, non-numeric or below-1 page shows page 1, and a page past the end shows the last page. With a search, the count reads, for example, "Showing 1–12 of 13 matching entries · 14 in your collection".
  - **Why:** the user asked for it, so a large collection doesn't become one very long page.
  - **Not changed:** the estimated collection value and the demo estimate still cover the whole collection, whatever page, search or sort is shown. Sort options, search rules, owner scoping and poster wear are unchanged. My Collection still never calls a provider.
  - **Verified:** automated tests with 14 entries (`PaginationTests`) and the five checks. The user tested pagination in the browser, and it worked. See [the verification notes](../docs/verification/post-v1-collection-pagination.md).

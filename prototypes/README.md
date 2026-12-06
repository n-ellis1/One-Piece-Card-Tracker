# Prototypes

## my-collection-layouts.html

Standalone UI prototype for My Collection (fictional sample cards, no card artwork, nothing saved). Open with `start prototypes\my-collection-layouts.html`.

### Final decision: Wanted Poster is approved for My Collection (2026-12-03)

Compared three layouts: Straw Hat Clean (table), Wanted Poster (tile grid), and Ship's Log (list with detail pane). The user chose **Wanted Poster**, and it is the default view. The other two stay behind the switcher for comparison only. They were not refined after the choice.

**The user approved the visual design** after the final styling pass and said to keep it for My Collection.

**What was and was not checked:**

- The user ran browser checks on the controls and Manual Search changes and reported that they passed, so search and sort worked at that point. The checklist Claude gave them was: price sorts keeping cards with no estimate last, search combined with sort, Manual Search cancel leaving the collection unchanged, and Confirm adding a card or raising its quantity. The user reported only the overall result, not each item.
- **The checks were not repeated after the final styling passes.** Those passes only changed how the tiles look (edges, curls, mottling), and the markup now has extra layers inside each tile. Headless screenshots showed the page loading and rendering with the controls in place, but nobody re-ran search and sort. Re-check them once the real Django templates exist.
- **Rechecked in the app (2026-12-06, Phase 6):** the real My Collection template passed the user's browser review, including both price sorts with unpriced cards last and search combined with sort. See `docs/verification/phase-06.md`.

### What the prototype informed

- **Manual Search follows the Scan Card flow.** Selecting a result opens a confirmation step. Only Confirm adds the card or raises its quantity. Cancel leaves the collection unchanged. This matches the rule that the collector must confirm the exact variant before saving.
- **Collection controls on Wanted Poster.** "Search my collection" filters saved cards by name or card number, and is separate from Manual Search, which finds new cards. "Sort by" offers Newest added (default), Oldest added, Price high to low, Price low to high, Name A–Z, and Name Z–A. Both price sorts put cards with no estimate last. Search and sort work together.
- **Missing prices show "No price estimate"** and never block display or saving.
- **Each poster has its own wear, kept stable across search and sort.** Wear comes from each card's own seed: wavy edges, small nicks and fine tears, a thin soft brown edge line, amber and cream mottling, an occasional faint crease, and a barely lifted corner tip on two posters. The wear is kept restrained so the name, printing, quantity and price stay easy to read. The grid stays aligned.

### Reference

The paper treatment (cream paper, worn rim, warm staining) was guided by a local reference image, `Poster Template.webp`, which is not stored in this repo. Only the paper treatment was borrowed. The reference's heading, hat and figure were not used.

### Not decided or not done

- No PRD exists yet. Carry this decision into it when it is written.
- Real card artwork is not shown yet. The tiles keep an "(artwork later)" placeholder. The open question about TCGplayer's "SAMPLE"-watermarked images is in `HANDOFF.md`.
- The prototype uses invented sample cards and sample prices, not the confirmed catalog rows from `docs/research/live-provider-checks.md`.
- Not yet shown: graded entries, the partial collection total, and Trade Detail.

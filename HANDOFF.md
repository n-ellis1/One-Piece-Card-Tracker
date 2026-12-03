# Handoff: write the PRD (My Collection direction is approved)

**Next session goal:** run `/to-prd` to write the PRD, then `/prd-to-plan`. The user has now reviewed the My Collection prototype and approved the **Wanted Poster** design, so the review this file used to wait for is done.

## Read first

- [PROMPTS.md](PROMPTS.md):
  - **2026-12-03 prototype entry (newest):** the My Collection prototype session, from the first request to the approval.
  - **2026-12-03 live provider checks entry:** the live TCG API and Grok results and decisions.
  - **2026-12-01 /grill-me entry:** **Q15** defines the three directions and the prototype rules. **Q16** sets the collection total: a partial total that shows its coverage. **Q7** makes each collection entry a variant plus its grade. **Q9** covers stored prices with their source and date.
- [prototypes/README.md](prototypes/README.md): the final design decision, what was checked, and what is still open.
- [prototypes/my-collection-layouts.html](prototypes/my-collection-layouts.html): the saved prototype. Open it with `start prototypes\my-collection-layouts.html`.
- [docs/research/one-piece-api-options.md](docs/research/one-piece-api-options.md): the provider research. §8 holds the decisions, including the photo-to-candidate flow, the card-code cleanup and the English-only scope.
- [docs/research/live-provider-checks.md](docs/research/live-provider-checks.md): LC-01 to LC-04a, with real catalog rows that can serve as sample data.
- [CLAUDE.md](CLAUDE.md): project rules.

## Current state

- **Design decision: Wanted Poster for My Collection, approved by the user.** It is the default view. Straw Hat Clean and Ship's Log stay in the prototype's switcher for comparison only and were not refined.
- **What the approved My Collection screen has:**
  - Tile grid of posters with name, number, printing, quantity, price estimate, reserved and available badges, and an "(artwork later)" placeholder.
  - **Search my collection:** filters saved cards by name or card number, separate from Manual Search.
  - **Sort by:** Newest added (default), Oldest added, Price high to low, Price low to high, Name A–Z, Name Z–A. Both price sorts put cards with no estimate last. Search and sort work together.
  - **Scan Card and Manual Search:** both end in a confirmation step. Only Confirm adds the card or raises its quantity. Cancel changes nothing.
  - **Poster look:** thin, soft brown edge, wavy edges with small nicks and fine tears, amber and cream mottling, occasional faint creases, and a barely lifted corner tip on two posters. Each poster's wear comes from its own seed and does not change on search or sort.
- **Verification status:** the user reported that the browser checks of search, sort and Manual Search passed, **before** the final styling passes. The styling passes were approved visually. Search and sort were not re-run after them. Only headless screenshots confirmed the page still renders. Re-check them when the real templates exist.
- **Provider testing is done for now.**
  - **Vision:** Grok `grok-4.3`.
  - **Catalog and ungraded prices:** TCG API Free.
  - **Graded prices:** unavailable. The app shows "No graded estimate available".
- **Still unverified:**
  - **The 90% accuracy target on clear photos.** Only 5 photos have run, against the planned 20–30.
  - **Whether IDs stay the same across days.** LC-01 and LC-02 are the baselines for a later repeat.
  - **Broader Japanese catalog coverage.** Out of scope, because the first version is English-only.
- **Findings that affect the layout:**
  - Regular and parallel printings often share rarity and finish. Only the name suffix, the set and the image tell them apart, so show the **name with its suffix and the set** for each entry.
  - Some variants have no market price. Show a clear no-price message, and show "No graded estimate available" for graded entries.
  - Show prices with their date, for example "as of 2026-12-03", along with "Pricing data via TCG API".
- **Still to build:** no PRD, plan, Django project or `.env.example` exists yet.
- **Uncommitted work** (nothing is staged, so ask the user before staging or committing):
  - `HANDOFF.md`
  - `PROMPTS.md`
  - `docs/research/`, including `live-provider-checks.md`
  - `prototypes/` (the prototype and its README)
  - an earlier edit to `.claude/skills/handoff/SKILL.md`

## Next session steps

1. **Run `/to-prd`** from the conversation, `PROMPTS.md` and the research. In the PRD, record the My Collection direction (Wanted Poster, with the controls above) and why.
2. **Carry these into the PRD:**
   - The prototype was narrower than Q15's checklist. It uses invented cards and prices, no card art, and no graded entries, partial collection total or Trade Detail. Decide whether those belong in the PRD as requirements or in a later prototype.
   - The user chose Wanted Poster. Their earlier lean (Q15) was Straw Hat Clean with Wanted Poster touches. Note the change.
   - Wanted Poster's parchment wear uses extra layers inside each tile. Keep the card name, printing, quantity and price readable in the real templates, and keep the grid aligned.
3. **Then `/prd-to-plan`** for the phased implementation plan, and ask the user before staging or committing.

## Open items for the user

- **Whether to prototype Trade Detail** before or after the PRD. Q15 planned it, but this session covered only My Collection.
- **Whether TCGplayer's "SAMPLE"-watermarked images are acceptable** once card art is added, and whether to hotlink them (LC-02).
- **Whether graded entries and the Q16 partial collection total need a prototype pass** before the plan.
- **Carried over from earlier handoffs:**
  - Whether to email TCG API the cancellation questions in research §4.5.
  - Confirming the app is non-commercial, which the Free plan requires.

## Suggested skills

- `/to-prd`: the next step.
- `/prd-to-plan`: after the PRD.
- `/grill-me`: only if the user wants to settle the open questions above first.

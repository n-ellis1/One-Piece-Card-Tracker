# Handoff: /prototype UI comparison for My Collection

**Next session goal:** run `/prototype` to build a static HTML/CSS comparison of the **My Collection** screen in three style directions:

- **Straw Hat Clean**
- **Wanted Poster**
- **Ship's Log**

**The user will review the layouts before the PRD is written.** Don't start `/to-prd` until the user has reviewed them and recorded their choice.

## Read first

- [PROMPTS.md](PROMPTS.md):
  - **2026-12-01 /grill-me entry:**
    - **Q15** defines the three directions and the prototype rules. Read it rather than repeating it here.
    - **Q16** sets the collection total: a partial total that shows its coverage.
    - **Q7** makes each collection entry a variant plus its grade.
    - **Q9** covers stored prices with their source and date.
  - **2026-12-03 live provider checks entry:** this session's results and decisions.
- [docs/research/one-piece-api-options.md](docs/research/one-piece-api-options.md): the provider research. §8 holds the decisions, including the 2026-12-03 photo-to-candidate flow, the card-code cleanup and the English-only scope.
- [docs/research/live-provider-checks.md](docs/research/live-provider-checks.md): LC-01 to LC-04a. These are the live TCG API and Grok results, with real catalog rows that can serve as realistic sample data.
- [CLAUDE.md](CLAUDE.md): project rules. A prototype must be saved, with a note on the decision it informed.

## Current state

- **Provider testing is done for now.**
  - **Vision:** Grok `grok-4.3`.
  - **Catalog and ungraded prices:** TCG API Free.
  - **Graded prices:** unavailable. The app shows "No graded estimate available".
  - Every English card tested so far appeared in the candidate list, and the collector confirmed the exact printing.
- **Still unverified:**
  - **The 90% accuracy target on clear photos.** Only 5 photos have run, against the planned 20–30.
  - **Whether IDs stay the same across days.** LC-01 and LC-02 are the baselines for a later repeat.
  - **Broader Japanese catalog coverage.** This is out of scope, because the first version is English-only.
- **Findings that affect the My Collection layout:**
  - Regular and parallel printings often share rarity and finish. Only the name suffix (for example "(Parallel)" or "(Alternate Art)"), the set and the image tell them apart, so show the **name with its suffix and the set** for each entry.
  - Some variants have no market price. Show **"No price available"** for those, and show **"No graded estimate available"** for graded entries.
  - Show prices with their date, for example "as of 2026-12-03", along with "Pricing data via TCG API".
- **Still to build:** no code, Django project, `.env.example`, PRD, plan or prototype exists yet.
- **Uncommitted work** (nothing is staged, so ask the user before staging or committing):
  - `HANDOFF.md`
  - `PROMPTS.md`
  - `docs/research/`, including the new `live-provider-checks.md`
  - an earlier edit to `.claude/skills/handoff/SKILL.md`

## Next session steps

1. **Run `/prototype`** for My Collection in the three directions. Follow Q15's rules:
   - Use the same sample cards, buttons and statuses in every theme.
   - Leave out card art on the first pass.
   - Use plain HTML and CSS.
   - Check contrast, and make statuses say their state in words.
   - Use no official logos, Jolly Roger or copied fonts.
   - Include the Q16 partial collection total and a mix of entries: ungraded and graded, with a price and without one, and a reserved copy.
   - The confirmed cards from LC-03 and LC-04 make good samples: Luffy TR (Two Legends), Nami (Parallel) (Romance Dawn) and Tashigi (Alternate Art) (Legacy of the Master).
2. **Show the user all three** and let them review. Their earlier lean was Straw Hat Clean with Wanted Poster touches: red status stamps, with parchment limited to headings, badges or small accents (Q15).
3. **Record the decision:** what was chosen, which parts were mixed in, and why. Save it in the prototype notes, as CLAUDE.md requires.
4. **Only then** move on to `/to-prd`, then `/prd-to-plan`.

## Open items for the user

- **Whether the prototype also covers Trade Detail.** Q15 planned mockups of My Collection *and* Trade Detail, but this session's request named only My Collection.
- **Whether TCGplayer's "SAMPLE"-watermarked images are acceptable** once card art is added, and whether to hotlink them (LC-02).
- **Carried over from the last handoff:**
  - Whether to email TCG API the cancellation questions in research §4.5.
  - Confirming the app is non-commercial, which the Free plan requires.

## Suggested skills

- `/prototype` (`.claude/skills/prototype/SKILL.md`): the next step.
- `/to-prd`: only after the user has reviewed the prototype.
- `/prd-to-plan`: after the PRD.

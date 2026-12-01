CLAUDE.md
Project
One Piece Card Collection Tracker is a Django app for collectors who want to identify their cards, check available prices, manage a private collection, and arrange one-for-one trades.
Phase 2 design process

- Start with the user's own /grill-me prompt. Then research, prototype, write the PRD, and make a phased implementation plan before building the app.

- Record research questions, source links, findings, and the decisions they support. Evaluate vision accuracy and cost, exact-variant catalog coverage, and whether reliable ungraded and graded pricing is available. Check provider access, usage limits, and terms before choosing.

- Save at least one UI or logic prototype and explain the decision it informed. Test photo recognition with real examples, including glare and similar variants.

- Once created, read the PRD and phase plan before changing behavior. Update the PRD whenever scope changes and record what changed and why. Use the README to point readers to the project artifacts.
Stack and integrations
Use Python, Django, uv, SQLite, Django templates and CSS, and Ruff. Document setup and exact commands in the README as they become available. Choose the vision, catalog, and pricing providers after research and prototype results.

- Use the vision API to extract identifying details for a catalog search. Show candidate variants and require the collector to confirm the exact match before saving. Offer manual search by name or card number.

- Use the pricing source for the confirmed variant. Show the source and date when available, and label graded estimates by grade. Missing prices must never block saving. Keep saved collections browsable when providers are unavailable.

- Keep external calls server-side and mock them in automated tests. Document live provider checks separately. Commit an .env.example with placeholders when configuration is needed. Keep real keys, credentials, uploaded user photos, and private trade messages out of Git and project logs.
Collection and trading rules

- Scope collection reads and writes to the signed-in owner. Track exact card variants separately. Adding an existing variant increases its quantity. Reject removals above the available quantity and remove collection entries when the quantity reaches zero.

- Let collectors list or offer any exact variant they own with an available copy, including their only copy. Show only the card they choose to list. The version being planned supports one copy per side.

- The listing owner can accept or decline an offer. The offer maker can withdraw while it is pending. On acceptance, recheck both copies, reserve them, and close the listing to competing offers. Block quantity changes or other trades that would consume reserved copies.

- After acceptance, give only the two participants access to the trade's message thread so they can arrange a meetup or shipping. Settle accepted-trade cancellation rules during design. An authorized cancellation releases the reservations without swapping cards.

- Complete the trade when both collectors confirm receipt. In one database transaction, subtract one outgoing copy and add one incoming copy for each collector. Increase an existing incoming entry's quantity or create it when needed. Apply the swap only once, including on retries or overlapping requests.
Implementation and verification
Work on one planned phase at a time. Use /implement with the PRD and plan, and use /tdd where it fits. When the Django project and Ruff are set up, run these checks from the repo root along with any phase-specific checks:

uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py test
uv run ruff check .
uv run ruff format --check .

- Verify the phase in the browser before moving on. Ask the user to try the phase's workflows and confirm the result. Record checks, reproduction steps, results, and corrections in the verification notes.

- Document at least one significant change the user requests after manual verification. Record what they observed, how they redirected the work, what changed, and how the revised behavior was verified.

- Update the plan and any affected docs when a phase is complete. Use one commit per completed implementation phase and push it before starting the next phase. Get the user's go-ahead before staging, committing, or pushing.

- For final review, compare the app against the PRD and assignment, run the full checks, and verify core workflows, validation, and access rules in the browser. Document scope changes and known limitations. Provide setup steps, sample data, and demo account access in the README. The user writes REFLECTION.md in their own words.

AI session log
Follow the instructions at the top of PROMPTS.md. Before the user runs /clear or ends a session, append the missing conversation in order, including both the user's messages and Claude's replies. Preserve prior entries and check the update for gaps and secrets. If part of the conversation is unavailable, flag the gap while the session is still open so the user can export it. At the start of a new session, read the log for project context.
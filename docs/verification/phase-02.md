# Phase 2 verification: manual search → confirm → saved entry (demo catalog)

- **Date:** 2026-12-06
- **Plan section:** [Phase 2](../../plans/one-piece-card-tracker.md#phase-2-manual-search--confirm--saved-entry-demo-catalog)
- **User stories:** 3, 12 (how candidates are displayed), 19–24, 33, 53, 86, 91.
- **Result:** passed. All five checks pass, and the user verified Phase 2 in the browser and reported "Phase 2 passed my browser checks."

## Decisions made during the phase

- **Signed selection token (user request, 2026-12-06):** choosing a search result carries the candidate's catalog details to the confirm step in a signed token, so picking a printing writes nothing and makes no second provider request. At the user's request the token is tied to the signed-in collector and expires after 10 minutes (`SELECTION_MAX_AGE` in `collection/selection.py`). An expired, tampered or other-user token goes back to search with a message and writes nothing.
- **Ungraded is stored explicitly:** `grading_company = UNGRADED` with an empty grade, never NULL, so the database's uniqueness rule catches duplicate Ungraded entries.
- **Database rules on `CollectionEntry`:** one entry per owner, printing, company and grade; Ungraded has a blank grade and every grading company has one; quantity is at least 0.
- **Migration:** `collection/migrations/0001_initial.py` was regenerated with the constraints, because it hadn't been applied anywhere or committed (user's rule: regenerate only in that case).
- **`.env.example` placeholder:** a `TCGAPI_KEY` still set to the `your-…` placeholder counts as missing and shows the setup message.
- **Live images:** TCG API images stay behind a placeholder ("Image not shown") until PRD open decision 2 is settled. Demo cards show self-made SVG mock images.

## TDD (user approved the three behaviors, and reviewed each failing test before its fix)

| # | Behavior | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | Same printing and grade raises quantity; a new grade is a new entry | `collection.tests.ConfirmAddsCopiesTests` | The confirm save step was an empty stub: `[] != [('Captain Redbeard', 'UNGRADED', '', 1)]` | `add_confirmed_copy` in `collection/services.py`: save the variant, get or create the entry, `F()` increment, in one atomic block |
| 2 | Ungraded has no grade; graded copies need 1–10 in half steps | `collection.tests.GradeValidationTests` | Ungraded + 9, PSA with no grade and BGS with no grade were saved (`7 != 6 : nothing is written`) | Cross-field check in `GradeForm.clean()` |
| 3 | The database refuses a second Ungraded entry for the same owner and printing | `collection.tests.EntryUniquenessTests` | `AssertionError: IntegrityError not raised` | `UniqueConstraint(owner, variant, grading_company, grade)` |

**Correction during TDD:** the first run of test 2 compared every rejected case with one count taken up front, so the three bad saves also failed the five later cases. Each rejected case now compares the count just before and after its own request. The assertion's meaning didn't change. This was reported to the user before their review.

**Test-side fixes after the ordinary tests were written:** seven new tests failed on test problems, not app bugs. Apostrophes are HTML-escaped (`&#x27;`), so messages are now read from the response context. `assertRedirects` was fetching the redirect target and using up the flash message. In the owner-scoping test, Alice's unshown flash messages carried over in the test client's cookies to Bob's page; her redirects are now followed, as a browser would.

## Automated checks (run by Claude)

All five CLAUDE.md checks passed from the repo root on 2026-12-06:

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 40 tests, all pass |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 52 files already formatted |

Every catalog request in the tests is mocked (`urllib.request.urlopen` is patched). No real HTTP call is made.

## Browser verification (by the user)

The user ran the app locally in demo mode and reported the overall result. They didn't report each step separately, so the steps below are the checklist Claude gave them, and the result is the user's overall verdict. Step 7 (waiting out the 10-minute expiry) was marked optional in that checklist; the expiry is also covered by automated tests.

**Setup:**

```
uv run python manage.py migrate
uv run python manage.py runserver
```

| # | Step | Expected |
|---|---|---|
| 1 | Search for `OP99-001`. | Two results: "Captain Redbeard" and "Captain Redbeard (Parallel)", each with the set, rarity SR, finish Foil, the mock image and the demo label. |
| 2 | Select the regular printing, then **Cancel**. Try again and use **Back to results**. | My Collection is unchanged. Back returns to the OP99-001 results. |
| 3 | Select the regular printing and **Confirm** as Ungraded. Add it again. | "Confirming adds a new entry", then the entry at quantity 1. The second time, "You already own 1 at Ungraded. Confirming makes it 2", then quantity 2. |
| 4 | Add the same printing as PSA 10. Try PSA with no grade, and Ungraded with a grade. | PSA 10 appears as its own entry. Both bad combinations show an error and no Confirm button. |
| 5 | Add the parallel. | It appears as its own entry. |
| 6 | Search by name (`redbeard`, `Kaito`) and by number. | Name search finds the same printings; `Kaito` shows the reprint with its own set. |
| 7 | Open a confirm page, wait more than 10 minutes, then Confirm. | Back on search with "That selection has expired…", and nothing added. |
| 8 | Sign in as a second user. | Their collection is empty; the first user's entries aren't visible. |
| 9 | Set `CATALOG_PROVIDER=tcgapi` and blank `TCGAPI_KEY` in `.env`, restart, open Add a card. | "Catalog setup needed" message; no demo results. Restore `.env` afterwards. |

**Optional live check:** one TCG API search through the real client. **Not run.** Before relying on live TCG API data, revisit PRD open decision 3.

**Unverified: the live TCG API response format.** The client reads the result rows from the response's `data` key. LC-01 recorded the row fields and `meta`, but not the name of the list key, so the client has only been tested against a mocked response shaped from those notes. A live search should confirm it and be recorded in `docs/research/live-provider-checks.md`.

**Corrections requested:** none after browser verification. The one change the user requested during the phase (tying the selection token to the collector, with a short expiry) is recorded under "Decisions made during the phase".

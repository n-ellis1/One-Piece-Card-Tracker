# Phase 4 verification: Remove copies and the grading swap

- **Date:** 2026-12-06
- **Plan section:** [Phase 4](../../plans/one-piece-card-tracker.md#phase-4-remove-copies-and-the-grading-swap)
- **User stories:** 25–28.
- **Result:** passed. All five checks pass, and the user verified Phase 4 in the browser: "Removing one copy lowered the quantity, trying to remove too many showed an error and left the quantity alone, and removing the last copy cleared the entry."

## What was built

- **The shared free-copy helper (`collection/availability.py`):** `free_copies(entry)` returns how many of an entry's copies aren't reserved. There are no trades yet, so it returns the quantity. Phase 9 subtracts accepted trades that aren't completed or cancelled in this one function, and listings, offers and acceptance (Phases 7 to 9) use it too. Callers run it in the same atomic block as the change it allows.
- **`remove_copies(owner, entry_pk, count)` (`collection/services.py`):** in one transaction (`IMMEDIATE` on SQLite), it:
  - loads the entry with `owner=owner`, so another collector's entry is never found
  - refuses with `NotEnoughFreeCopies` when `count` is more than `free_copies()`
  - lowers the quantity with a conditional update (`quantity__gte=count`), refusing if no row changed
  - deletes the entry when its quantity reaches 0
  - returns the entry and the quantity left
- **`/collection/<pk>/remove/` (new URL, not in the plan's original list):** POST only, CSRF protected, sign-in required. An entry that isn't the collector's, whether it belongs to someone else or doesn't exist, is a 404, checked before the form is read so the response never reveals what anyone else owns. Every outcome redirects to My Collection with a message:
  - "Removed 1 copy of Captain Redbeard (Ungraded). You now have 1."
  - "Removed 1 copy of Captain Redbeard (Ungraded). It's no longer in your collection."
  - "You can't remove 3 copies of Captain Redbeard (Ungraded). Only 2 are free to remove. Nothing was removed."
  - An invalid count: "Remove at least 1 copy.", "Enter a whole number of copies to remove." or "Enter how many copies to remove.", each followed by "Nothing was removed."
- **My Collection:** each entry has a "Copies to remove" number box (starting at 1) and a Remove button.
- **Grading (story 28):** no new code. The collector removes one Ungraded copy, then adds the same printing at the new grade through search or scan and the confirm step. A reserved copy will be blocked by the same free-copy check once Phase 9 adds reservations.

## Decisions made during the phase

- **Keep the free-copy helper shared (user, 2026-12-06):** the user asked that the helper stay shared so Phase 9 can account for reservations, which is why it lives in its own module rather than inside the removal service.
- **Grading uses the existing flows (user, 2026-12-06):** remove one Ungraded copy and add it again with the new grade. No combined "grade this card" action.
- **No browser-side maximum on the Remove box (Claude):** the input has `min="1"` but no `max`. Once reservations exist, free copies can be fewer than the quantity, so the server's check is the only limit, and its message says why. It also means the too-many refusal can be seen in the browser.
- **Owner-scoped lookup, decrement and deletion together (user, 2026-12-06):** after seeing the owner-scoping RED, the user asked for the three to be added in the same transaction, in one fix for behaviors 2 and 3.

## TDD (user approved the three behaviors and reviewed each failing test before its fix)

| # | Behavior | Test (`collection.tests.RemoveCopiesTests`) | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | Removing more than the free copies is refused, and nothing changes | `test_removing_more_than_the_free_copies_is_refused_and_changes_nothing` | The view was a stub that only redirected: the refusal message was `not found in []` | `remove_copies()` calls `free_copies()` in an atomic block and raises `NotEnoughFreeCopies`; the view shows the refusal message |
| 2 | Removing copies lowers the quantity, and the last copy deletes the entry | `test_removing_copies_lowers_the_quantity_and_the_last_copy_deletes_the_entry` | The service only checked: "Removed 1 copy … You now have 1." was `not found in []` | Conditional decrement, deletion at 0, and the two success messages |
| 3 | Only the owner can remove copies | `test_only_the_owner_can_remove_copies` | The lookup wasn't limited to the owner, so another collector's POST was accepted: `302 != 404` | The lookup filters by `owner`, and the view returns 404 for an entry that isn't the collector's |

**Note on test 1's RED:** its "quantity unchanged" assertion already passed against the stub, because the stub changed nothing. The refusal-message assertion is what failed. This was pointed out to the user at the RED pause.

**Note on the order:** behavior 1's fix deliberately loaded the entry by its ID alone, so that behavior 3's test could fail first. At the user's request, behavior 3's RED was shown and then the owner-scoped lookup, the decrement and the deletion were added in one fix.

**Test-side repair (reported, assertion unchanged):** the sign-in redirect test first reversed `login`, which isn't a registered name. It now uses the namespaced `accounts:login`.

## Ordinary tests

| Case | Test |
|---|---|
| Free copies equal the quantity when there are no trades | `test_free_copies_equal_the_quantity_when_there_are_no_trades` |
| Removing every copy at once deletes the entry | `test_removing_exactly_the_free_copies_deletes_the_entry_in_one_step` |
| Invalid counts (`0`, `-1`, `1.5`, `two`, empty) are refused and change nothing | `test_invalid_counts_are_refused_and_change_nothing` |
| An entry that doesn't exist is a 404 | `test_a_missing_entry_is_a_404` |
| Signed-out POST goes to sign-in and changes nothing | `test_signed_out_visitors_are_sent_to_sign_in_and_nothing_changes` |
| GET is refused (405) and changes nothing | `test_get_is_not_allowed_and_changes_nothing` |
| A POST without a CSRF token is refused (403) | `test_removal_requires_a_csrf_token` |
| Each entry on My Collection has the Remove form | `test_each_entry_on_my_collection_has_a_remove_form` |

## Automated checks (run by Claude)

All five CLAUDE.md checks passed from the repo root on 2026-12-06:

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected (Phase 4 adds no models) |
| `uv run python manage.py test` | 89 tests, all pass (78 before the phase) |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 59 files already formatted, after Ruff reformatted one call in `collection/tests.py` |

No provider calls are made by any Phase 4 code or test.

**Plan checklist coverage:**

| Plan check | Tests |
|---|---|
| Free copies equal the quantity when there are no trades | `test_free_copies_equal_the_quantity_when_there_are_no_trades` |
| A removal above the free copies is refused, and nothing changes | `test_removing_more_than_the_free_copies_is_refused_and_changes_nothing` |
| An entry is deleted when its quantity reaches 0 | `test_removing_copies_lowers_the_quantity_and_the_last_copy_deletes_the_entry`, `test_removing_exactly_the_free_copies_deletes_the_entry_in_one_step` |
| Only the owner can remove copies | `test_only_the_owner_can_remove_copies`, `test_a_missing_entry_is_a_404`, `test_signed_out_visitors_are_sent_to_sign_in_and_nothing_changes` |

## Browser verification (by the user)

**Setup:** `CATALOG_PROVIDER=demo` in `.env`, then `uv run python manage.py runserver`, signed in.

| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Search **OP99-001** and confirm "Captain Redbeard" as Ungraded twice. | My Collection shows Quantity: 2. | Done as setup |
| 2 | Leave "Copies to remove" at 1 and click **Remove**. | "Removed 1 copy of Captain Redbeard (Ungraded). You now have 1." and Quantity: 1. | **Passed:** "Removing one copy lowered the quantity" |
| 3 | Enter **3** and click **Remove**. | "You can't remove 3 copies of Captain Redbeard (Ungraded). Only 1 is free to remove. Nothing was removed." Quantity stays 1. | **Passed:** "trying to remove too many showed an error and left the quantity alone" |
| 4 | Enter 1 and click **Remove**. | "Removed 1 copy … It's no longer in your collection." The entry disappears. | **Passed:** "removing the last copy cleared the entry" |
| 5 | Optional: add Ungraded once, remove it, then add the same printing as PSA 10. | Only the PSA 10 entry remains. | Not reported separately |

The results column quotes the user's report. Step 5 was optional and the user didn't mention it.

**Corrections requested:** none after browser verification.

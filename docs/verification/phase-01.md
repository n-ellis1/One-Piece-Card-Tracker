# Phase 1 verification: project skeleton, accounts and the signed-in shell

- **Date:** 2026-12-06
- **Plan section:** [Phase 1](../../plans/one-piece-card-tracker.md#phase-1-project-skeleton-accounts-and-the-signed-in-shell)
- **User stories:** 1, 2, 5, with story 3 started (My Collection is sign-in only; entries arrive in Phase 2).
- **Result:** passed. The user verified Phase 1 in the browser and reported "Phase 1 looks good in the browser."

## Browser verification (by the user)

The user ran the app locally and reported the overall result. They didn't report each step separately, so the steps below are the checklist Claude gave them, and the result is the user's overall verdict.

**Setup:**

```
uv run python manage.py migrate
uv run python manage.py runserver
```

| # | Step | Expected |
|---|---|---|
| 1 | Open http://127.0.0.1:8000/collection/ while signed out. | Redirect to Sign in, with "Please sign in to see that page." |
| 2 | Sign up with mismatched passwords, then with valid details. | Mismatch shows an error. Valid sign-up goes straight to My Collection, with "Signed in as <username>" and the "Your collection is empty" panel. |
| 3 | Sign up again with the same username. | Refused with an error. |
| 4 | Click **Sign out**, then open `/collection/`. | Back on Sign in. `/collection/` redirects to sign-in again. |
| 5 | Sign in with a wrong password, then the right one. | Wrong password shows an error. The right one reaches My Collection. |
| 6 | Look over the pages. | Wanted Poster palette (red header, cream background, paper panel), and readable text. |

**Corrections requested:** none.

## Automated checks (run by Claude)

All five CLAUDE.md checks passed from the repo root on 2026-12-06:

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 9 tests, all pass |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 39 files already formatted |

**Tests built with TDD** (each failed on an assertion before the fix):

| Behavior | Failure before the fix | Fix |
|---|---|---|
| Sign-up creates the user, signs them in and goes to My Collection. A duplicate username or mismatched passwords are refused and create no user. | No user was saved (`False is not true`). | `SignUpView.form_valid` saves the user and calls `login()`. |
| A signed-out visit to `/collection/` redirects to `/accounts/login/?next=/collection/`. | The page loaded (`200 != 302`). | `@login_required`, with `LOGIN_URL = "accounts:login"`. |
| Sign-in lands on My Collection. Sign-out (POST) returns to sign-in and ends the session. | Sign-in went to Django's default `/accounts/profile/` (404). | `LOGIN_REDIRECT_URL` and `LOGOUT_REDIRECT_URL`. |

**Other tests:** sign-out by GET is refused (405); a wrong password shows an error; the sign-in and sign-up pages are open to visitors; the empty My Collection page shows the "Signed in as" header and a CSRF-protected sign-out form; `/` redirects to My Collection; SQLite uses `IMMEDIATE` transactions with a 20-second timeout.

**Contrast:** every text and background pairing in `static/css/site.css` was computed against WCAG AA (4.5:1). The lowest is white on the red header at 6.4:1. The figures are in the stylesheet's header comment.

**Smoke test:** with the dev server running, `curl` returned `/` → 302 to `/collection/`, `/collection/` → 302 to `/accounts/login/?next=/collection/`, and 200 for the sign-in page, the sign-up page and the stylesheet.

## Notes

- **A false alarm during the smoke test:** the first probe used port 8765 and returned 404s. Another Claude session's dev server, started from its own scratchpad clone, was already listening there. Re-run on port 8799, the app behaved as the tests expect. That other server was left alone.
- **TDD pauses:** the TDD skill normally stops after each failing test for review. In Phase 1 the user approved the three behaviors and said to go ahead, so Claude went from each failing test to its fix without stopping. From Phase 2 on, the user asked Claude to pause after each failing test for review before writing the fix.

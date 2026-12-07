# Phase 12 verification: Demo data command, README and the full-app check

- **Date:** 2026-12-07
- **Plan section:** [Phase 12](../../plans/one-piece-card-tracker.md#phase-12-demo-data-command-readme-and-the-full-app-check)
- **User stories:** 90, plus the README and final-review requirements in CLAUDE.md.
- **Result:** passed. All five checks pass (216 tests, up from 212). The user verified the full walkthrough in the browser in demo mode and approved it: "The Phase 12 browser walkthrough passed."

## What was built

- **`accounts.DemoAccount`** (migration `accounts/0001_demo_account`): a one-to-one marker on each user the command creates. Nothing else in the app reads it.
- **`trading/management/commands/seed_demo.py`:** `uv run python manage.py seed_demo [--reset]`.
  - **Starting state**, built through the app's own services (`add_confirmed_copy`, `create_listing`, `make_offer`, `accept_offer`) in one transaction:
    - `demo_ana` and `demo_ben`, password `demo-collector-pass`, each with a marker;
    - **Ana:** Captain Redbeard Ungraded ×2, Captain Redbeard PSA 10 ×1, Navigator Mira ×1 (no price), Swordsman Kaito ×3;
    - **Ben:** Captain Redbeard (Parallel) ×1, Swordsman Kaito (Reprint) ×2, Shipwright Bram ×1 (no price);
    - **one open listing:** Ben's Swordsman Kaito (Reprint), no offers;
    - **a separate accepted trade:** Ana's Captain Redbeard (Ungraded) for Ben's Captain Redbeard (Parallel), nothing marked sent, an empty thread. Ana's entry is 1 reserved of 2; Ben's only copy is reserved.
  - **A normal rerun** reports "Demo data already exists, so nothing was changed. Run `manage.py seed_demo --reset` to rebuild the starting state." and makes no writes.
  - **`--reset`** deletes the demo collectors' trades (and their messages), the offers they made or received, their listings and their entries; restores the published password on each marked account; and rebuilds the starting state. Accounts, markers, shared `CardVariant` rows and `PriceEstimate` rows stay. Clearing and rebuilding share one transaction.
  - **Refusals (`CommandError`, nothing changed):**
    - before the database is touched: `DEBUG` off, or `CATALOG_PROVIDER`, `VISION_PROVIDER` or `PRICING_PROVIDER` not `demo`;
    - inside the transaction, before any delete or password reset: a demo username that belongs to an unmarked account; and on `--reset`, any offer between a demo and a non-demo collector, whatever its status (withdrawn and declined included), or any trade between them.
- **README:** demo data and demo accounts, `--reset` and the refusals, scope changes, and known limitations, now including TCG API's current terms cited from its pages and the PRD's out-of-scope list.
- **PRD:** a Demo data command section, open decisions 2 and 3 brought up to date with cited terms, and a change-log entry. **Plan:** Phase 12's notes and checks.

## Decisions made during the phase

The user approved decisions 1–2 and 5–10 from the first proposal and changed 3–4:

> I approve decisions 1–2 and 5–10. For 3–4, keep the DEBUG guard and require demo mode. Let seed_demo create the starting state on the first run. On a normal rerun, report that demo data already exists and leave it alone. Use seed_demo --reset to rebuild the walkthrough.
>
> Only reset accounts the command can verify it created. If either username already belongs to an unrelated account, or a demo account has trading activity with a non-demo user, stop before making changes. Make the seed and reset transactional.

1. **Name:** `seed_demo`, in `trading/management/commands/`.
2. **Logins:** `demo_ana` and `demo_ben`, password `demo-collector-pass`, demo data only.
3. **Reruns (changed by the user):** a normal rerun leaves everything alone; `--reset` rebuilds. Only marked accounts are ever reset.
4. **Guard (changed by the user):** `DEBUG` on and all three providers set to `demo`.
5. **Built through the app's services,** not raw inserts.
6. **Collections** as listed above.
7. **The accepted trade** uses the OP99-001 regular and parallel pair.
8. **The open listing** is Ben's Swordsman Kaito (Reprint), with no pending offers.
9. **Django admin:** `Trade` and `TradeMessage` stay out.
10. **No third demo collector.** The "another user" access check uses a new sign-up.

Further decisions:

- **The `DemoAccount` marker, and "demo mode" meaning `DEBUG` plus all three providers set to `demo`** (user approved).
- **TDD grouped into three cycles** (user): starting state plus normal rerun; reset; refusals. "Check for those account and activity conflicts before deleting anything or resetting passwords."
- **At the cycle 1 review (user):** "On a normal rerun, preserve the sent mark, the message, and any password the user has changed." A changed-password check was added to the cycle 1 test.
- **At the cycle 2 review (user):** "Keep the demo user accounts and their markers, and reset their passwords only on an explicit --reset. Keep deletion and rebuilding in one transaction so a failure leaves the previous demo state intact. Preserve shared CardVariant and PriceEstimate rows and Nami's collection."
- **At the cycle 3 review (user):** include past activity such as withdrawn offers, and add a rollback test that forces `accept_offer` to fail during the rebuild.
- **Live images (user):** placeholders stay. **Provider terms (user):** "Only put the non-commercial and 30-day retention wording in the README if you can point to current provider terms that support it." The terms were re-read on 2026-12-07 ([pricing](https://tcgapi.dev/pricing/); [licensing](https://tcgapi.dev/legal/licensing/), updated 2026-12-02; [terms](https://tcgapi.dev/legal/terms/), updated 2026-11-10) and are quoted in the README.
- **Reset testing (user):** `--reset` was tested only in the test database, never against the local app database.

## TDD (user approved the three cycles and reviewed each failing test before its fix)

All tests are in `trading/test_seed_demo.py`. The test runner turns `DEBUG` off, so the shared base class `SeedDemoTestCase` turns it on and sets all three providers to `demo`.

| Cycle | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|
| 1. Starting state and normal rerun | `SeedDemoStartingStateTests.test_first_run_creates_starting_state_and_a_rerun_keeps_progress` | `AssertionError: demo_ana was not created` (the command was an empty stub). The first run raised `DoesNotExist`; one lookup was changed to `.filter().first()` so it failed on an assertion. | `build()` through the services in one transaction; a rerun with a marked demo account reports and returns. |
| 2. `--reset` | `SeedDemoResetTests.test_reset_restores_the_starting_state_and_passwords_without_duplicates` | `'Reset the demo data' not found in 'Demo data already exists…'` | `clear()` then `build()` in one transaction; `demo_user()` reuses a marked account and restores its password. |
| 3. Refusals | `SeedDemoRefusalTests.test_refuses_before_any_change` (**13 subtests**) | Every subtest failed on an assertion: 11 with "Not refused: the command ran." and the 2 unmarked-username subtests with "Not refused with a CommandError: IntegrityError('UNIQUE constraint failed: auth_user.username')". | `check_demo_mode()` before the transaction; `check_accounts()` and, on `--reset`, `check_no_shared_history()` inside it, before `clear()`. |

**The 13 refusal subtests:** `DEBUG` off (first run and `--reset`); each of `CATALOG_PROVIDER=tcgapi`, `VISION_PROVIDER=grok` and `PRICING_PROVIDER=tcgapi` (first run and `--reset`, 6); an unmarked `demo_ben` (first run and `--reset`); and on `--reset` after seeding, a withdrawn offer by a non-demo collector on Ben's listing, Ana's offer on the non-demo collector's listing, and an accepted trade between Ben and the non-demo collector. Each must raise a `CommandError` naming the reason and leave every user (with password hash), entry, listing, offer, trade, message, printing and price estimate unchanged. In the three shared-history cases the demo users changed their passwords first, and those still work afterwards. Each subtest runs inside a rolled-back transaction so they don't affect each other.

Mechanical repairs to the cycle 3 test before its RED review: each subtest was wrapped in a rollback, any exception other than `CommandError` was turned into a failed assertion, and the non-demo collector's card used the seeded Shipwright Bram printing instead of creating a duplicate.

## Other automated checks

- **`SeedDemoRollbackTests.test_a_failed_reset_restores_the_previous_demo_state`** (user request): after Ana marks her card sent, Ben posts a message and both change their passwords, `--reset` runs with `accept_offer` forced to fail during the rebuild. Inside the failure the test records that the old trade was already deleted and both passwords already reset; afterwards every record and password hash is back, including the sent mark, the message and the changed passwords. It passed on its first run because the transaction was already in place. **To show it exercises the transaction,** the command's `transaction.atomic()` was swapped for `contextlib.nullcontext()` for one run: the test failed (the cleared demo state stayed cleared, for example the trade's listing `open` instead of `in_trade`). The file was restored from its backup afterwards.

## Local database run (2026-12-07)

Run against the local `db.sqlite3`, with the `.env` demo settings. No conflict was reported.

1. `uv run python manage.py migrate` applied `accounts.0001_demo_account`.
2. `uv run python manage.py seed_demo`: "Created the demo collectors demo_ana and demo_ben (password: demo-collector-pass), their sample collections, one open listing and an accepted trade."
3. The state, read through the Django shell:
   - markers: `demo_ana`, `demo_ben`;
   - Ana: Captain Redbeard Ungraded qty 2 (free 1), PSA 10 qty 1, Navigator Mira qty 1, Swordsman Kaito qty 3;
   - Ben: Captain Redbeard (Parallel) qty 1 (free 0), Swordsman Kaito (Reprint) qty 2, Shipwright Bram qty 1;
   - listing 12, Ana's Captain Redbeard, In trade, 1 offer (accepted); listing 13, Ben's Swordsman Kaito (Reprint), open, 0 offers;
   - trade 4: Ana gives Captain Redbeard, Ben gives Captain Redbeard (Parallel), accepted, not started, 0 messages.
4. `uv run python manage.py seed_demo` again: "Demo data already exists, so nothing was changed. Run `manage.py seed_demo --reset` to rebuild the starting state." The state read afterwards was identical.

`--reset` was not run against the local database (user).

## Checks

```
uv run python manage.py check                          -> System check identified no issues (0 silenced).
uv run python manage.py makemigrations --check --dry-run -> No changes detected
uv run python manage.py test                           -> Ran 216 tests ... OK
uv run ruff check .                                    -> All checks passed!
uv run ruff format --check .                           -> already formatted
```

## Browser verification (demo mode)

**Passed (user, 2026-12-07):** "The Phase 12 browser walkthrough passed." The server was started with `uv run python manage.py runserver`, after `seed_demo` had run against the local database. Each collector used their own private window.

1. **Anonymous access:** signed out, `/collection/`, `/collection/16/`, `/listings/`, `/listings/13/` and `/trades/4/` each redirect to sign-in.
2. **Ana's collection** (`demo_ana`): 4 posters. Redbeard Ungraded shows 1 reserved and 1 available, Redbeard PSA 10 shows "No graded estimate available", and Navigator Mira shows "No price estimate available". The real value line reads "No estimate available" next to the labelled demo estimate. Sort and search work.
3. **The seeded trade, cancelled:** both collectors exchange messages, using Refresh trade. A blank cancellation reason is refused. Cancelling with a reason posts it in the thread and makes the thread read-only, releases both reservations, reopens Ana's Redbeard listing with no pending offers, and moves the trade to Trade history.
4. **The full workflow, from listing to completed trade:**
   1. Ana lists Navigator Mira, her only copy. Listing it again is refused, or links to the existing listing.
   2. Ben finds it in Browse, which shows only the card, its grade and `demo_ana`.
   3. Ben offers Shipwright Bram. A second offer on that listing is blocked.
   4. Ana accepts. The listing shows In trade, Mira shows 1 reserved, and removing it is refused.
   5. Confirm receipt isn't offered before the other card is sent. Ben marks his card sent through the warning page, and Cancel disappears for both collectors.
   6. Ana marks hers sent, then confirms receipt, undoes it and confirms again. Neither collection changes.
   7. Ben confirms receipt. The swap moves one copy each way: Ana loses Mira and gains Bram, and Ben loses Bram and gains Mira. The timeline shows every date, the trade is under Trade history, and the listing shows Completed with "Traded with demo_ben…".
5. **The seeded open listing, declined:** Ana offers a Swordsman Kaito on Ben's Kaito (Reprint) listing. Ben declines it, and Ana sees "demo_ben declined your offer of …".
6. **Another collector:**
   - Sign-up refuses the username `demo_ana` and mismatched passwords.
   - The new collector's My Collection is empty.
   - `/collection/16/`, `/trades/4/` and `/listings/12/` are "not found".
   - Listings shows only other collectors' open listings.
7. **Add and validation:**
   - Manual search for `OP99-001` shows both printings. Cancel changes nothing, and Confirm raises the quantity.
   - The OP99-001 sample scan finds both printings, and a file that isn't an image is refused.
   - Removing more copies than are owned is refused.
8. **Terminal:** `seed_demo` during the walkthrough reports that the demo data already exists and leaves progress alone.

## Still open

- **REFLECTION.md:** the user writes it in their own words.
- **Live Grok check, and live TCG API catalog and pricing:** still unverified, tested only against mocked responses (see the README's known limitations).

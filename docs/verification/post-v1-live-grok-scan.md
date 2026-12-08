# Verification: first live Grok scan through the app (after the final phase)

- **Date:** 2026-12-08
- **PRD:** open decision 3 (xAI retention) and the scan flow stories. **Research:** [LC-08](../research/live-provider-checks.md).
- **Result:** passed. The automated live check passed, and so did the user's browser check.
- **No code changed.** Only documents were updated.

## The user's request

The user asked for a live check of the Scan a Card flow with their cropped Luffy photo: Grok should read OP07-109, the app should show the matching printings, and they should be able to select Monkey.D.Luffy (TR) from Two Legends (704647). Scanning alone should save nothing, and Confirm should save that exact printing. Any automated save had to use a test account, and the API key and photo had to stay out of Git and the logs.

Before anything was uploaded, Claude re-read xAI's terms. Only the developer security FAQ could be read; the binding terms returned HTTP 403. Claude reported this and paused. The user then chose to go ahead with one scan on the FAQ as it stands, treating the upload as kept for the default 30 days (LC-08, "xAI terms review").

## Automated live check (Claude, test account `lc08_scan_check`)

| Check | Result |
|---|---|
| Grok reads the number | `OP07-109`, English, 16.89 s |
| Matching printings shown | 11 printings for OP07-109, every one on the page, including 704647 Monkey.D.Luffy (TR), OP08: Two Legends |
| Scanning saves nothing | The test account had no entries after the scan, or on the confirm page before Confirm |
| Confirm saves the right printing | One entry: 704647, Monkey.D.Luffy (TR), OP08: Two Legends, Ungraded, quantity 1 |
| Other collectors untouched | Their collection entries matched before and after, by hash |
| Secrets | `.env` unchanged. The key, photo and photo path were never printed. The photo isn't in the repo. |

The limits are listed in LC-08. In short: one clear photo, one run, pages checked without a browser, and xAI's retention assumed rather than verified.

## Browser check (user)

Each scan sends the photo to xAI, where it's kept for 30 days under the FAQ.

1. In `.env`, add `VISION_PROVIDER=grok`. Leave `CATALOG_PROVIDER` and `PRICING_PROVIDER` as `tcgapi`. Restart with `uv run python manage.py runserver`.
2. Open `http://127.0.0.1:8000/accounts/signup/` in a private window and create a new test collector. Don't use your own account.
3. Open **My Collection** and check that it's empty.
4. Open **Scan a Card**, upload the cropped Luffy photo and submit. Expect the results for **OP07-109**, with 11 printings.
5. Open **My Collection** in another tab. It should still be empty.
6. Select **Monkey.D.Luffy (TR), OP08: Two Legends**. On the confirm page, check the name, set and number, then open **My Collection** again. It should still be empty.
7. Leave the grade as Ungraded and click **Confirm**. Expect "Added Monkey.D.Luffy (TR) (Ungraded). You now have 1." My Collection should show exactly that printing, with a quantity of 1.
8. Optional: remove `VISION_PROVIDER=grok` from `.env` and restart, so scanning returns to demo mode.

**User's result (2026-12-08): passed.** "The live scan passed in my browser, and the artwork showed in the right places."

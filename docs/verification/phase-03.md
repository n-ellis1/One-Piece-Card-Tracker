# Phase 3 verification: Scan Card (demo vision, then Grok)

- **Date:** 2026-12-06
- **Plan section:** [Phase 3](../../plans/one-piece-card-tracker.md#phase-3-scan-card-demo-vision-then-grok)
- **User stories:** 6–11, 13–18, 87, 88, and 89 for demo scan results.
- **Result:** passed in demo mode. All five checks pass, and the user verified Phase 3 in the browser and reported "Phase 3 looks good in my browser checks."
- **Pending:** the optional live Grok check. These checks used demo mode only, and the Grok client has only been tested against mocked responses.

## What was built

- **Vision providers (`catalog/vision.py`):**
  - `ScanReading` holds what the provider read: whether it's readable, the card number, the name and language, and the rarity, colour and parallel hints. Its `codes` come from `extract_card_codes()`, and an unreadable card has none.
  - `DemoVisionProvider` recognizes the bundled sample images by the SHA-256 of their bytes, so uploading a saved sample works the same as choosing it on the page.
  - `GrokVisionProvider` makes one stateless `grok-4.3` request (`store: false`, `temperature: 0`, `detail: "high"`) with the LC-03 strict JSON schema, and sends the photo inline as base64. It uses the standard library only and logs nothing.
  - `get_vision_provider()` reads `VISION_PROVIDER` (`demo` or `grok`) and `XAI_API_KEY`. A missing key, or the `.env.example` placeholder, shows a setup message, and the app never falls back to demo data.
- **Uploads (`catalog/uploads.py`):**
  - JPEG, PNG and WebP up to 5 MB. **Pillow** (a new dependency, 13.0.0) opens and fully decodes each photo, and the type comes from the content, never the file name or the browser's label. The original bytes pass to the vision provider with the detected MIME type.
  - `InMemoryOnlyUploadHandler` is the only upload handler (`FILE_UPLOAD_HANDLERS`). Django's default handlers write uploads over 2.5 MB to a temporary file; this one keeps at most 5 MB + 1 byte in memory and reports the full size, so an oversized photo is refused without touching the disk.
- **Pages:**
  - `/collection/add/scan/`: the upload form, the five demo samples (demo mode only) and a progress message while the scan runs.
  - **`/collection/add/scan/results/` (new URL, not in the plan's original list):** the scan's candidates, or the choice between several codes. It reads a signed scan token tied to the collector that expires after 10 minutes. The token holds the codes, the language and the demo flag, never the photo, so the page can be reloaded or a code chosen without uploading again.
  - The candidate list is now a shared include, used by manual search and scan results, and Select opens the Phase 2 confirm step. Back on the confirm page returns a scan to its scan results.
- **Routing:** no code, or an unreadable card, goes to manual search with a message. One code lists every printing with that number. Several codes ask the collector to choose. Rarity, colour and parallel hints never filter or hide a candidate.
- **Demo scans always search the demo catalog,** even when `CATALOG_PROVIDER=tcgapi` (user request). A real scan uses the configured catalog and never falls back to demo data.
- **Non-English scans** show "Only English printings are covered", name the language read, and offer manual search for an English printing. Any candidates are listed under an "English printings:" heading with a note that they aren't the card scanned (user request).
- **Demo samples:** five self-made PNG mock cards in `static/catalog/demo/scan/`, made by `scripts/make_demo_scan_samples.py`: Captain Redbeard regular and parallel (OP99-001), two cards in one photo (OP99-002 and ST99-001), glare over the number, and a Japanese-language OP99-003. Fictional cards only, each marked "DEMO SAMPLE - NOT A REAL CARD".

## Decisions made during the phase

- **WebP is accepted (user's prompt, 2026-12-06):** the user pointed out that WebP worked in the live photo test. LC-04 confirms that P-05 was sent as `image/webp` and Grok accepted it, so the scan accepts JPEG, PNG and WebP, and the form and error messages name all three.
- **Truncated images are refused (user request):** the user asked for small valid test images and for a truncated image with a valid signature to be rejected. Claude added Pillow to decode each upload fully, after a probe showed that halving a 48×64 PNG or JPEG leaves its header readable and fails only at decode. A file missing only its end marker still decodes and is accepted.
- **Size checked before decoding (user request):** the size comes from the upload's reported size, so a file over 5 MB is never decoded.
- **Card codes:** lower case is upper-cased first, and near misses such as `OP05-1190` aren't codes, following the PRD's `\b` boundaries. Distinct codes keep the order they appear in and a repeated code is listed once (user confirmed).

## TDD (user approved the three behaviors, and reviewed each failing test before its fix)

| # | Behavior | Test | RED (why it failed) | GREEN (what made it pass) |
|---|---|---|---|---|
| 1 | Card codes are pulled from the reading | `catalog.tests.CardCodeExtractionTests` | The stub returned `[]`: 9 of 14 subtests failed, for example `[] != ['OP99-002', 'ST99-001']` | `extract_card_codes()`: the PRD pattern `\b(?:OP\|ST\|EB\|PRB\|P)\d{0,2}-\d{3}\b` on the upper-cased text, keeping distinct codes in order |
| 2 | Uploads are validated by content and size | `collection.tests.ScanUploadValidationTests`, `ScanUploadSizeLimitTests` | The stub trusted the browser's label and checked nothing: 10 failures, for example `'image/png' != 'image/webp'` and `True is not false` | Size check first, then `inspect_image()`: Pillow opens the file, refuses other formats, and `load()` decodes it in full |
| 3 | Scan routing; hints never filter | `collection.tests.ScanRoutingTests` | The stub showed the scan page again: 7 failures, `200 != 302` | `_route_scan()` redirects by `reading.codes` only: none to manual search, one to its results, several to the choice step |

**Revision before test 2's fix (user request):** the first version of test 2 used made-up bytes that only began with each format's signature. The user asked for small valid images, a truncated image with a valid signature, and a separate size-boundary test. The revised RED was shown before the fix.

**Test-side repairs during TDD (reported, assertions unchanged):**

- `ruff check --fix` removed the `make_scan_token` import while it was still unused during scaffolding, so test 3's first green run hit a `NameError`. The import was restored.
- `assertRedirects` fetched the redirect target and used up the flash message, so it now uses `fetch_redirect_response=False`.
- A `data` dict on the test client replaced the results URL's query string and dropped the scan token, so the chosen code is now appended to the URL.

**Ordinary tests:** three failed at first because the page HTML-escapes apostrophes. They now compare against the escaped text. Not an app bug.

**Check of the temp-file test:** with `FILE_UPLOAD_HANDLERS` removed, `test_large_uploads_never_become_temporary_files` failed for the 5 MB + 1 byte and 10 MB uploads (`NamedTemporaryFile` called), so the test catches Django's default behavior. The setting was restored.

## Automated checks (run by Claude)

All five CLAUDE.md checks passed from the repo root on 2026-12-06:

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 78 tests, all pass |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 58 files already formatted |

Every vision and catalog request in the tests is mocked (`urllib.request.urlopen` is patched, or a fake provider is used). No real HTTP call is made.

**Plan checklist coverage:**

| Plan check | Tests |
|---|---|
| Code extraction ("OP05-119 R2", two codes, no code) | `CardCodeExtractionTests`, `ScanRoutingTests` |
| Hints never remove a candidate | `ScanRoutingTests.test_one_code_lists_every_printing_with_that_number_whatever_the_hints_say` |
| Upload validation (not an image, over 5 MB, wrong extension) | `ScanUploadValidationTests`, `ScanUploadSizeLimitTests`, `ScanPageTests.test_a_bad_upload_shows_its_message_and_never_calls_the_vision_provider` |
| Nothing from the photo written to disk, the database or the logs | `PhotoNeverStoredTests`, `ScanRoutingTests.test_scanning_writes_nothing_to_the_database` |
| Non-English reading shows the English-only message | `ScanPageTests.test_non_english_sample_explains_the_scope_and_labels_candidates_as_english` |
| Unknown image in demo mode | `ScanPageTests.test_an_image_outside_the_demo_set_suggests_a_sample_or_manual_search`, `DemoVisionTests` |
| Demo scan results carry the demo label | `ScanPageTests.test_regular_sample_lists_both_printings_labelled_as_a_demo_scan` |
| Grok client maps a mocked structured response | `GrokClientTests` |

## Browser verification (by the user)

The user ran the app locally in demo mode and reported the overall result: "Phase 3 looks good in my browser checks." They didn't report each step separately, so the steps below are the checklist Claude gave them, and the result is the user's overall verdict. Step 9 was marked optional in that checklist.

**Setup:** `VISION_PROVIDER=demo` and `CATALOG_PROVIDER=demo` in `.env`, then `uv run python manage.py runserver`. The test files for step 8 were generated in Claude's session scratchpad, outside the repo, and weren't committed.

| # | Step | Expected |
|---|---|---|
| 1 | Open **Scan a card** and scan any sample. | The form says "JPEG, PNG or WebP, up to 5 MB" and five samples are offered. "Scanning your card…" appears and the buttons disable while the scan runs. |
| 2 | Scan **Captain Redbeard (regular)**. Select the regular, change the grade, use **Back to results**, then select it again and **Confirm** as Ungraded. | The "Demo scan" label and both printings. Nothing is saved before Confirm, Back returns to the scan results, and Confirm adds the regular printing. |
| 3 | Scan **Captain Redbeard (parallel)**. | Both printings are listed. |
| 4 | Scan **Two cards in one photo**, then choose **Search ST99-001**. | A choice between OP99-002 and ST99-001, with nothing listed until one is chosen. Then Shipwright Bram. |
| 5 | Scan **Glare over the number**. | Manual search, with "The scan couldn't find a card number…". |
| 6 | Scan **Non-English printing**. | "Only English printings are covered", naming Japanese, a manual search button, and the candidates under "English printings:" with the note that they aren't the scanned card. |
| 7 | Save a sample image and upload it. | The same result as the sample's button. |
| 8 | Upload a PNG or WebP outside the sample set, a text file, a truncated PNG, and a 5.9 MB PNG. | The demo-mode "try a sample or use manual search" message, the unsupported-image message, the damaged-image message, and the over-5 MB message. |
| 9 | Optional: set `VISION_PROVIDER=grok` with a blank `XAI_API_KEY` and restart. | "Scanner setup needed" and no samples. Restore `.env` afterwards. |

**Optional live Grok check: pending.** It wasn't run, because these checks used demo mode. Before any live scan, revisit xAI's retention and training terms (PRD open decision 3), then record the scan in `docs/research/live-provider-checks.md`.

**Corrections requested:** none after browser verification. The changes the user requested during the phase (accepting WebP, labelling English candidates on non-English scans, demo scans always using the demo catalog, and the stricter upload tests) are recorded under "Decisions made during the phase".

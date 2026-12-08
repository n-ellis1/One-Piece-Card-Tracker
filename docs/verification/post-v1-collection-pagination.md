# Verification: My Collection pagination (after the final phase)

- **Date:** 2026-12-08
- **PRD:** story 95 and the change log entry "My Collection pagination". **Builds on:** [Phase 6](phase-06.md) (search, sort and the collection total).
- **Result:** passed. The automated checks pass (264 tests), and the user verified pagination in the browser.

## The user's request

Add pagination to My Collection with 12 entries a page.

- Apply it after the existing search and sort, and keep both settings when moving between pages.
- Start on page 1 when the search or sort changes.
- Keep the collection totals based on the entire collection.
- Test with at least 13 entries, run the project checks, and let the user verify it in the browser before committing.

## What was built

- **`collection/views.py`:** `my_collection` searches and sorts the whole collection as before, then pages the result with Django's `Paginator`, `COLLECTION_PAGE_SIZE = 12`. Wear, free and reserved copies, and listing links are worked out only for the entries on the page. The totals are still computed from every entry before search, sort or paging.
- **Page numbers:** `_page_number()` reads `?page=`. A missing, non-numeric, 0 or negative page shows page 1. Django's `get_page()` on its own would send 0 and negative pages to the last page. A page past the end shows the last page.
- **`collection/templates/collection/index.html`:** with more than one page, a `<nav class="pagination">` below the grid has First and Previous (from page 2), "Page N of M", and Next and Last (before the last page). Each link carries the search (when there is one) and the sort, then the page. The search and sort form has no page field, and the Clear search link has no page, so either one starts on page 1.
- **The count above the grid:**
  - one page: unchanged, for example "Showing 1 of 14 entries";
  - several pages, no search: "Showing 13–14 of 14 entries";
  - several pages with a search: "Showing 1–12 of 13 matching entries · 14 in your collection".
- **`static/css/site.css`:** `.pagination` styles the links as outlined buttons, centred below the grid.

## Automated checks

`PaginationTests` in `collection/tests.py` builds 14 entries: 13 "Crew 01" to "Crew 13" at $1.00, added in that order, and one "Zoro" at $10.00 that a "crew" search leaves out.

| Behaviour | Test |
|---|---|
| Page 1 has 12 entries and page 2 the 13th, in the searched and sorted order; the sort applies before paging; without a search all 14 are paged, newest first | `test_pages_hold_twelve_entries_in_the_searched_and_sorted_order` |
| First, Previous, Next and Last links keep `q` and `sort`; without a search they carry only `sort` | `test_page_links_keep_the_search_and_sort` |
| The form has no page field, Clear search has no page, and a new sort shows page 1 | `test_changing_search_or_sort_starts_on_page_one` |
| "$23.00 based on 14 of 14 copies" on page 1, page 2, and a searched page 2 | `test_totals_cover_the_whole_collection_on_every_page` |
| Page 99 shows the last page; `abc`, `0`, `-1` and an empty page show page 1 | `test_a_page_out_of_range_or_not_a_number_shows_a_real_page` |
| A single page has no page nav and keeps the old count wording | `test_one_page_has_no_page_nav` |

The first run failed for `0` and `-1`, which Django's `get_page()` sends to the last page; `_page_number()` was added to send them to page 1.

All five checks passed on 2026-12-08:

| Check | Result |
|---|---|
| `uv run python manage.py check` | No issues |
| `uv run python manage.py makemigrations --check --dry-run` | No changes detected |
| `uv run python manage.py test` | 264 tests, OK |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | All files formatted (after `ruff format` reflowed one test line) |

## Browser verification

**Setup:** with the demo settings, run `uv run python manage.py seed_demo`, then give `demo_ana` ten more entries (Swordsman Kaito at PSA 1 to PSA 10, one copy each), for 14 in all:

```
uv run python manage.py shell -c "from collection.models import CollectionEntry as E; e = E.objects.get(owner__username='demo_ana', variant__name='Swordsman Kaito'); print(sum(E.objects.get_or_create(owner=e.owner, variant=e.variant, grading_company='PSA', grade=str(g), defaults={'quantity': 1})[1] for g in range(1, 11)))"
```

It prints how many entries it created (10 the first time). `uv run python manage.py seed_demo --reset` removes them afterwards.

**Steps:** sign in as `demo_ana` (`demo-collector-pass`) and open My Collection.

1. Page 1 shows 12 posters, "Showing 1–12 of 14 entries" and "Page 1 of 2"; Next goes to page 2 with the other 2.
2. Sort by Name A–Z, then use Next and Previous: the sort stays selected and the order continues across pages.
3. Search "kaito": its 11 entries fit on one page, so the count reads "Showing 11 of 14 entries" and there's no page nav.
4. Search "a" (all 14 match): "Showing 1–12 of 14 matching entries · 14 in your collection". Go to page 2; the search box still says "a". Change the sort and click Show cards: you're back on page 1, with the search kept.
5. The estimated collection value and the demo estimate are the same on every page and search.

**Result:** passed. On 2026-12-08 the user tested pagination in the browser and reported that it worked. No corrections were needed.

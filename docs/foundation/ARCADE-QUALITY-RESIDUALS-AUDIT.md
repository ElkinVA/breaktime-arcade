# ARCADE-PUBLIC-PLATFORM-ACCEPTANCE — quality residual audit

**Date:** 2026-11-28. **Scope:** non-blocking Reviewer/Security/QA notes from
the previous catalog stage.

| Residual | Contract / impact | Result |
|---|---|---|
| Repeated `tag` parameters unbounded | A crafted query could produce an arbitrarily large `IN` list; nginx request-line limits are the only backstop. | **Fixed:** `MAX_TAG_FILTERS = 32`; values also capped at 64 chars; regression test `test_repeated_tag_filters_are_bounded`. |
| Duplicate reset action / `data-testid` | URL-loaded filters plus search fallback rendered a second reset link inside results. | **Fixed:** one reset action remains beside the empty/filter result state; the filter-form duplicate was removed. It survives HTMX replacement because it is part of the `_game_cards.html` partial. |
| `_ui_string` repeated Language queries | Catalog render currently executes 19 queries; 4 are Language lookups (context processor, UI-string SEO and tag dependencies). | **Measured, retained.** The queries are bounded per page, not per card; no cache layer was introduced without a request-scoped design. Not a correctness defect. |
| Translation-less genre/card fallback | Raw genre code can appear as display text when no GenreTranslation exists; archived/test genres were removed in this package. | **Retained as an owner/UX note.** The fallback is only reachable for translation-less data; no new raw-code test data remains. |
| `supported_languages` performance | `supported_languages @> ["en"]` currently uses a sequential scan on the small `catalog_game_version` table. | **Measured, no migration:** PostgreSQL `EXPLAIN` shows a seq scan on 7 rows; no index was added because DB/index/migration changes require owner approval. Revisit at catalog scale. |
| Slow combined filters | Search/genre/language/mobile/duration/sort combination. | **Measured:** one SQL query for the filtered queryset; no additional filter queries. No regression. |
| Cleanup errors silent | E2E throttle reset and seed cleanup could continue after a failed command. | **Fixed:** shared `FixtureError` fail-fast, partial state file, idempotent `seed_live_room.cleanup`, probe lifecycle cleanup; regression tests added. |
| Probe/dev leftovers | Archived test Game rows and test runtimes visible on home. | **Fixed at catalog level:** test rows archived, test runtimes removed, probe self-seeded/self-cleaned by E2E; the final run also exposed a leaked CRM fixture genre, whose cleanup now removes the genre and empty runtime parent (`705d262`); see data-hygiene report. |

No production data, production indexing policy, DB schema, migration, paid
service or security control was changed for these residuals.

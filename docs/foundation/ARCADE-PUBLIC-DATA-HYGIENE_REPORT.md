# ARCADE-PUBLIC-PLATFORM-ACCEPTANCE — dev data hygiene

**Date:** 2026-11-28. **Environment:** local dev-lite only. No production,
staging or test-database destructive operation was performed.

## Origin and classification

| Record class | Origin | Status before | Action |
|---|---|---|---|
| `e2ecrm*` Game rows | `tests/e2e/test_crm_e2e.py` disposable CRM fixture; three were published by an older fixture version | 3 published, 12 archived | All 15 archived; versions and fixture genre removed; fixture cleanup now resets/deletes the shared genre and empty runtime parent (`705d262`) |
| `probe` Game | `apps/catalog/management/commands/probe_seed.py`, explicitly test-only runtime probe | published | Archived; version/runtime/genre removed; E2E module now seeds and archives it itself |
| `e2ediscovery*` | genre-discovery browser fixture | archived | left archived (permanent Game DELETE invariant) |
| `e2efilter*` | catalog-filter browser fixture | archived | left archived; versions/runtime and `e2etag*` already removed by fixture |
| `e2elive*` | disposable live-room seed attempt | archived | left archived; version/runtime already removed |
| `whos_undercover`, `whos_undercover_live` | real dev games | published | untouched |

The `e2ecrm` genre and all `e2e`-prefixed genres/tags were removed after
clearing references. No Game row was physically deleted: `catalog_game` has a
permanent DELETE trigger, so archived UUID-suffixed rows remain inert and
non-reusable.

## Verification

- `Game.objects.filter(status='published').values_list('technical_id')` returns
  exactly `['whos_undercover', 'whos_undercover_live']`.
- `Genre.objects.filter(code__startswith='e2e')` = 0; `Tag` test prefixes = 0;
  `code='probe'` = 0.
- Test versions for the archived prefixes = 0; test assets = 0.
- Unreferenced test runtime directories removed under `/app/runtime`
  (`e2ecrm*`, `probe`, `browser-test`, `browser-bad`,
  `whos-undercover-live-e2e`, `live-orphan.games.test`). Only the two real game
  runtime directories remain.
- A final regression run recreated three **empty** `e2ecrm*` host-label parents
  (older CRM cleanup removed only the hash child). They were verified empty and
  unreferenced, then removed; the CRM fixture now removes the empty parent and
  fails when the runtime survives.
- The same run recreated the public `e2ecrm` genre through the CRM fixture.
  After the cleanup fix it was removed, three archived fixture Games were
  repointed to `casual`, and `/en/genres/e2ecrm/` now returns 404; all six
  per-language sitemaps again contain exactly 5 URLs.
- Home EN/RU screenshots were recaptured after cleanup and show only the two
  real games. `Popular`/`New` use the cleaned published catalog.

## Remaining dev-only residues

- Archived `e2ecrm*`, `e2ediscovery*`, `e2efilter*`, `e2elive*` and `probe`
  Game rows remain physically by the permanent DELETE invariant.
- E2E test accounts remain: **97** users with `e2e*`/`probe*` login prefixes
  (71 `e2e*`, including 3 `e2ecrm*`, plus 26 `probe*`) out of 98 local users.
  They are not public catalog content and were not deleted because account
  lifecycle/anonymisation is a separate owner-level process. E2E runs add
  disposable accounts, so the count grows over time until that process exists.
- Pre-existing package/runtime files not referenced by a published version
  may remain in the dev artifact volume; no production artifact was touched.

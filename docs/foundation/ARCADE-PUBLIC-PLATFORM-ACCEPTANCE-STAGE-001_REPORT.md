# ARCADE-PUBLIC-PLATFORM-ACCEPTANCE-STAGE-001 — owner package

**Status: technical package complete; independent QA PASS WITH RESERVATIONS; owner decisions pending.**
**Date:** 2026-11-29. **Branch:** `feature/ARCADE-HOME-DISCOVERY-001`.
**Starting HEAD:** `cabd588`; final code HEAD: `705d262` (docs closeout follows).

## 1. Git

- Ancestry base `fb2b45f` is an ancestor of the feature branch.
- Starting local/remote HEAD `cabd588`; working tree clean except the pre-existing
  untracked `": refresh Claude project guidance\""`.
- Code/test commits: `2cde094` (tag cap/reset), `dab81d3` (E2E fail-fast and
  probe lifecycle), `3cffd8d` (probe runtime path/UID cleanup fix), `705d262`
  (CRM fixture genre/runtime cleanup).
- No force push, reset, history rewrite, merge to `main`, PR #1 edit or review
  branch edit. `main` remote remains `b59cc12`.
- Final docs commit follows; ordinary fast-forward push only.

## 2. Dev catalog hygiene

- 15 `e2ecrm*` games (3 previously published) archived; `e2ecrm` genre removed.
- Test-only `probe` archived; probe E2E now seeds and archives it, including the
  served `/app/runtime/probe` directory; `make probe-clean` is idempotent.
- The final E2E exposed a CRM fixture leak: the shared `e2ecrm` genre stayed
  referenced by archived fixture Games and remained public in the sitemap. The
  CRM cleanup now resets/deletes the genre only when unreferenced, removes the
  empty runtime parent and fails when either survives (`705d262`). The leaked
  genre and three empty runtime parents were cleaned; `/en/genres/e2ecrm/` is
  404 and all six sitemaps are back to 5 URLs.
- 16 unreferenced test runtime directories removed; published catalog is exactly
  `whos_undercover` and `whos_undercover_live`.
- Test genres/tags: zero; test versions/assets: zero for archived prefixes.
- Test accounts remain dev-only: **97** users with `e2e*`/`probe*` logins
  (71 `e2e*`, including 3 `e2ecrm*`, plus 26 `probe*`) out of 98 local users;
  account lifecycle/anonymisation was not changed. They are not public catalog
  content, but E2E runs still add disposable accounts, so this stays an
  owner-level cleanup item.
- Full report: [ARCADE-PUBLIC-DATA-HYGIENE_REPORT.md](ARCADE-PUBLIC-DATA-HYGIENE_REPORT.md).

## 3. E2E fixture reliability

- Shared fixed compose helper fails fast on missing Docker/container/timeout and
  checked throttle reset; no product throttling disabled.
- Probe lifecycle owned by `test_game_runtime_e2e.py`; runtime removal verified
  at the real nginx path and owner UID.
- `seed_live_room` persists partial state, tolerates missing fields, cleans
  leaderboard/results/sessions/versions/runtime/package and repeated cleanup.
- CRM fixture cleanup now resets the fixture game to a real genre, deletes the
  shared `e2ecrm` genre only when unreferenced, removes the empty runtime parent
  and verifies both removals; targeted CRM E2E 4/4 and final full E2E left dev
  clean.
- Regression tests: `test_e2e_fixture_utils.py` (4) and
  `test_seed_live_room_cleanup.py` (1); probe E2E 6/6, catalog E2E 11/11.
- Full report: [ARCADE-E2E-FIXTURE-RELIABILITY_REPORT.md](ARCADE-E2E-FIXTURE-RELIABILITY_REPORT.md).

## 4. SEO technical acceptance

Live HTTP/DOM audit of home, catalog/filter/search/pagination/HTMX, genre,
detail, leaderboard state, play, robots, sitemap and 404:

- canonical/hreflang/x-default present and consistent; filtered query/page kept;
  JSON-LD valid; sitemaps contain only real published content and all URLs 200;
  robots excludes account/CRM/play; custom 404 works.
- Owner-policy observations: filtered/search URLs indexable with tracking query;
  play shell relies on robots disallow; auth pages not disallowed; sitemap
  includes fallback language/genre variants and every Genre row, including
  empty ones (observed via the fixture leak; fixture fixed, policy unchanged);
  410 not exercised.
- Report: [ARCADE-SEO-TECH-ACCEPTANCE-001_REPORT.md](ARCADE-SEO-TECH-ACCEPTANCE-001_REPORT.md).

## 5. Visual acceptance

Real browser screenshots at 1440 and 390 px; P0 card cover and Play CTA gaps,
P1 duration/text, P2 home hierarchy and empty-state placement. No redesign
applied. Report:
[ARCADE-PUBLIC-CATALOG-VISUAL-ACCEPTANCE_REPORT.md](ARCADE-PUBLIC-CATALOG-VISUAL-ACCEPTANCE_REPORT.md).

Screenshots: [docs/review/ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001/](../review/ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001/)
(11 files, including mobile).

## 6. Residuals and decisions

- `MAX_TAG_FILTERS=32`; exactly one reset action in the result state; HTMX-safe.
- supported_languages plan: sequential scan on 7 rows; no index/migration without
  owner approval. `_ui_string` per-page Language queries measured, not changed.
- LR-3 owner decision package: [ARCADE-LR3-E2E-DECISION_PACKAGE.md](ARCADE-LR3-E2E-DECISION_PACKAGE.md);
  recommendation **B, fresh isolated E2E runtime**, no production allowlist
  exception.
- Filtered/search indexing policy: owner decision.
- Card cover/CTA and duration boundaries: owner product decisions.
- Test accounts/probe E2E users/storage rows remain dev-only.
- Dev `worker` container is unhealthy (`celery inspect ping` gets no pong); a
  targeted restart did not restore it. This is a pre-existing dev-lite
  infrastructure residual (R-069), not caused by this package; E2E and gates do
  not depend on it, but async dev features cannot be exercised until ops fixes
  it. No production/staging impact is claimed or tested here.
- Dev `/readyz` reports 503 `backup: stale` (R-070), a pre-existing dev
  data/ops state; public pages and tests are unaffected. No backup was run,
  deleted or rewritten in this package.
- QA/reviewer minor notes retained: the CRM package artifact has no
  post-deletion check (private storage, version row deleted), the shared
  `e2ecrm` cleanup is serial-only, and a real genre must exist for the archive
  repoint (dev always has `casual`; absence fails loudly). These do not affect
  the public surface.

## 7. Final verification

| Check | Result |
|---|---|
| Fresh-DB gate 1 | **1424 passed, 20 skipped, 1 warning, 1375.06 s, exit 0** at `705d262` |
| Fresh-DB gate 2 | **1424 passed, 20 skipped, 1 warning, 1461.34 s, exit 0** at `705d262` |
| Full browser E2E | **43 passed, 1 failed (LR-3 host-loss) in 923.96 s** at `705d262`; not an overall PASS |
| Targeted CRM E2E | 4/4; cleanup removed genre and runtime |
| Targeted catalog/genre/a11y E2E | independent QA re-run **11/11** (catalog filters 6, genre 2, a11y 3); probe 6/6 verified separately |
| Targeted unit/integration | independent QA **50/50** across catalog filters/empty search/SEO/structured data/genre/sitemap/public + fixture cleanup tests |
| SEO targeted tests | 91 passed |
| `make lint` | all checks passed; 551 files formatted |
| `make types` | 413 source files, no issues |
| Django check/makemigrations | no issues / no changes |
| Stack health | `./verify_stack.sh`: web/db/redis/nginx/zip-worker healthy, `/healthz` ok, `/en/` 200, CRM 302, CSS/manifest 200, game host 404. The separate `worker` container remains **unhealthy** (pre-existing, independent of this package; E2E passed without it) |
| Independent QA | **PASS WITH RESERVATIONS** at `705d262`: 50/50 targeted unit+integration (exit 0 each), 11/11 targeted browser E2E (catalog filters 6, genre 2, a11y 3), post-run public surface clean (two real games, `casual` only, two runtime dirs, `e2ecrm` 404, six sitemaps × 5 URLs, no e2e/probe in HTML/sitemap). Reservations: CRM teardown's own live re-run not repeated (static idempotency review + prior 4/4), optional package-file post-check, pre-existing `/readyz` stale backup and unhealthy worker, untracked root junk file |
| Code reviewer | **ACCEPT** at `705d262` (delta review after ACCEPT at `3cffd8d`); no blockers/majors; only minor/nit notes (pre-fix residue is fail-fast, package-file post-check optional, docstring) |
| Security | **ACCEPT WITH RESERVATIONS** at `dab81d3`; M1/M2/M3/M4/M5 runtime/genre/unlink fixes applied; `705d262` is test-only teardown with no new security-sensitive surface; remaining notes are dev-only path trust, probe E2E users/storage, and UX notes |

## 8. Recommended next milestone

`ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001`: card cover/16:9, Play CTA,
description clamp, duration boundary confirmation and home hierarchy, after
owner approves the visual/P0 choices. LR-3 isolated runtime is a separate
infrastructure follow-up if option B is approved.

Product acceptance is owner-level and is not claimed.

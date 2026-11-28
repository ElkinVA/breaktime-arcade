# ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001 — milestone report

**Status: technical closeout complete — two consecutive fresh-DB gates green;
one documented browser-E2E environment blocker remains; product acceptance is
owner-level.** Independent code and security reviews are complete and their
actionable reservations were fixed and re-checked. Independent QA result is
recorded below before the final docs commit.

## Goal

One integrated stage covering:

1. repository integrity and safe Git continuation;
2. deterministic stabilization of the full fresh-DB regression gate;
3. browser E2E environment parity for the catalog discovery journeys;
4. the catalog filters/search/empty-state/SEO/localization/accessibility
   vertical (`§2.8`, `§2.19`);
5. security hardening of generic local language-path overrides;
6. integrated QA, independent review and owner evidence.

Base for the stage: `d074b4e` (reliability stabilization).
Branch: `feature/ARCADE-HOME-DISCOVERY-001`.

## Repository integrity

- The feature remote was verified at `901cdc7`; local HEAD `fb93465` was a
  descendant on the same branch, so an ordinary fast-forward push
  `901cdc7..fb93465` was performed. No force push, reset or history rewrite
  was used.
- PR #1, the Platform Integration Baseline branch and `main` were not
  modified or merged. No mixed PR was created.
- The untracked root artifact `": refresh Claude project guidance\""` was
  left untouched and was never staged or committed.
- The final feature branch is ahead of its remote only by the milestone
  commits; integration to `main` remains an owner step.

## Commits

| Commit | Purpose |
|---|---|
| `d074b4e` | step-up clock-skew tolerance and frozen session-activation test clock |
| `58b6ca4` | catalog filter/search/empty-state/SEO/localization vertical, security hardening, tests |
| `9deb6b4` | RU public strings, 360px header wrap, E2E throttle-bucket isolation |
| `e06307c` | wide-screen filter action alignment |
| `1d4ac64` | batched-card query expectation and CRM translation-filter test update |
| `8849dee` | reject C0/DEL control characters in local language overrides |
| `03e709d` | preserve genre-page query in hreflang/x-default alternates |
| docs commit | this report, registries and screenshots (follows the code HEAD) |

## Implemented

### Reliability

- Root cause of the two earlier full-gate failures: the WSL host clock steps
  backward by about 1.18 seconds roughly every 31 seconds; wall-clock
  comparisons in step-up and the 301-second session activation window crossed
  boundaries during a full run.
- `apps/crm/services/step_up.py` accepts a bounded 5-second backward clock
  correction but still rejects timestamps farther in the future.
- `tests/integration/test_game_sessions.py` freezes the session service clock
  for the 301-second boundary tests instead of relying on real wall time.
- `tests/unit/test_step_up.py` covers the tolerance and rejection boundaries.

### Catalog discovery

- Game-language filter uses `GameVersion.supported_languages` intersected with
  active site languages, matching the localization-badge basis.
- Search, genre, language, tags, mobile, duration and sort combine; state is
  reflected in the URL and preserved through pagination and HTMX requests.
- Empty results distinguish a too-short query, a search with no matches, and
  a filter set with no matches. The query stays in the search field, a reset
  link returns to the catalog, and popular suggestions never ignore explicit
  filters.
- Filtered catalog and genre canonical and hreflang/x-default URLs preserve
  the active query and page. Deep-page `noindex,follow` behavior is unchanged.
- Cards render localized primary genre, duration and mobile labels; detail and
  leaderboard labels are localized; EN/RU filter, rating, leaderboard, error
  and shared-shell strings are seeded through data-only migrations.
- The mobile header wraps instead of overflowing at 360px; filter actions are
  aligned on wide screens.
- The language switcher rejects external, backslash, encoded-separator,
  dot-segment and C0/DEL control-character local overrides before rendering.

### E2E infrastructure

- New disposable catalog filter/game/version/tag fixture through the dev stack;
  cleanup removes the fixture genre/tag/version/runtime artifacts and archives
  the immutable Game rows.
- New Playwright coverage: search + language + genre combination, empty state
  and reset, HTMX URL update, browser back/forward, and 360/390/768/1280
  overflow checks.
- The E2E conftest resets the dedicated throttle cache before each test.
  Product rate limits remain active inside each test; this prevents the shared
  Docker source address and the no-cookie guest bucket from leaking between
  independent browser contexts.

## Known blocker — full browser suite 43/44

The only full-suite failure is the pre-existing LR-3
`test_host_loss_requires_the_real_120_second_window`: it waits for `#claim-host`
in the published `whos_undercover_live` dev runtime, but that runtime predates
the host-loss UI. The current source contains `#claim-host`.

Two non-bypass attempts were made and recorded:

1. A disposable current-source game imported/published under a unique
   `technical_id` is rejected by the static
   `apps/rooms/services/rooms.py::LIVE_ROOM_GAMES` allowlist.
2. Republishing the current source under the canonical
   `whos_undercover_live` id is rejected by
   `V_PUBLISHED_UPDATE_BLOCKED`; the published version is immutable.

No allowlist, publishing guard, test timeout, assertion or skip was changed to
hide this. A 44/44 PASS is **not** claimed. The remaining 43 tests passed,
including both EN/RU genre journeys, both catalog filter modules, a11y and
portal-shell scenarios.

## Verification

| Check | Result |
|---|---|
| Target integration selection (QA rerun at final HEAD) | `168 passed, 0 failed, 0 skipped`, exit 0 on a fresh `--create-db`; 10 files listed in the QA record |
| Full integration suite (fresh DB, after test fixes) | exit 0; only expected `s` skips |
| Full fresh-DB gate 1 (`make test-fresh`, own `--create-db`) | **1418 passed, 20 skipped, 1 warning, 1021.97 s, exit 0** |
| Full fresh-DB gate 2 (`make test-fresh`, own `--create-db`) | **1418 passed, 20 skipped, 1 warning, 867.18 s, exit 0** |
| Two consecutive independent fresh DBs | **yes — separate `--create-db` runs, zero failures** |
| Genre discovery E2E | 2 passed (en, ru) |
| Catalog filter E2E | 6 passed (search/language/genre, empty/reset, HTMX/history, 360/390/768/1280) |
| Catalog a11y E2E | 3 passed |
| Full browser E2E (final HEAD) | **43 passed, 1 failed in 724.90 s** — only LR-3 host-loss (blocker above) |
| `make lint` | all checks passed; 547 files formatted |
| `make types` | no issues in 413 source files |
| `python manage.py check` | no issues |
| `makemigrations --check --dry-run` | no changes detected |
| `migrate --plan` | no planned migration operations |
| `./verify_stack.sh` | stack healthy on the final check (`/healthz`, `/en/`, CRM 302, CSS/manifest 200, game host 404; all listed containers healthy). One earlier sample showed the separate worker container unhealthy; it was healthy again on the final sample and this package did not change it |
| Screenshots | 8 real-browser screenshots in `docs/review/ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001/` |

## Independent review

- **Code reviewer: ACCEPT WITH RESERVATIONS**, no blockers. Verified the
  language filter equals effective languages, URL/HTMX/pagination, SEO,
  fallback truthfulness, migrations and test quality; it explicitly accepted
  the 4→5 query-count and CRM q-filter test changes as legitimate, not
  masking. Its one actionable SEO reservation — genre-page hreflang dropped
  the active query while the canonical kept it — was fixed in `03e709d` and
  re-checked as closed. Remaining non-blocking notes: raw genre code on a
  translation-less detail breadcrumb/card fallback, duplicate reset-link
  `data-testid` in one URL-filter plus search-fallback flow, no GIN index on
  `supported_languages`, one unused `rank` annotation, and `_ui_string`
  per-call Language queries.
- **Security auditor: SECURITY ACCEPT**, no blockers. Its only actionable
  reservation (C0/DEL control characters, including tab/newline, could pass
  the generic local-path validator for a future caller) was fixed in
  `8849dee` and re-checked as closed. Remaining notes: repeated `tag` params
  have no explicit upper bound (pre-existing; request-line limit constrains
  it), and the stray untracked root artifact must not be committed.
- **Independent QA: PASS WITH RESERVATIONS**, no false PASS and no
  skipped/xfailed blocker. It independently reran the target integration
  selection (**168 passed, exit 0**, fresh DB), the targeted browser suites
  (**11 passed**, catalog filters 6 + a11y 3 + genre 2), verified gate logs,
  44-test E2E collection, screenshots and fixture cleanup. Reservations were
  documentation wording/the non-reproducible earlier 175-test number (fixed
  here), a leftover published disposable `whos_undercover_live_e2e` dev row
  visible in the first screenshot set (archived and the screenshots
  recaptured), pre-existing `e2ecrm` dev rows, and a transiently unhealthy
  dev worker container (healthy on the final stack check). The QA review did
  not find masked failures or weakened assertions.

## Residuals and owner decisions

- Product acceptance is owner-level; this package does not claim it.
- Full browser suite remains 43/44 because of the published-runtime /
  `LIVE_ROOM_GAMES` / `V_PUBLISHED_UPDATE_BLOCKED` combination above. Owner
  decision required for either a configurable E2E room allowlist or a dev
  runtime refresh/republish policy.
- Filtered/search URLs are canonicalized and hreflang-preserved but remain
  indexable on pages 1–5. Owner may want a separate SEO policy for filtered
  and search-result URLs; no mass/low-quality page generation was added.
- Empty-search suggestions respect explicit filters. If the owner wants
  unfiltered popular suggestions despite filters, that is a product decision;
  this package deliberately avoids showing games that violate user filters.
- §2.8 card cover/16:9/play-button completeness and duration boundary wording
  (`≤5 / 5–15 / 15–30 / 30+`) remain existing product questions outside this
  delta.
- Reviewer/security non-blocking notes: raw genre code remains a fallback on
  translation-less genre references; the filter-reset action can appear twice
  in one URL-filter plus search-fallback render; `supported_languages` has no
  GIN index yet; repeated `tag` parameters have no explicit cap (pre-existing,
  bounded by the nginx request line); `_ui_string` performs bounded per-call
  Language queries; the unused disposable live-room helper remains test-only.
- RU strings added here are repository seed copy authored in this package; they
  are published rows, not a substitute for owner language/legal review.
- Archived E2E Game rows remain physically by the permanent DELETE invariant;
  runtime/package/version/tag/genre artifacts are removed.
- The disposable live-room helper remains unused because of the allowlist
  blocker; it is not part of the product path.
- Dev-only residues: pre-existing `e2ecrm` genre/game rows remain; the dev
  `worker` container is unhealthy independently of this package; the E2E
  throttle-reset helper ignores a failed cache clear (documented failure mode,
  no product throttling disabled).
- No production/staging deploy, no PR, no merge to `main`, no PR #1 change and
  no CI claim are made.

## Git plan

- Current branch is `feature/ARCADE-HOME-DISCOVERY-001`, stacked on the
  Platform Integration Baseline and PR #1 review branch.
- Only an ordinary fast-forward push of this feature branch is permitted after
  the final report; no force push, rewrite, merge to `main`, PR #1 edit or
  mixed PR.
- After owner integrates PR #1, recreate a fresh branch from updated `main`,
  cherry-pick the milestone commits and verify the diff contains only this
  stage.

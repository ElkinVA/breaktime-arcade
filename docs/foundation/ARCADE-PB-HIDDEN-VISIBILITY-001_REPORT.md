# ARCADE-PB-HIDDEN-VISIBILITY-001 — report

**Date:** 2026-12-05
**Status:** IMPLEMENTED — OWNER-PRIVATE HIDDEN PERSONAL BEST; INDEPENDENT
CODE AND SECURITY REVIEWS ACCEPT; OWNER ACCEPTANCE PENDING; **NOT PRODUCTION
READY**.

## 1. Scope and provenance

- Start SHA: `ed083abad013969f7e0c70c49de17d64a83b5915`.
- Implementation SHA: `7e61f6dfc8ae37d2eaa473e867a30a4c54d50734`.
- Docs and final SHA: recorded in the final handoff.
- Branch: `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`.
- PR #11: Draft/open/unmerged on base `infra/ARCADE-PRODUCTION-RUNTIME-001`.
- Owner decision OD-PB-001 (2026-12-04) was not reopened. This task implements
  its read-side profile requirement; it does not add a production hide/privacy
  writer.
- `main`, PR #6/#9/#10, production and staging were not changed. No merge,
  force-push, rebase, retarget or deployment was performed.

## 2. Behavior before and after

Before this change, `personal_game_records()` queried only public
`LeaderboardEntry` rows. A hidden `LeaderboardEntry` or hidden `GameResult` did
not appear in the owner's profile, and the profile had no visibility marker.

After the change, the authenticated owner's profile shows:

- the best hidden `GameResult` per published game in the current epoch
  (`is_public=False`, not quarantined, not test);
- a hidden `LeaderboardEntry` (`is_public=False`) for the current epoch;
- an explicit localized `Hidden result` / `Скрытый результат` marker;
- no public rank for a hidden result;
- public PB, public rank and public leaderboard behavior for `is_public=True`
  rows unchanged;
- when a public PB and a hidden result coexist, the public PB remains the
  primary ranked row and the hidden value/date is shown separately;
- verified playtime independently of visibility;
- stale-epoch and unpublished-game rows excluded.

The profile response is now `Cache-Control: private, no-store` so a future
shared proxy/CDN cannot retain owner-only hidden values.

## 3. Changed files

- `apps/accounts/services/game_records.py` — owner-scoped hidden entry/result
  selection, visibility fields, coexistence handling and hidden-best window;
- `apps/accounts/templates/accounts/profile.html` — hidden badge/line and
  visibility data attributes;
- `apps/accounts/views.py` — private/no-store cache header for the profile;
- `apps/i18n/migrations/0022_seed_hidden_result_strings.py` — data-only EN/RU
  translation strings;
- `tests/integration/test_profile_records.py` — hidden visibility, owner
  isolation, public exclusion, rank, coexistence, epoch/published, direction,
  playtime, RU marker and query-count regressions;
- `tests/e2e/test_accounts_e2e.py` — real-browser owner hidden-result scenario
  and public API exclusion, with unconditional fixture cleanup.

## 4. Migration justification

No schema migration was needed. The only migration is data-only
`i18n.0022_seed_hidden_result_strings`: `{% ba_t %}` returns an empty string
for a missing key (`apps/i18n/services/dictionary.py`), so an EN/RU marker
requires published `TranslationEntry` rows. The migration is reversible,
uses the existing `(namespace, key, language)` uniqueness and follows the
`0021` seed pattern. No model, column, constraint or index changed.

## 5. Security and public behavior

- `personal_game_records()` has one caller: the `@login_required` profile view
  passing `request.user`; it has no user-id URL parameter.
- Public leaderboard, PB, personal-section, personal-attempts and rank queries
  keep their existing `is_public=True` filters.
- Hidden entries/results are owner-only, never ranked, and never returned by
  the public leaderboard or `/me/best` APIs.
- Stale epochs, unpublished games, quarantined results and test/preview
  results are excluded from the hidden profile path.
- Hidden values are not logged; the profile is a private authenticated
  response and is now explicitly `private, no-store`.
- No score validation, anti-cheat, submission, ranking, Live Room throttling,
  legal or permission behavior changed.

## 6. Tests and evidence

- `tests/integration/test_profile_records.py`: **14 passed**.
- `tests/integration/test_game_leaderboard_personal.py`,
  `test_leaderboard_api.py`, `test_game_results.py`: **43 passed**.
- Full fresh-database suite: **1768 collected, 1747 passed, 21 skipped, 0
  failed/errors, exit 0** in the CI `quality` job on a fresh database
  (`47496357268`). The run includes the eight new profile tests; E2E modules
  remain skipped in the non-E2E suite.
- Ruff: **All checks passed**; Ruff format: **586 files already formatted**.
- mypy: **Success: no issues found in 425 source files**.
- Browser E2E: **passed** in the CI `e2e` job of `47496357268`, including the
  new owner hidden-result scenario and public API exclusion.
- CI: implementation run `47496357268` on `7e61f6d` — all five jobs
  (`quality`, `django-next`, `frontend`, `e2e`, `image`) succeeded.
- Independent reviews: code **ACCEPT**; security **ACCEPT**; delta reviews
  **ACCEPT**. Residuals: no production writer currently creates hidden rows;
  CRM staff `recent_results` would include future hidden rows on the
  staff-only surface; no SQL EXPLAIN/benchmark of the owner-scoped window.

## 7. Residual risks

- The read path is dormant until a hide/privacy writer exists; this task does
  not create one.
- A future hide flow must preserve the distinction between public PB and
  hidden result; this report and the service docstring record the intended
  semantics.
- No staging or production deployment, no owner acceptance, and no Production
  Ready claim.

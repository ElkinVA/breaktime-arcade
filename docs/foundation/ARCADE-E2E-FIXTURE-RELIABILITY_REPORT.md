# ARCADE-PUBLIC-PLATFORM-ACCEPTANCE — E2E fixture reliability

**Date:** 2026-11-28. **Scope:** local browser E2E fixtures only.

## Implemented

### Fail-fast shared fixture command

`tests/e2e/fixture_utils.py` centralizes the fixed Docker Compose command:

- missing Docker, unavailable `web`, non-zero exit and timeout raise
  `FixtureError` with bounded stdout/stderr; they never silently continue;
- no shell interpolation, no user-supplied command fragments;
- `tests/e2e/conftest.py` now fails the test session when the dedicated
  throttle-cache reset cannot run. Product rate limits remain enabled inside
  every test; only cross-test buckets are reset.

Regression tests: `tests/unit/test_e2e_fixture_utils.py` (missing Docker,
failure, timeout, exact fixed command).

### Probe lifecycle

`tests/e2e/test_game_runtime_e2e.py` now owns the test-only probe lifecycle:

1. runs `manage.py probe_seed`;
2. publishes the probe runtime via the real `scripts/publish_probe.py`;
3. runs the six probe scenarios;
4. archives the probe Game, removes its versions/runtime/media and deletes the
   probe genre, including after a test failure.

`tests/e2e/probe_fixture.py` is idempotent and only targets the fixed
`probe` id. It derives the nginx runtime directory from the first host label
(`probe`, not `probe.games.test`), runs as the runtime owner UID 10001, verifies
that removal actually happened and removes the empty parent. `make probe-clean`
exposes the same cleanup manually. The E2E module passes 6/6, leaves
`published == [whos_undercover, whos_undercover_live]` and leaves no
`/app/runtime/probe` directory.

### CRM fixture lifecycle

`tests/e2e/test_crm_e2e.py` seeds three staff/game/version scenarios per run.
Its cleanup previously reset `current_version`, deleted the version and
archived the Game row, but left the shared `e2ecrm` genre referenced by the
archived fixtures. The genre page stayed public (200) and appeared in the
per-language sitemap after a run.

The cleanup now (`705d262`):

- resets the fixture Game to an existing real genre and removes `GameGenre`
  joins before archiving;
- deletes the `e2ecrm` genre only when no other Game or join references it;
- removes the runtime hash directory, removes the empty host-label parent and
  raises when the runtime path still exists;
- raises when the `e2ecrm` genre still exists after cleanup, so a future leak
  fails the E2E instead of silently polluting the public catalog.

After the targeted CRM module (4 passed) and the full suite, dev has
`genres == ['casual']`, no `e2ecrm` references and only the two real runtime
directories. Each language sitemap again contains 5 URLs. Archived `e2ecrm*`
rows left by pre-fix runs still referenced the genre; they were repointed to
`casual` once in this package. If such residue reappears, cleanup fails loudly
(`CRM_E2E_CLEANUP=failed genre remains`) instead of silently leaking it.
Independent reviewer verdict for `705d262`: **ACCEPT**; the remaining notes are
non-blocking (package-file post-check optional, module docstring, fallback-absent
and pre-fix-residue fail-fast behaviour).

### Live-room seed helper

`tests/e2e/seed_live_room.py` now:

- writes a partial state file before import/publish validation, so a failed
  import/publish can still be cleaned;
- tolerates missing `game_id`/`version_id`/paths on cleanup;
- removes leaderboard entries, results, sessions, credits/stats, assets,
  translations, genre/tag links, version and runtime/package artifacts;
- archives the immutable Game row and deletes the state file idempotently.

Regression test: `tests/unit/test_seed_live_room_cleanup.py` covers a
source-only partial state and repeated cleanup. The full live-room failure was
also retained: the canonical published runtime still blocks the host-loss
scenario; see the separate LR-3 decision package.

## Security review

Independent security review at code HEAD `dab81d3`: **ACCEPT WITH
RESERVATIONS**, no blocker. It verified fixed argv/no-shell commands,
fail-closed Docker/timeout handling, dev-only throttle scope, permanent Game
DELETE handling, fixed probe id, and no new XSS/injection surface. Minor
dev-only reservations: probe genre deletion checks primary-genre references
but not additional-genre links; `seed_live_room` trusts operator state paths
inside the container; `probe_seed` has a `PYTEST_CURRENT_TEST` bypass for its
DEBUG guard; `probe-clean` runs as uid 1000 while runtime files are owned by
uid 10001; the existing root junk file remains untracked. None blocks the
stage; they are recorded for follow-up.

## Final verification

- Targeted CRM module at `705d262`: **4 passed**; dev left with `genres ==
  ['casual']`, no `e2ecrm` references and only the two real runtime directories.
- Full browser suite at `705d262`: **43 passed, 1 failed in 923.96 s**. The only
  failure is the known LR-3
  `test_host_loss_requires_the_real_120_second_window`; it is not skipped or
  weakened. After the run the published catalog is exactly the two real games,
  `/app/runtime` contains only their directories, `/en/genres/e2ecrm/` returns
  404 and every per-language sitemap has 5 URLs.
- Two fresh-DB gates at `705d262` are green: gate 1 **1424 passed, 20 skipped,
  1 warning, 1375.06 s, exit 0**; gate 2 **1424 passed, 20 skipped, 1 warning,
  1461.34 s, exit 0**.
- Independent QA at `705d262`: **PASS WITH RESERVATIONS** — 50/50 targeted
  unit+integration, 11/11 targeted browser E2E, post-run public surface clean.
  Reservations are verification depth (CRM teardown not re-run by QA itself;
  static idempotency plus the separate 4/4 module run), optional package-file
  post-check, serial-only shared-genre cleanup, and pre-existing dev
  `/readyz` stale-backup/unhealthy-worker notes.

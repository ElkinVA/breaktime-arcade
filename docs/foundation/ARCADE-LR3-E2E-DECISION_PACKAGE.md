# ARCADE-LR3-E2E — owner decision package

**Status: decision required; no policy exception implemented.**
**Date:** 2026-11-28. **Code context:** `03e709d`.

## Problem

The only failing full-browser test is:

`tests/e2e/test_live_rooms_e2e.py::test_host_loss_requires_the_real_120_second_window`

It waits for `#claim-host` in the published `whos_undercover_live` runtime.
The current source contains the control, but the published dev runtime is the
older bundle without it. The test is not skipped or weakened; full E2E is
**43 passed, 1 failed**.

Two guards currently prevent the obvious repairs:

- `apps/rooms/services/rooms.py::LIVE_ROOM_GAMES` is a static production
  allowlist; a disposable current-source game id is rejected.
- The published `whos_undercover_live` version is immutable and republishing
  the canonical id is rejected by `V_PUBLISHED_UPDATE_BLOCKED`.

## Option A — dedicated test-only room allowlist

Add a strictly DEBUG/test configuration that appends disposable game ids to
the room-create allowlist (for example an env/setting consumed only by the
dev-lite E2E stack).

- **Cost:** low — a small settings/read-path change and tests.
- **Repeatability:** medium — unique disposable games work, but the allowlist
  must remain explicitly test-scoped.
- **Security:** medium risk — a new configuration surface in an authorization
  path; a mis-set production/staging env could admit non-room games. It must
  be fail-closed outside DEBUG/test and covered by negative tests.
- **Realism:** high for room behavior, but the game is still a disposable
  technical id, not the canonical seed.
- **Preserves host-loss window:** yes.

## Option B — reproducible fresh E2E runtime (recommended)

Run the browser suite against an isolated disposable E2E database/stack:

1. create a fresh E2E database and run migrations;
2. import the current `games-src/whos_undercover_live` through the real ZIP
   import pipeline;
3. publish it under the canonical `whos_undercover_live` id through the real
   publish path (allowed because the E2E database has no immutable published
   version yet);
4. serve the generated runtime through the E2E nginx root;
5. run the existing host-loss test unchanged;
6. tear down the disposable database, runtime and package artifacts.

- **Cost:** medium/high — isolated compose project/database and repeatable
  setup/teardown; no production policy change.
- **Repeatability:** high — every run starts from a fresh DB and current
  source; the canonical id is naturally publishable because it is fresh.
- **Security:** high — `LIVE_ROOM_GAMES` and
  `V_PUBLISHED_UPDATE_BLOCKED` remain exactly as in production; no test
  allowlist and no authorization exception.
- **Realism:** highest — real import/publish, canonical game id, current
  source, real runtime origin.
- **Preserves host-loss window:** yes.
- **Risk:** environment complexity and cleanup correctness; mitigate with a
  single disposable DB per run and idempotent teardown.

## Comparison

| Criterion | A: test allowlist | B: fresh isolated runtime |
|---|---|---|
| Production policy exception | Yes, test-gated | No |
| Authorization surface changed | Yes (risk) | No |
| Real canonical seed | No | Yes |
| Real import/publish pipeline | Disposable id only | Yes |
| Repeatability | Medium | High |
| Setup cost | Low | Medium/high |
| Recommended | No | **Yes** |

## Recommendation

**Choose B.** It keeps the production allowlist and immutable-version guards
intact, exercises the real pipeline and canonical runtime, and makes the
43/44 blocker disappear without a test-only policy exception. A is only a
fallback if B's isolated-stack cost is rejected by the owner.

This package does not implement either option and does not weaken
`LIVE_ROOM_GAMES`, `V_PUBLISHED_UPDATE_BLOCKED`, immutable versions, or the
120-second assertion.

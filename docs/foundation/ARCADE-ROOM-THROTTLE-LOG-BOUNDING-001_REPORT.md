# ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED — trusted sandbox checks and QA
passed; independent reviewer **accept** with three limitation/process minors;
independent security review **ACCEPT** with three minor limitation findings.
Not owner-accepted and not Production Ready.
**Commit:** `1faf31c` (timer-triggered run, completed 14:27:48 MSK).

## 1. What changed

- `apps/rooms/api/throttling.py` now counts every room subject/IP denial in a
  process-local, lock-protected `Counter[(scope, layer)]`.
- Structured `room.throttle.rejected` events are bounded to one per
  `(scope, layer)` per `ROOM_THROTTLE_LOG_WINDOW_SECONDS=60`. The event carries
  only `scope`, `layer`, `window` and `suppressed`; it no longer emits
  `retry_after`. Retry-After remains a response-header concern.
- Telemetry failures are best-effort and cannot change allow/deny decisions;
  fail-open/fail-closed policy and rates are unchanged.
- Tests cover burst bounding, exact counters, identity/secret absence,
  formatter whitelist and fixture isolation. No schema or migration change.

## 2. Verification

Trusted sandbox on `1faf31c`: full pytest exit 0; ruff check/format exit 0
(539 files); mypy exit 0 (414 files); `makemigrations --check --dry-run` no
changes; JS 47/47; independent QA pass; reviewer accept.

## 3. Residuals

- Security review accepted with three minor limitations: an unflushed
  window-tail exists only in the process-local counter; aggregation is
  per-worker rather than cluster-global; and current-state docs were stale
  (fixed in this report/registry update).
- The suppressed tail of a window that ends without another denial is held
  only in the process-local counter until the next event for that key; exact
  count remains in memory but is not independently persisted.
- Aggregation is per Gunicorn worker, not cluster-global: total lines bound by
  workers × windows.
- No external alert/monitoring is claimed; `ARCADE-THROTTLE-FAILOPEN-MONITORING-001`
  remains BLOCKED.
- Reviewer flagged current-state docs for refresh; this report and registries
  update that record.
- R-074/R-075 remain open.

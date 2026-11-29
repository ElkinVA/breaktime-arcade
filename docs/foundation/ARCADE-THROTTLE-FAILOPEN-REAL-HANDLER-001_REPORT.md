# ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001 — report

**Date:** 2026-11-29. **Status:** IMPLEMENTED (technical candidate) — trusted
sandbox checks, independent QA, review and security evidence are produced by
the orchestrator/parent after handoff; not owner-accepted. **R-075 remains
OPEN.** **No production or staging claim and no external alert claim.** Scope is
tests and documentation only: no production code, rate, settings, permission,
CSRF, CSP, fail-open policy, schema or alert change. Model: developer
`deepseek-flash[1m]`.

This is the non-blocking real-handler follow-up queued by the security audit of
`ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001` (informational finding 3). That task
proved the `contextlib.suppress(Exception)` guard with a **mocked** module
logger whose `error` raised. This task proves the same guard through the
**real** `apps.gameplay.api.throttling` logger and a real
`logging.Handler`/`logging.Formatter` failure, so the guard is exercised against
actual logging dispatch rather than a mock seam.

## 1. Change

`tests/unit/test_throttle_failopen_counter.py` (tests only) adds real logging
sinks and tests; the existing mocked-logger tests are unchanged and remain:

- `_RaisingEmitHandler(logging.Handler)` — a real `logging.Handler` whose
  `emit` raises `RuntimeError` carrying IP/user/session/guest/backend-like
  text, to prove that text never reaches the bounded event fields;
- `_RaisingFormatter(logging.Formatter)` plus `_FormattingHandler` — a real
  formatter that raises, driven by a handler that calls `self.format(record)`
  directly. This is deliberate: the stdlib `StreamHandler.emit` catches
  formatter errors via `handleError`, but a broken sink that does not swallow
  its own error propagates, which is what the guard must survive;
- `_isolated_throttle_logger()` — a context manager that snapshots the real
  logger's handlers, level, `propagate`, `disabled` and the global
  `logging.disable` level, attaches the test sink to the real logger, and
  restores everything in `finally`.

New tests:

1. `test_real_raising_handler_propagates_through_logging_dispatch` — control
   proving the real sink failure actually escapes ordinary logging dispatch
   (`pytest.raises(RuntimeError)`), so the guard tests below are not vacuous.
2. `test_isolated_throttle_logger_restores_global_logging_state` — proves the
   helper restores handlers, level, propagation, disabled flag and global
   disable level, i.e. the test does not leak global logging state.
3. `test_real_handler_emit_failure_does_not_escape_fail_open` — real raising
   handler, `RedisError` forced through `ThrottleCacheMixin.cache`; fail-open
   `RoomReadIpRateThrottle` returns `True` with no escaped exception, the
   `("rooms_read_ip", "RedisError", False)` counter increments exactly by one
   (and the total count by one), and the captured event record has only
   `event`/`scope`/`error`/`fail_closed`/message with no raw IP, user, session,
   guest or exception text.
4. `test_real_handler_emit_failure_does_not_escape_fail_closed` — same real
   raising handler with `ReportsIpRateThrottle`; returns `False` (fail-closed),
   `("reports_ip", "RedisError", True)` increments exactly by one, and the
   bounded record stays identity-free.
5. `test_real_formatter_failure_does_not_escape_fail_open` — the same proof via
   a real raising formatter: no exception escapes, `True` is returned, the
   counter delta is exactly one and the bounded record is identity-free.

All tests use `monkeypatch` for the forced cache and `_last_failure_log`
(isolated per test) and the context manager's `finally` for logging state, so
they are deterministic and do not depend on test ordering.

## 2. Unchanged behaviour

- No production file changed. The guard, exact counter, log rate-limit window,
  fail-open/fail-closed decisions and log field set are exactly as shipped in
  `f0589512`.
- No rate, settings, permission, CSRF, CSP, schema, migration or alert change.
- No test-only production hook or bypass was added; the tests attach a sink to
  the real logger object the production module already holds.

## 3. Files

- `tests/unit/test_throttle_failopen_counter.py` — new real-handler/formatter
  helpers and five tests; existing tests untouched.
- `docs/foundation/ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001_REPORT.md`
  (this file).
- Registry/status notes only: `docs/status/BACKLOG.md`,
  `docs/status/PROJECT_STATUS.md`, `docs/handoff/NOW.md`,
  `docs/tasks/TASK_HISTORY.md`.

## 4. Verification status and known limitations

- The model sandbox did **not** run pytest/ruff/mypy or the sandbox runner. The
  orchestrator's trusted sandbox runs the full checks on the committed
  candidate; independent QA/review/security evidence follows after handoff. No
  green-check claim is made in this report.
- The test uses the real logger/handler/formatter dispatch and the real
  `ResilientThrottleMixin`/throttle classes, but forces the backend failure via
  the same cache-property seam the existing counter tests use (local unit
  scope). It is not a Redis, HTTP, staging or production run.
- The real-sink failure is a `RuntimeError`, which is an `Exception`; the guard
  intentionally suppresses `Exception` (not `BaseException`) to preserve
  signal/interpreter-shutdown interrupt semantics. This task does not change
  that policy.
- If the log sink raises, the single rate-limited `throttle.cache_failed` event
  is dropped (no fallback logging, to avoid recursion); the exact process-local
  counter remains authoritative. No cross-worker aggregation or external alert
  exists — `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` remains **BLOCKED** and
  R-075 remains **OPEN**.

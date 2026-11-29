# ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED (technical, `f0589512`,
timer-triggered) — trusted sandbox checks, QA PASS, independent reviewer
ACCEPT (one minor) and independent security audit ACCEPT (two minor and one
informational finding). Not owner-accepted; R-075 remains **OPEN**. No rate, schema, permission, CSRF,
CSP, fail-open-policy or external-alert change. Models: developer
`deepseek-flash[1m]`; QA `deepseek-flash`; independent reviewer
`deepseek-v4-pro`; independent security-auditor (Pro).

This is the logger-handler follow-up requested by the
`ARCADE-THROTTLE-FAILOPEN-HARDENING-001` security audit (finding M1). It is
not a duplicate of that task: hardening moved the 60-second log-limit
timestamp under the counter lock, but left `logger.error` itself unguarded.
A broken log handler or formatter could therefore still raise out of
`_record_throttle_failure` -> `allow_request`, turning a throttle-cache
outage into an HTTP 500 instead of the intended fail-open result (or the
intended fail-closed denial).

## 1. Change

`apps/gameplay/api/throttling.py`:

- imports `contextlib`;
- wraps the rate-limited
  `logger.error(THROTTLE_CACHE_FAILED_EVENT, extra={event, scope, error,
  fail_closed})` call in `contextlib.suppress(Exception)`;
- keeps the exact `(scope, exception class, fail_closed)` counter increment
  and the 60-second window decision under
  `_throttle_failure_counts_lock`;
- keeps the log call outside the lock, so a slow or broken sink cannot block
  other requests;
- suppresses `Exception`, not `BaseException`, so signals and interpreter
  shutdown can still interrupt the request;
- does not attempt fallback logging, avoiding recursive logging failure.

No fallback changes the authoritative signal: the process-local counter still
records every cache failure exactly. If the log sink raises, only that one
rate-limited `throttle.cache_failed` event is lost; the counter remains exact.

## 2. Tests

`tests/unit/test_throttle_failopen_counter.py` adds:

- `test_broken_logger_keeps_fail_open_and_counts_every_failure` — a
  `logger.error` that raises; two failures return `True`, the counter delta is
  exactly 2, one bounded event is attempted, the counter lock is not held at
  log time, and the event fields contain no raw IP/user/session/guest or
  exception text;
- `test_broken_logger_keeps_fail_closed_and_counts_failure` — the same broken
  sink with `ReportsIpRateThrottle`; it returns `False` (fail-closed), the
  counter delta is exactly 1, the lock is not held at log time, and the event
  fields remain bounded and identity-free.

Existing counter, concurrency, identity and JSON-formatter tests remain
unchanged.

## 3. Verification

Orchestrator trusted sandbox on candidate `f0589512`:

- full `pytest -q` exit 0; only the pre-existing `zipfile` duplicate-name
  `UserWarning`;
- `python manage.py makemigrations --check --dry-run` exit 0 — “No changes
  detected”;
- `ruff check` + `ruff format --check` exit 0 — 540 files already formatted;
- `mypy` exit 0 — no issues in 414 source files;
- `node --test tests/js/*.test.mjs` exit 0 — 47/47 pass.

QA: **PASS**. Independent reviewer: **ACCEPT** with one minor (the guard
intentionally swallows logging-programming errors for this single telemetry
call; the counter and decisions are unaffected). Independent security audit:
**ACCEPT** with two minor and one informational finding: (1) `Exception`
suppression can hide a future logging-programming error, acceptable because
the exact counter increments before the guarded call and tests pin the call
shape; (2) a raising sink drops that rate-limited event with no fallback,
intentional to avoid recursive logging; (3) the tests use a mocked logger,
proven sufficient because a raising mock would escape `allow_request` without
the guard, with a real-handler test queued as a non-blocking follow-up. The
guard covers handler/formatter failures, preserves interrupt semantics and
does not alter the fail-open/fail-closed decisions or lock order.

Targeted `tests/unit/test_throttle_failopen_counter.py`: 8 tests collected,
8 passed, exit 0 in the host venv. The full suite is reported as exit 0
without inventing a pass count.

## 4. Limitations

- If the log sink raises, the single rate-limited event is dropped; no
  fallback event is attempted. The exact process-local counter is the
  authoritative evidence.
- The counter is process-local; there is no cross-worker aggregation and no
  external alert. `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` remains
  **BLOCKED**; R-075 remains open.
- No HTTP/Redis/PostgreSQL or production load test is performed by this task;
  the change only hardens the existing exception path.

## 5. Files

- `apps/gameplay/api/throttling.py`
- `tests/unit/test_throttle_failopen_counter.py`
- this report and the status/registry entries updated in the closeout commit.

## 6. Follow-up

The queued READY task
`ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001` will exercise a real
`logging.Handler`/`Formatter` failure rather than a mocked `logger.error`;
this report does not claim that stronger test has been run yet.

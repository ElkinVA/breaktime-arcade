# ARCADE-THROTTLE-FAILOPEN-HARDENING-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED — trusted sandbox checks and QA
passed; independent reviewer **accept**; independent security review
**ACCEPT** with three minor observations. Not owner-accepted and not Production
Ready. **Commit:** `b3b1e75` (timer-triggered run, completed 14:51:56 MSK).

## 1. What changed

- `apps/gameplay/api/throttling.py`: the 60-second `throttle.cache_failed`
  log-rate-limit timestamp is now read and updated under the same lock as the
  failure counter. Concurrent failures increment every count exactly once and
  cannot both pass the window check; logging remains outside the lock.
- `apps/core/logging.py`: explicit comment next to the JSON whitelist that the
  `error` key must be an exception class name, never raw exception text.
- `tests/unit/test_throttle_failopen_counter.py`: OSError-path test and a
  32-thread barrier test (all failures counted, one bounded log event).

No fields, counter labels, fail-open/fail-closed decisions, rates, schema,
permissions, CSRF, CSP or external alert configuration changed.

## 2. Verification

Trusted sandbox: full pytest exit 0; ruff check/format exit 0 (539 files);
mypy exit 0 (414 files); `makemigrations --check --dry-run` no changes; JS
47/47; QA pass; reviewer accept.

## 3. Residuals

- Security review accepted with three minors: `logger.error` itself is not
  guarded (a logging-handler/formatter failure could propagate and turn an
  already-degraded cache outage into a 500; follow-up READY task
  `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001`), the 60s window is module-global
  and per-process, and `_last_failure_log=0.0` suppresses an event in the
  first 60s after process boot while the counter still increments.
- The 60s window remains module-global and can coalesce different scopes into
  one event; every failure is still counted.
- Counter is process-local, resets on restart and is not exported/scraped;
  `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` remains BLOCKED.
- The `error` whitelist rule remains a documented convention, not runtime-
  enforced.
- R-074/R-075 remain open.

# ARCADE-THROTTLE-FAILOPEN-COUNTER-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED — trusted sandbox checks and QA
passed; independent reviewer **accept** with three minor process/limitation
findings; independent security review **ACCEPT** with two minor
observability/convention findings. Not owner-accepted and not Production Ready.
**Commit:** `92f212d` (merged to local `main` by the timer-triggered run).

## 1. What was added

- `apps/gameplay/api/throttling.py`
  - `THROTTLE_CACHE_FAILED_EVENT` constant.
  - Process-local, lock-protected `Counter` keyed only by
    `(scope, exception class name, fail_closed)`.
  - `throttle_failure_counts()` snapshot for tests/operators.
  - `_record_throttle_failure()` counts every cache failure and preserves the
    existing 60-second module-global log rate limit.
- `apps/core/logging.py`: `error` and `fail_closed` added to the JSON safe
  field whitelist; existing `rate_limit` callers already pass only exception
  class names for `error`.
- `tests/unit/test_throttle_failopen_counter.py`: covers room read/command
  fail-open increments, fail-closed counting and denial, rate-limited single
  event, bounded extra fields, and absence of IP/user/session/guest/backend
  exception text.

No raw client identity is stored or logged. Fail-open/fail-closed decisions
are unchanged; the counter is observability only.

## 2. Verification

Trusted sandbox on candidate `92f212d`:

| Check | Result |
|---|---|
| Full `pytest -q` | **exit 0** (full suite; 1 skip; no failures/errors in captured output) |
| `ruff check` + `ruff format --check` | **exit 0**; 539 files formatted |
| `mypy` | **exit 0**; 414 source files |
| `makemigrations --check --dry-run` | **No changes detected** |
| JS `node --test tests/js/*.test.mjs` | **47/47 passed** |
| Independent QA | **pass** |
| Independent reviewer | **accept** with two accuracy/limitation minors and one docs-process minor |

## 3. Residuals

- Security review accepted with two minor findings: the module-global
  60-second log-rate-limit read/write is not inside the counter lock (extra
  event possible under concurrency; observability-only), and the `OSError`
  branch/concurrency path lacks a dedicated test. The `error` whitelist key is
  a convention: future callers must keep it to an exception class name.
- The counter is **process-local** (per Gunicorn worker), resets on restart and
  is not exported/scraped; no alert destination/SLO is configured.
  `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` remains **BLOCKED**.
- The existing 60-second global log rate limit can coalesce different scopes in
  one window while every failure still increments the counter.
- Adding `error`/`fail_closed` to the global formatter is a convention that
  future callers must keep bounded (only exception class names, no raw text).
- Production nginx/XFF trust and real alerting remain out of scope.
- R-075 remains open; this task adds the safe counter/event only.

## 4. Next step

Owner/infra decision on the monitoring destination and alert routing for
`ARCADE-THROTTLE-FAILOPEN-MONITORING-001`; none is claimed by this task.

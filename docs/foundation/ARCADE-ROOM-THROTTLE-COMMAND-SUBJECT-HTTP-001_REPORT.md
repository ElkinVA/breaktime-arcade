# ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001 — report

**Date:** 2026-11-29. **Status:** IMPLEMENTED (technical candidate) — trusted
sandbox checks, independent QA, review and security evidence are produced by
the orchestrator/parent after handoff; not owner-accepted. **R-074 remains
OPEN.** **No production or staging claim.** Scope is tests and documentation
only: no rate, settings, permission, CSRF, CSP, fail-open, schema or alert
change. Model: developer `deepseek-flash[1m]`.

This task closes the gap left by `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001`,
which measured the command subject/IP throttle classes in memory but explicitly
did not issue HTTP requests. It adds real-HTTP coverage for the
`rooms_command` **subject-primary** bucket.

## 1. Method

New integration test
`tests/integration/test_live_rooms.py::test_room_command_subject_primary_http_429_and_retry_after`
reuses the existing live-room helpers (`_lobby`, `_command`, `_post`,
`_assert_room_throttle_event`) and:

1. Creates a lobby with a real host and a real non-host **room member** using
   the real `RoomCommandView` HTTP path (`POST /api/v1/rooms/{id}/commands`)
   with CSRF enforced.
2. Sends one allowed `ready` command (HTTP 200 through the real view), which
   creates the real subject cache key. The key is then discovered from the
   local-memory throttle cache and normalised back to its raw DRF form; the
   guest subject serialization is private to the throttle class, so the test
   does not reconstruct or hard-code it.
3. Reads the shipped `rooms_command` cap from
   `settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` (it asserts the period is
   `min`) and fills the real subject bucket with exactly that many timestamps.
   Filling exactly the cap keeps `SimpleRateThrottle.wait()` positive, so DRF
   emits a real `Retry-After` response header.
4. Sends the next command through the real `RoomCommandView` and asserts:
   - HTTP **429**, body `code == "E_RATE_LIMIT"`, response header
     `Retry-After` present;
   - the bounded `room.throttle.rejected` telemetry event carries
     `scope="rooms_command"`, `layer="subject"`, `window` equal to
     `ROOM_THROTTLE_LOG_WINDOW_SECONDS` and `suppressed == 0`;
   - the event exposes no `retry_after` field and no raw client IP, user,
     session or guest identity (the discovered `anon:<id>` subject token and
     the alternate TEST-NET IP are absent from the serialized record).
5. Repeats the denied command from a **different client IP**
   (`198.51.100.20`, the same real member/session cookie) and asserts HTTP 429
   and `E_RATE_LIMIT`: the subject bucket is primary, so changing the client IP
   cannot bypass it. The exact process-local counter
   `room_throttle_denial_counts()` is asserted to be
   `{("rooms_command", "subject"): 2}`, proving both denials came from the
   subject layer and that the second denial was counted but suppressed by the
   bounded 60-second log window rather than re-emitted.
6. Cleans the pre-filled subject cache key in a `finally` block. The module's
   autouse fixture also clears both caches and the process-local telemetry
   counters before and after each test.

The test is deterministic: it does not loop to exhaustion, does not depend on
wall-clock drift beyond the single 60-second throttle window, and does not
depend on the private anonymous-identity serialization.

## 2. Leave path scope (documented, not exercised here)

`RoomLeaveView` declares

```python
throttle_classes = [RoomSubjectRateThrottle, RoomCommandIpRateThrottle]
throttle_scope = "rooms_command"
```

so **leave shares the exact same subject-primary bucket (`rooms_command`,
120/min) and the same IP-secondary bucket (`rooms_command_ip`, 1200/min) as
command**. A filled `rooms_command` subject bucket therefore denies
`leave` with the same HTTP 429/`E_RATE_LIMIT`/`Retry-After` behaviour and the
same bounded `scope=rooms_command, layer=subject` telemetry. Leave's own
IP-layer 429 is already covered by
`test_room_leave_ip_secondary_throttle_is_isolated`; this task does not add a
second leave-subject HTTP test and makes no claim that it did.

## 3. Unchanged behaviour

- Rates (`rooms_command` 120/min, `rooms_command_ip` 1200/min and every other
  scope), throttle settings, permissions, CSRF, CSP and fail-open/fail-closed
  policy are unchanged.
- No schema, migration or alert change.
- The test adds no bypass and no test-only production hook; it pre-fills the
  same cache key the production throttle reads/writes.

## 4. Files

- `tests/integration/test_live_rooms.py` — new test imported
  `room_throttle_denial_counts` and `django.conf.settings`; no existing test
  changed.
- `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001_REPORT.md`
  (this file).
- Registry/status notes only: `docs/status/BACKLOG.md`,
  `docs/status/PROJECT_STATUS.md`, `docs/handoff/NOW.md`,
  `docs/tasks/TASK_HISTORY.md`.

## 5. Verification status and known limitations

- The model sandbox did **not** run pytest/ruff/mypy or the sandbox runner.
  The orchestrator's trusted sandbox runs the full checks on the committed
  candidate; independent QA/review/security evidence follows after handoff.
  No green-check claim is made in this report.
- This is a real Django/DRF HTTP test with the real view and throttle classes,
  but it runs against the local-memory throttle cache and test client, not
  Redis, nginx, PostgreSQL or a CGNAT traffic sample. It is not a load test and
  not a staging/production result.
- Only the command path is exercised for the subject bucket; leave's shared
  scope is documented above and its IP-layer test already exists.
- The cache-key discovery reads LocMemCache internals (as the pre-existing
  `rooms_read` subject tests do); a different cache backend or `KEY_PREFIX`
  would require adapting the discovery, not the product behaviour.
- The test verifies the **current** implementation: a hard 429 on the room
  layers. BA-PLAT §2.20/Приложение E describe progressive challenge for the
  secondary IP signal; that policy divergence pre-dates this task, is recorded
  under R-074, and is unchanged here. This task makes no policy claim.
- R-074 (and R-075) remain open; no production readiness is claimed.

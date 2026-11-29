# ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED (technical, `fe50b6c`,
timer-triggered) — trusted sandbox checks, QA PASS, independent reviewer
ACCEPT with no findings, independent security audit ACCEPT with four
minor/informational findings. Not owner-accepted. **Limits unchanged:**
`rooms_command` (120/min) and `rooms_command_ip` (1200/min) stay exactly as
shipped. No schema, permission, CSRF, CSP, fail-open or external alert
configuration change. Models: developer `deepseek-flash[1m]`; QA
`deepseek-flash`; independent reviewer `deepseek-v4-pro`; independent
security-auditor (Pro).

This task adds the command-rate evidence requested by R-074/R-075: a
deterministic, event-driven replay of the real Live Room command throttle
classes for one full 12-player room behind one IP, recording
offered/allowed/subject-429/IP-429 counts and whether the IP bucket binds
before the 12 × 120/min subject caps.

## 1. Method

New module `tests/unit/test_room_command_throttle_load_replay.py` drives the
real classes used by `RoomCommandView` and `RoomLeaveView`:

- `RoomSubjectRateThrottle` with `throttle_scope="rooms_command"` (subject
  primary bucket, 120/min per subject);
- `RoomCommandIpRateThrottle` (`rooms_command_ip`, 1200/min shared by every
  subject behind the client IP).

The replay:

- is DB-free — an authenticated fake user gets the `user:<pk>` subject key, so
  only the throttle decision path is exercised;
- reads `rooms_command` and `rooms_command_ip` from
  `settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` and rejects any period
  other than `min` (no hard-coded rates);
- uses a fake `SimpleRateThrottle.timer` and keeps every event inside one
  60-second window, so counts are deterministic;
- schedules discrete, game-driven command events (`ready`, `start`,
  `reveal_ack`, `advance_clue`, `vote`) — not a polling loop;
- calls both throttle layers for every event, matching DRF
  `check_throttles`, which evaluates every configured throttle before raising;
- prints one bounded summary per profile with `profile`, `players`, `offered`,
  `allowed`, `subject_429`, `ip_429` and diagnostic p50/p95 decision time.
  The summary carries counts only; no client identity or secret.

Run with visible evidence:

```bash
python -m pytest tests/unit/test_room_command_throttle_load_replay.py -q -s
```

## 2. Profiles and measured counts

All profiles use one full room (`players=12`) and one shared client IP
(`203.0.113.10`, TEST-NET-3 documentation address).

| Profile | Semantics | Offered/min | Allowed | Subject 429 | IP 429 |
|---|---|---:|---:|---:|---:|
| `round_phase_events` | One realistic round: 12 × `ready`, host `start`, 12 × `reveal_ack`, 2 × 12 × `advance_clue`, 12 × `vote` | 61 | 61 | 0 | 0 |
| `ip_boundary_events` | 100 events/min/player | 1200 | 1200 | 0 | 0 |
| `subject_cap_envelope` | 120 events/min/player, i.e. every subject exactly at its cap | 1440 | 1200 | 0 | **240** |

These are the deterministic counts asserted by the replay (not estimates) for
the shipped settings. Because `1200/min` of IP capacity is shared by all 12
subjects:

- A realistic round and even the exact `1200/min` IP boundary fit with zero
  denials.
- At the per-player subject envelope (`12 × 120 = 1440/min`) the IP bucket
  allows 1200 and denies 240 (`240 / 1440 = 16.7%` of offered, or
  `20/min/player`). The subject layer never denies: each subject stays exactly
  at its own 120/min cap.

**Conclusion: the IP bucket binds before the 12 × 120/min subject caps.** In
this single-room/one-IP profile the maximum aggregate command rate the IP layer
sustains is 1200/min, i.e. an average of 100 commands/min/player. The last
20/min/player of every subject's configured allowance is unreachable in
aggregate before the shared IP cap denies. The crossover lies between the
`ip_boundary_events` (100/min/player, all allowed) and `subject_cap_envelope`
(120/min/player, 240 IP denials) profiles.

The replay counts logical throttle denials; it does not itself issue HTTP
requests. Actual HTTP 429 responses and `Retry-After` are covered by the
existing integration tests for room read, command-IP and leave-IP paths
(`tests/integration/test_live_rooms.py`). Command-subject HTTP 429 coverage is
a separate queued READY task; this report does not claim it was exercised in
this module.

## 3. Recommendation (not applied in this task)

| Scope | Shipped | Replay result | Recommendation |
|---|---:|---|---|
| `rooms_command_ip` | 1200/min | Binds at 120/min/player; 240/min denied while subject 429s stay 0 | Minimum **1440/min** to avoid shadowing one full room at its subject envelope; prefer **1800/min** (~25% headroom for reconnect/phase bursts). Alternatively keep 1200/min explicitly as an abuse bound, documenting 100 commands/min/player as the effective single-IP ceiling. Owner decision. |

Neither rate was changed in this task. `rooms_command` (subject 120/min) is
unchanged; `leave` shares the same command IP bucket and is therefore bounded
by the same analysis. The IP-secondary layer still returns a hard 429, not the
progressive challenge described in BA-PLAT §2.20; that policy decision remains
an owner item under R-074, unchanged here.

## 4. Identity and secrets

The replay asserts that neither its printed summary nor the bounded
`room.throttle.rejected` telemetry emits a raw IP, user id, session id, guest
id or secret:

- the telemetry event carries only `scope`, `layer`, `window` and
  `suppressed`; no `client_ip`/`ip`/`user_id`/`session_id`/`guest_id`/`ident`/
  `identity_hash`/`retry_after` field is present;
- the serialized event and the replay summary contain none of the TEST-NET
  client IP, `user:`/`anon:`/`nosubject:` subject-key prefixes, the seeded
  session/guest identifiers or the seeded user id;
- the request objects deliberately carry fake session and guest identifiers,
  so a leak would be detected.

## 5. Unchanged behaviour

- The subject layer still allows exactly its configured cap and denies the
  next request (covered by a dedicated unit test at `cap + 1`).
- Throttle decisions are the real classes' decisions; the replay adds no
  bypass, rate, permission, CSRF or CSP change.
- Fail-open policy is unchanged: with the throttle cache raising
  `RedisError`, both command throttles still return `True` (covered by a unit
  test in this module; the existing fail-open counter/event tests remain).

## 6. Files and verification

Changed:

- `tests/unit/test_room_command_throttle_load_replay.py` (new) — event-driven
  command replay, measured counts, identity/secrets and fail-open invariants.
- `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001_REPORT.md` (new).
- Task status entries in `docs/handoff/NOW.md`, `docs/status/BACKLOG.md`,
  `docs/status/PROJECT_STATUS.md` and `docs/tasks/TASK_HISTORY.md`.

Verification status: the model sandbox did not run pytest/ruff/mypy. The
orchestrator trusted sandbox ran on the committed candidate `fe50b6c`: full
pytest exit 0 (one pre-existing zip duplicate-name warning and one
pre-existing skip), `ruff check`/`ruff format --check` exit 0 (540 files),
`mypy` exit 0 (414 source files), `makemigrations --check --dry-run` exit 0
(“No changes detected”), and JS 47/47. QA PASS; independent reviewer ACCEPT
with no findings; independent security audit ACCEPT with four
minor/informational findings (logical-vs-HTTP 429 clarity, module-local
telemetry fixture isolation, one synthetic offset identity token, and the
pre-existing untracked file that must not be committed). Targeted
`tests/unit/test_room_command_throttle_load_replay.py`: 8 tests collected,
8 passed, exit 0 in the host venv. No schema or migration change.

## 7. Known limitations

- The replay is a deterministic throttle-decision simulation, not an
  HTTP/nginx/Redis/PostgreSQL load test. No target-environment latency,
  throughput or CGNAT traffic sample is produced here.
- The command profiles are synthetic event envelopes derived from the game's
  real command set and phase flow; they are not a capture of measured player
  command frequency during live games.
- One shared IP is modelled. Many players behind a NAT share the same
  `rooms_command_ip` bucket; separate IPs would each get their own bucket.
- Only one full room is modelled. Multiple full rooms behind one IP reach the
  same 1200/min command IP cap and would be shadowed sooner.
- No rate, policy, alert or dashboard change is included; the recommendation
  requires an owner decision before any limit is edited.
- The exactly-one-event assertion relies on the root autouse telemetry reset
  fixture in `tests/conftest.py`; running this module under a different
  conftest root would need a module-local reset. This is a test-isolation
  robustness note, not a product defect.

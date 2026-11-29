# ARCADE-ROOM-THROTTLE-OBSERVABILITY-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED — trusted sandbox checks and QA
passed, independent reviewer **accept** with two minor accuracy/limitation
findings, independent security review **ACCEPT** with no findings. Formally
not owner-accepted and not Production Ready. **Limits unchanged:**
`rooms_read_ip` (1800/min) and `rooms_command_ip` (1200/min) stay exactly as
shipped.

This task addresses the evidence requested by R-074: low-cardinality telemetry
for subject/IP room throttle rejections, `Retry-After` observability on 429,
and reproducible 1/2/3/4 full 12-player-room replay data behind one IP at the
shipped 1200 ms polling interval.

## 1. Telemetry

New module `apps/rooms/api/throttling.py` wraps every Live Room throttle:

- `RoomSubjectRateThrottle` — subject-primary bucket (the scope comes from the
  view: `rooms_create`, `rooms_join`, `rooms_read`, `rooms_command`).
- `RoomIpRateThrottle` — shared create/join IP bucket (`rooms_ip`).
- `RoomReadIpRateThrottle` — read IP bucket (`rooms_read_ip`).
- `RoomCommandIpRateThrottle` — command/leave IP bucket (`rooms_command_ip`).

Each denying throttle layer emits exactly one structured event through the
existing `apps.rooms` logger (a request denied by both layers yields two
events, one per layer):

```json
{
  "event": "room.throttle.rejected",
  "scope": "rooms_read_ip",
  "layer": "ip",
  "retry_after": 60
}
```

`scope` is a fixed rate-limit scope name, `layer` is `subject` or `ip`, and
`retry_after` is derived from `throttle.wait()` when the denial is observed.
DRF formats the response header separately; on a dual-layer denial the header
uses the maximum wait across layers, so the event and header can differ by at
most one second. The integration tests allow ±2 s.
`scope`/`layer`/`retry_after` were added to the `JsonFormatter` safe whitelist
(`apps/core/logging.py`).

**Client identity is omitted, not hashed.** No raw IP, user id, guest identity,
session id, cookie or room code is logged. Even a hash of a client identifier
would create a per-client series and is therefore not used; the surrounding
JSON log already carries `request_id` for correlation. A telemetry failure can
never change throttling: reading the wait value is guarded, and any failure
sets `retry_after` to `null`.

## 2. 429 and `Retry-After`

The room read (`GET /api/v1/rooms/<id>`), command
(`POST /api/v1/rooms/<id>/commands`) and leave
(`POST /api/v1/rooms/<id>/leave`) endpoints keep the existing DRF
`Throttled` path; `apps/core/exceptions.py` preserves headers, so a 429 returns
`Retry-After` with the structured `E_RATE_LIMIT` body.

Tests assert, for read, command and leave:

- `Retry-After` is present on the 429;
- exactly one `room.throttle.rejected` event is emitted;
- `scope`/`layer`/`retry_after` match the endpoint and header (tolerance
  ±2 s because the header is recomputed milliseconds after telemetry);
- no IP or client-identity field is present in the record.

The subject layer is covered separately with a pre-filled
`rooms_read` subject bucket.

No permission, CSRF, CSP, schema, rate or fail-open policy changed. Cache
outages still return `allow_request=True` for room traffic.

## 3. Reproducible 1/2/3/4-room replay

`tests/unit/test_room_throttle_load_replay.py` drives the real
`RoomSubjectRateThrottle` and `RoomReadIpRateThrottle` with a fake clock, one
shared IP (`203.0.113.10`), 12 players per room, 50 polls per player (60 s at
the shipped 1200 ms cadence) and a deterministic 0–940 ms start stagger. It is
DB-free and in-memory, so it does not require Docker/PostgreSQL.

The replay first reads `ROOM_POLL_MS` from the shipped cartridge
(`games-src/whos_undercover_live/js/live.js`) and asserts it is 1200. The read
IP limit is taken from the live setting, not hard-coded.

Run with visible evidence:

```bash
python -m pytest tests/unit/test_room_throttle_load_replay.py -q -s
```

Each scenario prints `requests`, `allowed`, `false_429`, `subject_429`,
`ip_429`, p50/p95 decision latency and wall-clock elapsed time. A **false 429**
is a legitimate poll rejected by the shared IP bucket while the subject bucket
allowed it (each player is at 50 reads/min, far below `rooms_read` 180/min).

Deterministic result for the shipped `rooms_read_ip = 1800/min`:

| Full rooms | Players | Requests/min | Allowed | False 429 | False 429 share | Subject 429 | IP 429 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 12 | 600 | 600 | 0 | 0% | 0 | 0 |
| 2 | 24 | 1200 | 1200 | 0 | 0% | 0 | 0 |
| 3 | 36 | 1800 | 1800 | 0 | 0% | 0 | 0 |
| 4 | 48 | 2400 | 1800 | 600 | 25% | 0 | 600 |

These counts are the actual asserted output of the replay test, reproducible
with the command above; they are not estimates. Interpretation: three full
rooms fit **exactly** at the cap with zero headroom; a fourth room loses 600 of
2400 polls (25%) to the IP layer. The subject layer never denies in this
profile.

### Timing evidence

- Shipped polling interval: `ROOM_POLL_MS = 1200` in the Live Room cartridge
  (guarded by the replay test), i.e. 50 reads/min/player, 600/min per full
  12-player room, 1200 ms schedule between polls.
- The replay records p50/p95 of the two-throttle decision path per poll and the
  wall-clock time for each complete 60 s schedule. Those numbers are
  hardware-dependent and are printed by the run instead of being frozen here.
- Real service-layer timing from the existing LR-3 baseline
  (`docs/foundation/LIVE_ROOM_LR3_LOAD_BASELINE.md`, same 1200 ms interval,
  WSL2 4 vCPU): 1 room × 12 players read p95 180–304 ms, p99 499–507 ms, 0
  errors, lock waiters 0–2.
- **Not measured here:** real HTTP/nginx/Redis multi-room latency for 2/3/4
  rooms. The model sandbox has no Docker socket/DB, so this report does not
  claim those numbers. A target-environment sample remains required before
  production (existing R-058/R-074 limitation).

## 4. Recommendation (not applied in this task)

| Scope | Shipped | Replay/arithmetic | Recommendation |
|---|---:|---|---|
| `rooms_read_ip` | 1800/min | 3 full rooms exactly; 4 rooms → 600 false 429/min | Minimum **2400/min** to support 4 full rooms without false 429; prefer **3000/min** (5 rooms at 600/min, ~25% over 2400) if 4 rooms plus reconnect bursts must be safe. Alternatively document 3 rooms as the supported maximum. Owner decision. |
| `rooms_command_ip` | 1200/min | Subject cap is 120/min/player; one full room can legitimately reach 12 × 120 = **1440/min**, so the IP bucket can bind before the subject buckets | Minimum **1440/min** to avoid shadowing subject limits for one full room; prefer **1800/min** (~25% headroom). Alternatively keep 1200/min explicitly as an abuse bound. Owner decision. |

Neither rate was changed. `rooms_ip` (create/join, 300/hour) is out of scope.
Note: BA-PLAT §2.20 (Rate limiting и NAT) describes the IP-secondary signal as
a higher threshold with a progressive challenge instead of a hard refusal;
the shipped room IP layer still returns a hard 429. That policy/architecture
decision is unchanged and remains an owner item under R-074, not part of this
observability task.

## 5. Files and checks

Changed:

- `apps/rooms/api/throttling.py` (new) — telemetry-aware room throttles.
- `apps/rooms/api/views.py` — use the new throttle classes; no rate/permission/
  CSRF change.
- `apps/core/logging.py` — whitelist `scope`, `layer`, `retry_after`.
- `tests/integration/test_live_rooms.py` — Retry-After + telemetry assertions
  for read IP, subject read, command IP and leave IP.
- `tests/integration/test_live_room_observability.py` — formatter whitelist.
- `tests/unit/test_room_throttle_load_replay.py` (new) — 1/2/3/4 replay.
- `tests/unit/test_room_throttle_telemetry.py` (new) — wait-guard/truncation
  guardrails so telemetry cannot raise out of `allow_request`.
- `docs/foundation/ARCADE-ROOM-THROTTLE-OBSERVABILITY-001_REPORT.md` (new) and
  status/risk registry updates.

Verification actually executed by the orchestrator's trusted sandbox (candidate
`504cd8b`): full `pytest -q` **exit 0** (0 failures/errors in the captured
result), `ruff check` + `ruff format --check` **exit 0** (538 files formatted),
`mypy` **exit 0** (414 source files), `makemigrations --check --dry-run`
**No changes detected**, JS tests **47/47 passed**. Independent QA reported
**pass**; independent reviewer verdict **accept** with two minor
documentation/limitation findings (retry rounding and replay ≠ HTTP load).
No schema/migration change.

## 6. Known limitations

- The replay is a deterministic throttle simulation, not an HTTP/Redis/nginx
  load test; no multi-room real-stack latency or CGNAT traffic sample exists.
- Command load is reasoned from the subject configuration; the task did not
  produce a user-driven command-frequency sample (commands are event-driven).
- Telemetry has no client identity by design, so two clients behind one NAT
  cannot be distinguished in the event; only aggregate scope/layer/wait is
  observable.
- Every denial emits an event; a client that deliberately floods already
  throttled requests increases log volume. Log-level sampling/alerting is
  deliberately out of scope here (the `ARCADE-THROTTLE-FAILOPEN-*` tasks cover
  separate cache-failure counter/alerting).
- No alert/dashboard/SLO is added; this task only emits the event.
- QA passed the trusted sandbox checks; independent reviewer accepted with the
  two minor findings above; independent security review **ACCEPT** with no
  findings (telemetry redaction, unchanged throttle/fail-open path, guarded
  wait read, Retry-After preservation and scope checked).
- Security review informational notes: the pre-existing client-supplied
  `X-Request-ID` correlation and the documented log-volume amplification are
  not new regressions in this task.
- Formal owner product acceptance remains open; no production readiness is
  claimed.

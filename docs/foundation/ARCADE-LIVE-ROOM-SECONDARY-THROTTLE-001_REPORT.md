# ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001 — implementation report

**Status: TECHNICALLY ACCEPTED FOR FURTHER DEVELOPMENT ONLY (owner
2026-11-29) / NOT PRODUCTION READY / FINAL OWNER ACCEPTANCE OPEN; R-074 and
R-075 remain open.**
**Date:** 2026-11-29. **Branch:** `feature/ARCADE-HOME-DISCOVERY-001`.
**Base:** `fc2397d` (owner acceptance of the card-experience stage).

## 1. Problem

R-059 (LR-3 security audit M1): room `read`, `command` and `leave` had only a
subject-primary throttle. A farm of guest identities behind one IP could
amplify load without a shared cap. R-057/audit-register also recorded a
pre-existing `ready` bool coercion: `bool(payload.get("ready", True))` turned a
JSON string `"false"` into `True`.

## 2. Implementation

- `apps/rooms/api/views.py`
  - `RoomReadIpThrottle` (`rooms_read_ip`) is added to `RoomDetailView`.
  - `RoomCommandIpThrottle` (`rooms_command_ip`) is added to `RoomCommandView`
    and `RoomLeaveView`.
  - Existing subject-primary throttles and create/join `rooms_ip` are
    unchanged; every operation still checks the subject bucket first.
- `config/settings/base.py`
  - `rooms_read_ip: 1800/min` (subject `rooms_read: 180/min`).
  - `rooms_command_ip: 1200/min` (subject `rooms_command: 120/min`).
  - Rationale: the shipped cartridge polls every 1200 ms, so a full 12-player
    room behind one NAT needs 600 reads/min; 1800/min leaves 3× headroom while
    bounding one IP to 30 req/s. Three full rooms reach the cap exactly; four
    would need 2400/min and receive false 429s (R-074). Commands are rarer;
    1200/min bounds a guest-identity farm without affecting a large NAT room.
    `leave` shares the command IP bucket.
- `apps/rooms/services/rooms.py`
  - `_command_ready` now requires a JSON boolean. Non-boolean values (`"false"`,
    `"true"`, `0`, `1`, `null`) return `E_INVALID_PAYLOAD` (400) and do not
    change readiness. `true`/`false` behave as before.

No schema, permission, CSRF, CSP or origin changes. IP keys use the existing
`_client_ip` helper (IPv6 aggregated to /64), and subject/IP buckets are
separate cache keys.

## 3. Verification

| Check | Result |
|---|---|
| New targeted tests | **5 passed**: read IP throttle + different IP, subject-primary still applies, command IP throttle + different IP, leave IP throttle, strict `ready` payload |
| Live-room integration set (`test_live_rooms`, races, idempotency, recovery, observability) | **62 passed** |
| Ruff check / format | clean; 17 files already formatted |
| Mypy | 413 source files, no issues |
| `makemigrations --check --dry-run` | no changes |
| Full fresh-DB Python gate | **1459 passed, 21 skipped, 0 failed, 0 errors, exit 0, 1102.88 s** (`--create-db`, JUnit; 1 pre-existing duplicate ZIP-name warning) |
| Final full fresh-DB gate after the two R-074/R-075 verification tests | **1462 tests: 1441 passed, 21 skipped, 0 failed, 0 errors, exit 0, 1656.27 s** (`--create-db`, JUnit; same pre-existing warning) |
| Isolated live-room browser E2E | **4 passed, 0 failed, 0 errors, 0 skipped, exit 0, 340.01 s** (JUnit; includes the 120-second host-loss test) |
| Independent code review | **ACCEPT**: C1–C6 met; gate 1459/0/0 and isolated E2E 4/0/0 on the same working tree |
| Independent security audit | **ACCEPT**: no blocker/major; per-client IP chain (`ClientIPMiddleware` + nginx XFF + trusted proxies), test isolation and strict `ready` facts confirmed |
| Additional R-074/R-075 verification (2026-11-29) | **2 passed**: 1799/1800 IP boundary and fail-open read+command when the throttle cache raises `RedisError`; prod nginx template `0` bytes; R-074 quantified at 3 full rooms per IP, 4+ false 429s. Full report: `ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001_R074_R075_VERIFICATION.md` |

## 4. Residuals and risks

- Bets remain owner product decision; not part of this package.
- Side-effecting GET `read_room` (presence/sweep) is a pre-existing design
  tradeoff; not changed.
- Per-phase timeout and 5-minute forfeit UX remain product decisions.
- IP-secondary rates are chosen from the known 1200 ms polling profile; one
  full 12-player room has 3× headroom, but 4+ full rooms behind one IP exceed
  1800/min. No staging/production/CGNAT load sample exists; R-074 remains open.
- `leave` shares the command IP bucket; a command burst can consume leave
  capacity. This is intentional (same write path) and bounded by the subject
  bucket first.
- Both throttle layers keep the existing fail-open policy: a Redis throttle
  outage does not take public room traffic down. This is consistent with the
  public-game availability policy but means the secondary cap is absent during
  a throttle-backend outage; fail-open read+command was confirmed by the
  verification test, and no new fail-open counter/alert was added (R-075).
- `ready` is now strictly boolean. The shipped cartridge sends
  `!snapshot.you.ready` (a boolean), so the supported client is unaffected; a
  non-SDK client that sent string `"true"`/`"false"` will receive 400 and must
  update. The error message is fixed and does not echo the raw value.
- IP keys depend on the existing `ClientIPMiddleware` trust boundary: nginx
  overwrites XFF in dev/e2e, staging appends it, and the middleware uses the
  last value only from configured trusted proxy networks. The production nginx
  template is an empty placeholder in this repository (pre-existing); production
  deployment must preserve this chain. No staging/production run is claimed.

## 5. Next step

Owner decision on the open items: R-074 max-rooms-per-NAT/rate policy and load
evidence, and R-075 production nginx XFF/real-IP chain plus fail-open alert.
Do not claim Production Ready, deploy, or enable the autonomy timer as part of
this task. Formal final owner acceptance remains open.

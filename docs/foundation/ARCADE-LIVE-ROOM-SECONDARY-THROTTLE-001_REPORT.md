# ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001 — implementation report

**Status: implementation and verification complete; independent code review
and security audit ACCEPT; product acceptance owner.**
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
  - Rationale: a 12-player room behind one NAT polling at about 1 read/s needs
    ~720/min; 1800/min leaves 2.5× headroom while bounding one IP to 30 req/s.
    Commands are rarer; 1200/min bounds a guest-identity farm without
    affecting a large NAT room. `leave` shares the command IP bucket.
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
| Isolated live-room browser E2E | **4 passed, 0 failed, 0 errors, 0 skipped, exit 0, 340.01 s** (JUnit; includes the 120-second host-loss test) |
| Independent code review | **ACCEPT**: C1–C6 met; gate 1459/0/0 and isolated E2E 4/0/0 on the same working tree |
| Independent security audit | **ACCEPT**: no blocker/major; per-client IP chain (`ClientIPMiddleware` + nginx XFF + trusted proxies), test isolation and strict `ready` facts confirmed |

## 4. Residuals and risks

- Bets remain owner product decision; not part of this package.
- Side-effecting GET `read_room` (presence/sweep) is a pre-existing design
  tradeoff; not changed.
- Per-phase timeout and 5-minute forfeit UX remain product decisions.
- IP-secondary rates are chosen from the known polling/command profile but
  were not load-tested on staging or a production-like target; R-074 records
  the tuning residual.
- `leave` shares the command IP bucket; a command burst can consume leave
  capacity. This is intentional (same write path) and bounded by the subject
  bucket first.
- Both throttle layers keep the existing fail-open policy: a Redis throttle
  outage does not take public room traffic down. This is consistent with the
  public-game availability policy but means the secondary cap is absent during
  a throttle-backend outage; no new fail-open counter/alert was added.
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

Independent code review and security audit; then product/operational
acceptance as appropriate. No production deployment or timer activation.

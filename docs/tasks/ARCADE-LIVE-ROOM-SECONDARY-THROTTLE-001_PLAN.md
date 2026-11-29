# ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001 — plan

**Status:** IMPLEMENTED / independent code review + security audit ACCEPT.
**Date:** 2026-11-29.
**Owner authority:** continuous development (OD-AUTONOMY-007), no
product-policy change required.

## Problem

R-059 (LR-3 security audit M1): room `read`, `command` and `leave` have a
subject-primary throttle but no IP-secondary bucket. A farm of guest identities
behind one IP can amplify load without hitting a shared cap. The project rule
is that IP must not be the only rate-limit key, but every public operation also
needs a bounded secondary IP layer.

Separately, `_command_ready` stores `bool(payload.get("ready", True))`; a JSON
string `"false"` becomes `True` (pre-existing bool coercion noted in
R-057/audit register).

## Scope

In scope:

1. Add IP-secondary throttle scopes/classes for room detail reads, commands and
   leave; keep the existing subject-primary buckets unchanged.
2. Add `rooms_read_ip` and `rooms_command_ip` rates; `leave` shares the command
   IP bucket. Create/join keep the existing shared `rooms_ip` bucket.
3. Reject non-boolean `ready` payloads with a structured 400 `E_INVALID_PAYLOAD`
   and do not change readiness.
4. Tests for IP isolation, subject isolation, different client IPs, structured
   429, and boolean `ready` handling.
5. Registries/risk/documentation and independent review/security.

Out of scope (documented residuals):

- Bets product decision (owner).
- Side-effecting GET `read_room` presence/sweep design (R-057).
- Per-phase timeout and forfeit UX (product policy).
- Create idempotency without a client request id.
- Staging/production load and soak (no staging infrastructure).

## Rates and rationale

| Scope | Rate | Primary subject rate | Rationale |
|---|---|---|---|
| `rooms_read_ip` | 1800/min | `rooms_read` 180/min | 12 players behind one NAT at ~1 read/s = 720/min; 1800/min keeps 2.5× headroom while bounding one IP to 30 req/s |
| `rooms_command_ip` | 1200/min | `rooms_command` 120/min | Commands are much rarer; 1200/min bounds a guest-identity farm without affecting a large NAT room |
| `rooms_ip` (existing) | 300/hour | create/join | Heavy create/join operations keep the existing shared IP cap |

The IP key uses `_client_ip` (IPv6 aggregated to /64). Subject and IP buckets
are separate cache keys, so a denied secondary bucket never consumes the
primary one.

## Files

- `apps/rooms/api/views.py` — two IP throttle classes; add to detail, command
  and leave views.
- `apps/rooms/services/rooms.py` — strict boolean `ready`.
- `config/settings/base.py` — two rates.
- `tests/integration/test_live_rooms.py` — new throttle/ready tests.
- `docs/` — plan, report, NOW, BACKLOG, PROJECT_STATUS, TASK_HISTORY,
  AUDIT_REGISTER, RISK_REGISTER.

No schema or migration changes. No permission/CSRF/CSP changes.

## Acceptance criteria

1. A pre-filled `throttle_rooms_read_ip:127.0.0.1` bucket makes a room detail
   read return 429 `E_RATE_LIMIT`; a different client IP still succeeds.
2. A pre-filled `throttle_rooms_command_ip:127.0.0.1` bucket makes a command
   return 429; a different IP still succeeds.
3. The same applies to `leave` (shared command IP bucket).
4. Subject-primary buckets continue to work and are independent of the IP
   keys.
5. `ready` with `"false"`, `"true"`, `0`, `1` or other non-boolean values
   returns structured 400 `E_INVALID_PAYLOAD` and leaves readiness unchanged;
   `true`/`false` set it correctly.
6. Existing live-room tests and the full suite stay green; no schema changes.

## Test matrix

- Unit/integration:
  - read IP throttle + different IP;
  - command IP throttle + different IP;
  - leave IP throttle;
  - subject bucket remains primary;
  - structured 429 shape;
  - ready payload booleans and non-booleans.
- Browser: targeted live-room E2E in the isolated `ba-e2e` stack if the final
  code changes affect request volume; otherwise full isolated suite is the
  regression gate.
- Quality: ruff, format, mypy, `makemigrations --check`, full fresh-DB gate.
- Independent code review and security audit.

## Stop conditions

- Any change requires schema, owner product policy, or protected SDK files:
  stop and report.
- Throttle layer cannot be added without weakening subject limits or CSRF:
  stop and report.
- Full gate or isolated E2E reveals an unrelated regression: isolate, do not
  mask.

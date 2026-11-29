# ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001 — R-074/R-075 verification

**Date:** 2026-11-29. **Base:** `fc2397d`; code/test head before this
verification: `6551280` + verification tests.
**Owner decision:** technical acceptance for further development only;
production release is not authorized; formal final acceptance remains open.
**Verdict:** R-074 and R-075 are **not closed**. The checks below quantify the
remaining behavior and state exactly what evidence is still missing.

## R-074 — IP-secondary rate headroom / CGNAT

### What was checked

1. Actual Live Room polling interval in the shipped cartridge:
   `games-src/whos_undercover_live/js/live.js:10` —
   `const ROOM_POLL_MS = 1200;` (one room read per 1.2 s per player).
2. Resulting per-player and per-room read rate:
   `60000 / 1200 = 50 reads/min` per player;
   `50 × 12 = 600 reads/min` for a 12-player room.
3. IP bucket boundary in `config/settings/base.py`:
   `rooms_read_ip = 1800/min`; `1800 / 600 = 3.0` full 12-player rooms per IP.
   A fourth room behind one NAT needs `4 × 600 = 2400/min`, which exceeds the
   bucket and produces 429 for legitimate players.
4. Exact throttle boundary test:
   `docker compose exec -T --user $(id -u):$(id -g) web python -m pytest
   tests/integration/test_live_rooms.py -q -k "1799 or fail_open" -v`
   → **2 passed**:
   - 1799 pre-filled IP timestamps → room read 200;
   - 1800 pre-filled IP timestamps → 429 `E_RATE_LIMIT`.
5. Subject-primary rate is `rooms_read = 180/min`, i.e. 3.6× one player's
   50/min; the IP bucket is the binding constraint for multi-room NATs.
6. Command bucket `rooms_command_ip = 1200/min` vs subject `120/min`; command
   frequency is user-driven, not polled; no command-frequency load sample was
   taken.

### Result

- The single-room 12-player case has 3× headroom and is not throttled by the
  IP bucket.
- **Three** simultaneous full rooms behind one IP are exactly at the cap;
  **four or more** produce false 429s. This is a quantified residual, not a
  closed risk.
- No staging/production/CGNAT traffic sample exists; the chosen rates remain a
  product/ops decision.

### Action still required for final acceptance

- Decide the supported maximum number of simultaneous 12-player rooms per
  client IP/NAT (or approve higher `rooms_read_ip`/`rooms_command_ip` rates).
- Add telemetry for 429/`Retry-After` and a load sample from the target
  infrastructure before production; do not close R-074 without that evidence.

## R-075 — fail-open policy and production proxy chain

### What was checked

1. Fail-open behavior with the throttle cache unavailable:
   `test_room_read_and_command_fail_open_when_throttle_cache_is_down` patches
   `ThrottleCacheMixin.cache` to raise `RedisError`; a room read and a command
   both return **200**. The existing `ResilientThrottleMixin` fail-open policy
   is confirmed for the new IP layers and remains unchanged.
2. Client IP trust chain:
   - `apps/core/middleware.py:18-49` `ClientIPMiddleware` rewrites
     `REMOTE_ADDR` from `X-Forwarded-For` only when the peer is in
     `BA_TRUSTED_PROXY_NETWORKS` (default loopback/RFC1918;
     `config/settings/base.py:235-241`) and uses the last comma value;
   - dev/e2e nginx: `X-Forwarded-For $remote_addr` (overwrite);
   - staging nginx: `$proxy_add_x_forwarded_for` (append), last-value rule
     selects the nginx-appended client address;
   - regression test
     `tests/integration/test_game_sessions.py::test_client_ip_middleware_trusts_only_proxy_networks`
     proves trusted-peer rewrite and untrusted ignore.
3. Production nginx template: `infra/nginx/prod.conf.j2` is **0 bytes** in this
   repository (pre-existing placeholder). Production XFF/real-IP behavior is
   therefore not implemented or verified here.

### Result

- Fail-open behavior is confirmed: during a throttle-cache outage both subject
  and IP caps disappear for public room traffic. This is the existing
  availability policy, not a new regression.
- Per-client IP keys are confirmed for dev/e2e/staging by code + config + test.
- **Production remains unverified**: the production nginx template is empty and
  no staging/production proxy chain or fail-open alerting exists.
- R-075 is **not closed**.

### Action still required for final acceptance

- Implement the production nginx template with the same XFF/real-IP/trusted
  proxy chain and verify it in staging-like infrastructure.
- Add a fail-open counter/alert (the existing `throttle.cache_failed` log is
  rate-limited and not an alert).
- Do not claim production readiness until those checks are performed.

## Commands used

```bash
grep -n "ROOM_POLL_MS" games-src/whos_undercover_live/js/live.js
docker compose exec -T --user $(id -u):$(id -g) web python -m pytest \
  tests/integration/test_live_rooms.py -q -k "1799 or fail_open" -v
wc -c infra/nginx/prod.conf.j2
grep -n "X-Forwarded-For" infra/nginx/dev.conf infra/nginx/e2e.conf \
  infra/nginx/staging.conf
systemctl --user show ba-autonomy-orchestrator.timer \
  -p LoadState -p ActiveState -p FragmentPath -p UnitFileState
```

Verification-test result on the final working tree: **2 passed, 30 deselected in
5.69 s** (`test_room_read_ip_throttle_allows_1799_and_denies_1800`,
`test_room_read_and_command_fail_open_when_throttle_cache_is_down`).

Final full fresh-DB gate on the same tree (JUnit
`.pytest_cache/r074_r075_gate.xml`): **1462 tests, 1441 passed, 21 skipped,
0 failed, 0 errors, exit 0, 1656.27 s**. The gate was started before the
last static installer-test assertions but after the two verification tests;
the installer and its unit test were re-run separately after the final edit
(13 passed; ruff clean). Product code did not change after the gate started.

## Conclusion

| Risk | Before | After verification | Status |
|---|---|---|---|
| R-074 | Rates not load-tested; possible CGNAT false 429 | Quantified: safe up to 3 full rooms per IP; 4+ exceed 1800/min; boundary test 1799/1800 passed | **Open — accepted for development, not production** |
| R-075 | Fail-open and prod proxy chain unverified | Fail-open confirmed for read+command; dev/e2e/staging IP chain confirmed; prod nginx template empty | **Open — production chain and alerting pending** |

No production-ready claim is made. Formal owner acceptance remains open.

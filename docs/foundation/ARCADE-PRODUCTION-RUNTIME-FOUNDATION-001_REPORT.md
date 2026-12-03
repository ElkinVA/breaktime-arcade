# ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001 — report

**Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
**Base:** `662e5134e0adfa189cf0b261b6521e4b0783a437`
(`feature/ARCADE-HOME-DISCOVERY-001`)
**Branch:** `infra/ARCADE-PRODUCTION-RUNTIME-001`
**Code HEAD:** `cd560f7370aac619b6c811155ea086c2ffa71105` (GATE-001 runtime
gate; implementation `b080ca0c7995c74e766445b47750ed3531175db1`, review
follow-ups `f3448f4a241597d8a6a4738bc6ec5459e3fea9f8`, spoof test
`fa3e9c2201131f4dcbd0fa7171722d7c1bf29593`); the docs-only HEAD is the PR #6
head recorded in the final handoff.
**Deployment:** none; no real production domain, TLS or server is available.
GitHub Actions `pull_request` CI is triggered for the Draft PR.

## 1. Implemented

| File | Purpose |
|---|---|
| `compose.prod.yml` | production overlay over the unmodified `compose.yml`; isolated project, env-file override, immutable image tag, digest-pinned nginx/postgres, nginx-only published ports, proxy/autotestnet isolation, production settings, single-migration contract |
| `infra/nginx/prod.conf.j2` | production Nginx template: TLS 1.2/1.3, HTTP→HTTPS, unknown Host rejection, portal/games split, static/media/runtime volumes, game CSP/frame-ancestors/cache/security headers, request-ID logs without query strings |
| `infra/scripts/render_prod_nginx.py` | explicit allowlist renderer; native Nginx `$variables` untouched; rejects unknown/missing placeholders and unsafe values |
| `.env.production.example` | required/optional production contract with empty secrets and explicit placeholders |
| `infra/scripts/production_lib.sh` | env data parsing, preflight, cert validation, nginx, release state, smoke helpers |
| `infra/scripts/release.sh` | strict preflight, immutable tag, compose/nginx checks, build, backup-secret init, one migration, collectstatic, up-wait, smoke, protected state only on success |
| `infra/scripts/rollback.sh` | explicit `--confirm`, previous successful immutable image, active profile-job refusal, backup-secret init, static manifest rebuild, app-only recreation, health, state rotation; no DB/volume/schema rollback |
| `infra/scripts/profile.sh` | immutable current-release tag, full backup contract, backup-secret init, selected profile only |
| `docs/runbook/rollback.md` | rollback boundaries, migration incompatibility, PR #4 separation |
| `docs/runbook/FULL_DEPLOYMENT_FROM_ZERO.md` | explicit dev/production separation only |
| `.gitignore` | production env exception, rendered config and release state exclusions |
| `tests/unit/test_production_runtime.py` | production contract and release/rollback tests |
| `tests/unit/test_zip_worker_compose.py` | Compose `!override` loader; existing isolation assertions preserved |

Key design decisions:

- `env_file: !override` on the five app services replaces the base dev
  `env_file`; the release wrapper always passes `--env-file .env.production`
  and exports the validated file values. Tests prove no dev sentinel reaches
  the rendered environment.
- `name: breaktime-arcade-prod` plus an explicit `-p breaktime-arcade-prod` in
  the wrappers isolates networks and volumes from dev.
- App image tag is `sha-<full Git SHA>`; `latest`/`dev` are refused. Nginx
  and PostgreSQL are digest-pinned.
- Nginx is on `edge` (Docker requires a non-internal network for published
  ports), the internal `proxy` network with the `web-proxy` alias, and
  `autotestnet`; it never joins the database/cache/internal network. The
  nginx upstream uses Docker DNS (`resolver 127.0.0.11`) and the upstream
  `resolve` parameter, so a release/rollback that recreates `web` with a new
  IP is re-resolved without restarting nginx; this was proven live by replacing
  the upstream container in a test network.
- `TRUSTED_PROXY_IPS` must equal `PROXY_SUBNET`; nginx overwrites
  `X-Forwarded-For` with `$remote_addr`. Only direct public nginx is
  supported; external LB/CDN client-IP handling is not claimed.
- Release preflight rejects dev/test domains, placeholder values, expired or
  self-signed certificates, mismatched certificate/key pairs and non-network
  proxy CIDRs before any container starts.
- Release state is a protected history (`tag|sha|timestamp`, 0600 in a 0700
  directory, default `/var/lib/breaktime-arcade/releases`), created only
  after all checks. A failed release leaves it unchanged.
- Rollback never removes volumes, never touches PostgreSQL/schema/data and
  never calls `pg_restore`, `migrate --fake` or `restore.sh`.

### 1a. Failed release recovery — ARCADE-PRODUCTION-RUNTIME-FOUNDATION-002

- A protected pending marker (`pending-release`, 0600 in the 0700 state
  directory) is written after build/infra/`check --deploy` and before the
  first migration attempt. It records candidate tag/SHA, last-known-good tag,
  start timestamp and phase (`pre_migrate`, `migrating`, `post_migrate`,
  `switching`, `post_services`, `committed`). Pending is never part of
  successful history.
- An unresolved pending blocks a new release before build; rollback selects
  the saved last-known-good tag instead of `history[1]`. The marker is cleared
  only after successful health checks. A failed rollback leaves pending and
  successful history unchanged.
- Success writes the successful history first, then marks pending `committed`
  and removes it. If interrupted, the next operation recognises the candidate
  in history by tag/SHA plus a later timestamp and clears the stale marker; it
  does not treat it as a failed release.
- No automatic application, schema or data rollback is performed after a
  failed migration/switch. The operator must assess migration compatibility
  and choose rollback or forward-fix. A first failed release without a
  last-known-good image fails recovery explicitly instead of guessing.
- Fake-Docker tests assert the actual `IMAGE_TAG` exported to the service
  recreation command, not only the state-file text.

### 1b. Stack integration remediation — ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-001

- `release.sh`, `rollback.sh` and `profile.sh` now validate the complete PR #4
  production backup contract before any build/mutation: forced encryption,
  upload, restore verification and `BA_BACKUP_CHECK_ENABLED=True`; non-empty
  credential-free `s3://bucket/prefix`; passphrase or a readable regular
  0600/non-symlink passphrase file; valid `BACKUP_KEY_ID`; HTTPS
  `S3_ENDPOINT`; optional static credential pair.
- `.env.production.example` now contains the full contract and no longer
  instructs `BA_BACKUP_CHECK_ENABLED=False`.
- `rollback.sh` fails closed before collectstatic/recreate/pending/history
  mutation if a `backup` or `restore-check` job is running; it never stops the
  job and never starts profile services.
- `infra/scripts/profile.sh` runs `backup`/`restore-check` with the immutable
  tag from protected successful history, never dev/latest/stale fallback.
- The PR #4/PR #6 integration drill was repeated from current refs; code and
  Compose merge cleanly, documentation-conflict files remain the three known
  registries. Incomplete backup env now fails `release.sh --check` before
  Docker; complete synthetic contract passes. See
  `/tmp/ba-integration-drill-003/REPORT.md` (final drill).

### 1c. Passphrase-file transport and real Compose job detection — ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-002

- File-mode passphrases are now transported as a Docker Compose secret:
  `BACKUP_PASSPHRASE_HOST_FILE` is the absolute host source (validated as a
  regular, non-symlink, readable file with mode <=0600 and 16..1025 bytes),
  while `BACKUP_PASSPHRASE_FILE=/run/backup-secret/backup_passphrase` is the
  fixed in-container path. Compose file secrets are 0444 and non-Swarm Compose
  ignores uid/gid/mode, while PR #4 deliberately rejects files wider than
  0600. A root-only one-shot `backup-secret-init` therefore copies the secret
  into a named volume as a 0600 file owned by app UID 10001. `release.sh`,
  `rollback.sh` and `profile.sh` run that init explicitly because they use
  `--no-deps`.
- The read-only volume is mounted only on `web`, `worker`, `beat`, `backup`
  and `restore-check`. `zip-worker`, `browser-autotest` and `nginx` receive no
  secret and no passphrase environment. `BACKUP_PASSPHRASE_HOST_FILE` is
  blanked in the container environment; the host path is used only for
  Compose interpolation.
- The committed `infra/backup-secrets/empty` default source keeps inline
  `BACKUP_PASSPHRASE` mode and `docker compose config` working when no file
  is configured. The host preflight accepts exactly one consistent mode and
  still rejects missing, symlinked, group/world-readable, empty, short and
  too-long files before any Docker build/up/migrate.
- `assert_no_active_profile_jobs` explicitly selects the `backup` and
  `restore-check` profiles for a read-only `compose ps --all`; it does not
  enable or start them. `rollback.sh` resolves the immutable target and
  exports `IMAGE_TAG` before this check, so real `${IMAGE_TAG:?}`
  interpolation cannot turn the guard into a false failure. The real-Compose
  test starts a profile `up` job, pauses it, and starts a one-off
  `compose run -d` job; all prove `rollback.sh --confirm` fails before
  collectstatic, image inspect, config, secret init, recreation, pending or
  history changes.
- `infra/scripts/cron/*.cron` now uses `profile.sh`, which holds the release
  lock; arbitrary `compose exec` jobs remain unsupported and are documented
  as R-081.
- A real merged-tree container run executed `backup-secret-init` and then
  `manage.py check` in the `web` container with the synthetic file-mode env;
  PR #4 read the mounted 0600 secret successfully. No production passphrase or
  credentials were used. Full drill evidence:
  `/tmp/ba-integration-drill-004/REPORT.md`.

## 1d. One-shot secret init vs normal `up --wait` — ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-003

- **Reproduced on Docker Compose 5.7.1 / Docker Engine 29.9.3 with the
  repository `compose.yml` + `compose.prod.yml` and synthetic production env.**
  Before the fix `prepare_backup_secret()` exited 0 and the normal
  `compose --profile beat up -d --wait --wait-timeout 300 --scale beat=1`
  created a second `backup-secret-init-1` container; it exited 0, but
  `up --wait` returned **1** with `container ...backup-secret-init-1 exited
  (0)` even though the long-running app/infra services became healthy.
- Fix: `backup-secret-init` now has its own profile
  `profiles: ["backup-secret-init"]`; `prepare_backup_secret()` runs
  `compose --profile backup-secret-init run --rm --no-deps backup-secret-init`.
  It is not part of the `beat` profile and is excluded from ordinary
  `compose --profile beat up` service selection.
- After the fix the normal startup selected no `backup-secret-init` service
  (no init container created/recreated; `prepare` one-off was removed by
  `--rm`). The synthetic dev image's unrelated `zip-worker` healthcheck made
  the exact all-services wait fail on a separate unhealthy service; with
  `--scale zip-worker=0` the same no-service-list `up --wait` returned **0**
  and the secret file inside the app container was `600 10001 10001 regular
  file`. The production image and owner infrastructure must supply the real
  zip-worker health result; this fix removes the init/`up --wait` conflict.
- Regression coverage uses the actual compose files for profile service
  selection, asserts the normal release `up` line contains no init, asserts
  `prepare` carries the explicit profile, and verifies file/inline mode,
  read-only mounts, exclusions and init ordering.

## 1e. Production runtime gate — ARCADE-PRODUCTION-RUNTIME-GATE-001

- **Start HEAD:** `1fd83ff43d405622458d9b1de9df5a64fc962405`.
- **Implementation commit:** `b080ca0c7995c74e766445b47750ed3531175db1`;
  review follow-ups `f3448f4a241597d8a6a4738bc6ec5459e3fea9f8` (encoded-prefix
  deny, HTTP redaction, cache-control, spoof tests) and
  `cd560f7370aac619b6c811155ea086c2ffa71105` (segment-bounded deny regex,
  legitimate asset proof).
- **Docs HEAD:** the PR #6 head recorded in the final handoff.
- `infra/nginx/prod.conf.j2` now defines `log_format ba_runtime` with a
  constant `"uri":"[redacted]"`, applies it to the whole game server (and the
  game/portal candidate/draft deny locations), and lowers `error_log` from
  `warn` to `error`.
- The game TLS server has an internal `location = /_runtime_gate` that proxies
  `http://django/internal/runtime-gate` with `X-Internal-Runtime-Gate: 1`,
  `X-Original-Host: $host`, `X-Original-URI: $request_uri` and
  `X-Request-ID: $request_id`; it is `internal` and `access_log off`.
- `/v/<hash>/...` now accepts exactly 64 lowercase hex characters, requires
  `auth_request /_runtime_gate`, and keeps `try_files` as the physical-file
  check. Short/uppercase hashes fall through to the game `location /` 404.
- Portal and game servers deny `/internal/...`, `/_runtime_gate`,
  `/candidate-runtime/...`, `/draft-runtime/...` and mixed-case or
  percent-encoded prefix variants; portal deny locations use the redacted
  format. The portal regex is segment-bounded
  (`/(candidate|draft)-runtime(?:/|$)`), so legitimate paths such as
  `/games/draft-runtime-battle/` or bundle files named
  `assets/draft-runtime.png` are not blocked; game host keeps only the
  explicit lowercase prefix denies and the redacted catch-all. HTTP 8080
  default/redirect servers also use the redacted format. The unknown TLS host
  server uses it too so a rejected URI cannot enter its access log. A path
  segment named exactly `candidate-runtime`/`draft-runtime` is reserved for
  the private namespace.
- `Cache-Control` is no longer emitted with `always` on `/v/`, so gate errors
  and 404s are not marked as year-long immutable responses.
- The contract matches PR #10's checked HEAD
  `3596fbf180ee3107ec1ad7bf1bd93f68e60207af` (`apps/core/runtime_gate.py`,
  `config/urls.py`, `infra/nginx/dev.conf`, `infra/nginx/e2e.conf`). No PR #10
  code was copied into PR #6.
- Live proof uses the real production nginx image/rendered template and a mock
  upstream implementing the endpoint contract (internal header, exact hash,
  raw-URI traversal rejection, 204/403/404/500). Observed: allowed runtime
  `200`; wrong hash `403`; gate 403 `403`; gate 404 was converted by nginx
  `auth_request` to `500` (fail-closed, no file); gate 500 `500`; short and
  uppercase hashes `404`; `..`, `%2e%2e`, `%2f`, `%5c` and backslash variants
  never returned a file; candidate/draft and internal paths `404`; unknown
  host returned no content; an unavailable upstream returned no HTTP/file.
  Access-log JSON lines contained `"uri":"[redacted]"`, no
  `SECRETTOKEN123`, no runtime hash and a non-empty request ID.
- **Dependency/limitation:** PR #6 does not contain the Django
  `/internal/runtime-gate` route or its `ALLOWED_HOSTS` game-domain entries
  (those are in PR #10). A real end-to-end Django check must be repeated after
  integration; the mock proves only the Nginx contract. `error_log` can still
  include a failing request line on some upstream errors; access logs are
  redacted, access to container stderr is trusted, and this remains R-083.
- **Evidence:** production runtime module **86 passed** on the host with Docker
  (real nginx image + rendered template + mock upstream); rendered production
  config `nginx -t` **success**; full fresh-DB suite **1563 passed, 21 skipped,
  exit 0** (1584 collected); ruff check/format, mypy 414, Django check,
  `makemigrations --check` and JS 47/47 passed. A per-asset auth subrequest
  adds a DB lookup; production latency/load is not measured here.

## 2. Verification evidence

| Check | Result |
|---|---|
| Targeted production tests (host, Docker) | **84 passed** (includes real Compose active-job, file-secret and profile-selection tests) |
| Production runtime gate module (GATE-001) | **86 passed** on host Docker: real rendered prod nginx + mock upstream matrix, redaction and spoof-resistance tests |
| Full fresh-DB pytest after GATE-001 | **1584 tests: 1563 passed, 21 skipped, 0 failed/errors, exit 0** |
| Targeted production tests (web container) | Docker-dependent tests skip there; the host-venv/Docker run above is the authoritative FIX-002 result |
| Existing ZIP compose tests | **13 passed** |
| `docker compose config` with fake production env | **success**; no dev `.env` sentinel; only nginx ports |
| `nginx -t` on rendered production config | **success** in pinned nginx image with test certificates |
| Live nginx re-resolution after replacing `web-proxy` | **success** (`backend-a` → `backend-b`, Docker DNS) |
| Cert/key pair mismatch rejection | **success** in release preflight |
| Actual release `--check` with real Docker/nginx and fake git | **success** |
| Fake release/rollback/smoke-failure/confirmation/state tests | **passed** |
| Pending recovery tests 1–12 | **passed**: failed C keeps last-known-good B; rollback after one success; pre-migration failure has no pending; migration phase; services phase; last-known-good vs history[1]; clear-after-health; failed rollback preserves pending; new release refuses pending; normal rollback unchanged; first failed release refuses recovery; interrupted success commit is reconciled |
| Fake Docker tag assertions | **passed**: recreation commands carry the exact `IMAGE_TAG` |
| Full fresh-DB pytest | **1550 tests: 1525 passed, 25 skipped, 0 failed/errors, exit 0 (1210.39 s)** |
| Ruff check/format | **pass** (`ruff check` apps/config/tests/devcontrol/autonomy/scripts/infra; 562 files formatted check) |
| mypy | **Success: no issues found in 414 source files** |
| Django check / `makemigrations --check` | **no issues; no changes detected** |
| JS check/test | **check:js pass; 47/47 tests passed** |
| `bash -n` release/rollback/lib | **pass** |
| `git diff --check`, secret scan | **pass**; scope scan shows no changes to `compose.yml`, `config/settings/prod.py`, `Dockerfile`, `infra/scripts/restore.sh`; secret-pattern hits 0 |
| Independent code/security reviews (001) | **code-reviewer ACCEPT; security-auditor ACCEPT** (2nd pass at `d446a71`; N1 stale-upstream fixed and live-tested; `040f5db` adds only a test assertion; minors documented) |
| Independent code/security reviews (002) | **code-reviewer ACCEPT; security-auditor ACCEPT** (no blockers/majors; M1 check-mode contract clarified, M2 stale same-tag test added; other minors documented) |
| PR #4 merged-tree production/ZIP tests | **84 + 13 passed (drill-004)** |
| PR #4 merged-tree backup/restore tests | **92 passed, 0 failed/errors/skipped (112.75 s)** |
| Full merged fresh-DB pytest | **1636 tests: 1616 passed, 20 skipped, 0 failed/errors, exit 0** (FIX-003 final run; web container, Docker-dependent tests host-run above) |
| Merged drill-004 production + ZIP tests | **84 + 13 passed** |
| Merged drill-004 backup/restore subset | **92 passed, 0 failed/errors/skipped** |
| Real merged container file-mode check | **`manage.py check` passed; secret file 0600 UID/GID 10001 regular file** |
| Independent reviews (integration fix) | **code-reviewer ACCEPT; security-auditor ACCEPT** (no blockers/majors; bootstrap deadlock resolved; passphrase floors added) |
| Independent reviews (FIX-002) | **code ACCEPT after B1/B2 remediation; security ACCEPT** (B1 one-off `--all`, B2 IMAGE_TAG-before-guard; minors M1-M4 addressed; R-081 residual) |
| Independent reviews (FIX-003) | **code ACCEPT; security ACCEPT** (minor test-pinning guidance addressed; synthetic dev-image zip-worker health documented as R-082) |
| GitHub CI / Draft PR | **PR #6 Draft; head updated by push; Actions `pull_request` run triggered.** `gh`/write token absent, so PR description/draft state cannot be edited via API; exact run status is in the task report |

The local release preflight was exercised only with fake git/state and real
Docker/nginx; no production deployment, DNS, public certificates, SMTP, S3 or
database was used.

## 3. Owner inputs still required

1. Real production portal domain.
2. Games wildcard domain.
3. TLS certificates and host paths; certificate hostnames/expiry/CA issuance.
4. Server IP and ingress/bind address.
5. Trusted proxy CIDRs and XFF policy for the chosen topology.
6. Production `.env.production` secrets.
7. SMTP provider and sending parameters.
8. S3/CDN details if that delivery/storage mode is selected.

Additional operational values: internal proxy subnet (network address, host
bits zero), HTTP/HTTPS ports, release Git ref, digest-pinned Python/Node base
images, uv version, legal Terms/Privacy published version labels.

## 4. Not verified / limitations

- No real production server, DNS, TLS, SMTP, S3/CDN, firewall or load balancer
  was available.
- No real deployment or production smoke test was executed.
- Only direct public nginx is supported for client-IP trust; adding an
  external LB/CDN requires owner topology and a future `real_ip` change.
- Rollback is application-only; data/schema rollback and backup/restore remain
  PR #4 scope. A previous image may be incompatible with migrations already
  applied by the newer release; see `docs/runbook/rollback.md`.
- Digest-pinned base images and dependencies require an owner update policy.
- The production `.env` is intentionally absent; only the example is tracked.
- Access logs exclude query strings, but Nginx `error_log` can include a
  failing request line on upstream errors. Applications must not put secrets
  in URLs; this residual Nginx behavior is documented, not hidden.
- Pre-existing `SECURE_PROXY_SSL_HEADER` trusts `X-Forwarded-Proto` from any
  direct web client. In production only nginx (proxy subnet) and the
  secretless `browser-autotest` container can reach web; a compromised
  autotest container could spoof the scheme but still faces ALLOWED_HOSTS,
  auth and CSRF. Fixing this is outside this task and documented as R-078.
- Profile `backup`/`restore-check` containers are not recreated by rollback;
  stop them or restart them on the previous image manually.
- In file mode the `backup-secret-init` one-shot must run before any
  `--no-deps` app or profile start; the wrappers do this. A direct
  `docker compose run --no-deps` that bypasses the wrappers will not have the
  0600 volume file and must fail closed rather than fall back to inline/empty.
  The host file remains operator-owned; Docker reads it as a secret and the
  init service copies it; the host file is never bind-mounted directly into
  the app.
- `infra/scripts/cron/*.cron` now invokes `profile.sh` for backup/restore-check;
  an arbitrary `docker compose exec web manage.py backup_run` bypasses the
  release lock and active-job detection and is unsupported. The guard is a
  point-in-time read-only `ps --all`; cron/profile jobs hold the release lock,
  but an out-of-band exec job can still race it (R-081).
- Nginx re-resolves `web-proxy` with a 30 s validity window. Immediately after
  a release/rollback recreates web, the first smoke request can still hit the
  old IP and fail closed with state unchanged; rerunning the operation after
  the window is safe. A future improvement is a bounded smoke retry or a
  shorter resolver validity.
- Base db/redis services have no log rotation (pre-existing); only app
  services and nginx are bounded here.
- Production private keys must be unencrypted/without a passphrase; nginx
  cannot prompt, and the preflight compares certificate/key public keys.
- Rollback rewrites the shared static volume before app services are
  recreated, so a brief mixed-asset window is possible; it is accepted for the
  emergency rollback path and does not touch data.

## 5. PR #4 integration conditions

- `compose.yml`, `config/settings/prod.py`, `Dockerfile` and
  `infra/scripts/restore.sh` were not modified.
- PR #4 restore/backup work must use the same production project/env contract
  and must not be invoked by application rollback.
- After a DB restore, release state should be treated as stale until schema
  and migrations are rechecked; rollback refuses only on missing/invalid
  state, so the operator must verify database compatibility manually.
- If an unavoidable dependency on a forbidden PR #4 file appears, stop and
  escalate for written approval instead of editing it.

**Not Production Ready.**

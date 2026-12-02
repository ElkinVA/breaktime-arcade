# ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001 — report

**Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
**Base:** `662e5134e0adfa189cf0b261b6521e4b0783a437`
(`feature/ARCADE-HOME-DISCOVERY-001`)
**Branch:** `infra/ARCADE-PRODUCTION-RUNTIME-001`
**Code HEAD:** `568bf80` (backup preflight, bootstrap and profile rollback
safety remediation; docs-only result commit follows).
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
| `infra/scripts/release.sh` | strict preflight, immutable tag, compose/nginx checks, build, one migration, collectstatic, up-wait, smoke, protected state only on success |
| `infra/scripts/rollback.sh` | explicit `--confirm`, previous successful immutable image, static manifest rebuild, app-only recreation, health, state rotation; no DB/volume/schema rollback |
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

## 2. Verification evidence

| Check | Result |
|---|---|
| Targeted production tests (host, Docker) | **62 passed** |
| Targeted production tests (web container) | **58 passed, 4 Docker-dependent skips** |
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
| PR #4 merged-tree production/ZIP tests | **75 passed** |
| PR #4 merged-tree backup/restore tests | **92 passed, 0 failed/errors/skipped (112.75 s)** |
| Full merged fresh-DB pytest | **1633 tests: 1608 passed, 25 skipped, 0 failed/errors, exit 0** |
| Independent reviews (integration fix) | **code-reviewer ACCEPT; security-auditor ACCEPT** (no blockers/majors; bootstrap deadlock resolved; passphrase floors added) |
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

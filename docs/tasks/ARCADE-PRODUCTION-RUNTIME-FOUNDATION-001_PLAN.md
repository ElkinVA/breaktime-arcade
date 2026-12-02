# ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001 — production compose, nginx, release/rollback

**Дата:** 2026-12-02
**Тип:** P0 / production launch blocker
**Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready
**Branch:** `infra/ARCADE-PRODUCTION-RUNTIME-001`
**Code HEAD:** `568bf80` (backup preflight/bootstrap/profile rollback
integration fix; docs-only result commit follows).
**Base:** `662e5134e0adfa189cf0b261b6521e4b0783a437` (`feature/ARCADE-HOME-DISCOVERY-001`)
**Related PRs:** none changed; a new Draft PR is required if GitHub auth permits.

## 0. Scope and hard constraints

Implement production runtime templates and operator scripts without a real
deployment and without inventing owner infrastructure. Do not modify
`main`, any existing PR branch/base, or the files owned by PR #4:
`compose.yml`, `config/settings/prod.py`, `Dockerfile`,
`infra/scripts/restore.sh`. Do not implement backup/restore, monitoring or
product logic. No merge/rebase/force/reset, no new PR if unauthenticated.

Empty on the base branch and in scope:
`compose.prod.yml`, `infra/nginx/prod.conf.j2`,
`infra/scripts/release.sh`, `infra/scripts/rollback.sh`,
`docs/runbook/rollback.md`.

Owner inputs remain unknown and must not be guessed: portal domain, games
wildcard domain, TLS certificates/paths, server IP/ingress, trusted proxy
CIDRs/XFF policy, production secrets, SMTP provider, S3/CDN if required.

## 1. Production compose overlay

`compose.prod.yml` is an overlay over the unmodified `compose.yml`:

- top-level `name: breaktime-arcade-prod` for a separate project, networks
  and named volumes; scripts also pass the same `-p`.
- `env_file: !override ["${PROD_ENV_FILE:-.env.production}"]` on `web`,
  `worker`, `beat`, `backup`, `restore-check`, replacing the base `[.env]`.
  The release scripts export `PROD_ENV_FILE` and pass
  `--env-file .env.production`; Compose merge is validated with
  `docker compose config` and the rendered environment is checked for a dev
  sentinel.
- `DJANGO_SETTINGS_MODULE=config.settings.prod`, `DEBUG=False`,
  `RUN_MIGRATIONS=0`, `RUN_COLLECTSTATIC=0` on long-running app services.
  One release step runs migrations and one runs collectstatic.
- `IMAGE_TAG` is required (`${IMAGE_TAG:?}`); release builds
  `ba/app:sha-<full Git SHA>` and exports it. No `latest` or `dev` fallback.
  App services and `zip-volume-init`/`browser-autotest` use that tag.
- Pin `nginx` and `postgres` by digest; keep the Redis/ZIP images already
  pinned in the base.
- Keep `zip-worker` on `zipnet` only, with its explicit secret-free
  environment; production adds only the required immutable image tag for
  `zip-worker`, not an env_file or environment change, so the existing
  compose isolation tests stay valid.
- `browser-autotest` stays secretless on `autotestnet`, with
  `BROWSER_AUTOTEST_INSECURE_TLS=false`.
- A dedicated internal `proxy` network (required `PROXY_SUBNET`) carries
  nginx↔web, with the `web-proxy` alias visible only there. Nginx is on
  `edge` (required for published ports), `proxy`, `autotestnet`; never
  `internal`. Its only published ports are
  `${PROD_BIND_IP:?}:${PROD_HTTP_PORT:-80}:8080` and
  `${PROD_BIND_IP:?}:${PROD_HTTPS_PORT:-443}:8443`. DB/Redis/web/worker/
  zip-worker/browser publish nothing.
- Preserve non-root users, `no-new-privileges`, `cap_drop`, read-only/tmpfs
  constraints for zip/browser, resource limits, logging and healthchecks.
  Override only the web healthcheck to send
  `X-Forwarded-Proto: https` because `prod.py` sets
  `SECURE_SSL_REDIRECT=True`; check both nginx listeners.
- Keep persistent volumes; no dev-only Mailpit (it is absent when only
  `compose.yml` + `compose.prod.yml` are used).
- Beat remains behind the `beat` profile; release starts it with
  `--profile beat` and `--scale beat=1` after a single migration.
- Proxy trust: `TRUSTED_PROXY_IPS` is owner-provided and must match the
  supported direct-nginx proxy subnet; nginx overwrites `X-Forwarded-For`
  with `$remote_addr`. Do not claim external LB/CDN support; that requires
  owner topology and a future nginx real-IP change.

## 2. Production Nginx template

`infra/nginx/prod.conf.j2` mirrors the dev/staging structural patterns but is
strictly production:

- non-root-compatible `pid /tmp/nginx.pid` and `/tmp` temp paths;
  `server_tokens off`; request-ID JSON logs using `$uri` (no query string).
- HTTP listener 8080: default server returns 444; explicit portal and games
  host servers return 308 to
  `https://$host:${PROD_HTTPS_PORT}$request_uri` (port variable allows a
  non-standard public port).
- HTTPS listener 8443: default server returns 444; portal server with TLS 1.2/
  1.3, nosniff/referrer/permissions headers (HSTS is emitted by prod.py and
  is not duplicated), static/media aliases from
  read-only volumes, upstream `http://django` (web-proxy:8000) with Docker
  DNS `resolver` + upstream `resolve` so a recreated web container is picked
  up without restarting nginx, overwritten `X-Forwarded-For`,
  `X-Forwarded-Proto https`, `X-Request-ID`, and a generic 503 for upstream
  errors.
- Games TLS server for the wildcard host: runtime root `/app/runtime`,
  `/v/<hash>/...` `try_files`, the existing game CSP with
  `frame-ancestors ${PORTAL_ORIGIN}`, cache/security headers, no
  X-Frame-Options, 404 elsewhere.
- Template placeholders are limited to an explicit allowlist:
  `PROD_DOMAIN`, `GAMES_DOMAIN_REGEX`, `PORTAL_ORIGIN`, `PROD_HTTPS_PORT`,
  `SSL_CERT`, `SSL_KEY`, `GAMES_SSL_CERT`, `GAMES_SSL_KEY`. A new
  `infra/scripts/render_prod_nginx.py` substitutes only `${TOKEN}` for that
  allowlist (the equivalent of `envsubst` with an explicit variable list),
  derives/escapes `GAMES_DOMAIN_REGEX`, leaves native `$host`, `$request_id`,
  `$remote_addr`, `$request_time` etc. untouched, and fails on missing or
  unresolved placeholders.
- `nginx -t` is run in the pinned nginx image on the rendered file with the
  operator certificate directory mounted read-only and `web` mapped to
  127.0.0.1 for config resolution.

## 3. Production environment contract

`.env.production.example`:

- explicit "template only / not production" warning; secrets empty; required
  values as `<...>` placeholders that the release preflight rejects;
- required sections: Django/settings, portal/games domains, portal origin,
  allowed hosts, CSRF origins, frame source, bind IP, HTTP/HTTPS ports,
  proxy subnet/trusted CIDRs, PostgreSQL/Redis URLs, SMTP, TLS host dir and
  container cert paths, legal gate versions (must not be `draft`), build
  pins (`UV_VERSION`, digest-pinned Python/Node images), `RELEASE_GIT_REF`;
- optional sections: Sentry, S3/CDN, HIBP, backup readiness flags and ZIP
  storage knobs, with comments on when they are required;
- `.gitignore` adds the `.env.production.example` exception,
  `.env.production`, rendered `infra/nginx/prod.conf`, and keeps release
  state outside Git (default `/var/lib/breaktime-arcade/releases`).

## 4. Release and rollback

`infra/scripts/release.sh` (plus a small shared `production_lib.sh` and the
renderer):

1. require `.env.production` (0600) and parse it as data, never source it;
2. validate required values, reject placeholders/dev/test/localhost domains,
   short/default secrets, `DEBUG` not false, `DJANGO_SETTINGS_MODULE` not
   prod, `draft` legal versions, non-digest base images, invalid CIDRs/ports/
   TLS paths;
3. require a clean Git worktree, non-feature `RELEASE_GIT_REF`, and
   `HEAD == RELEASE_GIT_REF^{commit}`;
4. export `IMAGE_TAG=sha-<full SHA>`;
5. render nginx with the allowlist renderer, verify no unresolved `${...}`,
   check cert files/hostnames/expiry/non-self-signed/key-pair match, run
   `nginx -t`;
6. run `docker compose ... config --quiet`;
7. build the production image;
8. start DB/Redis infrastructure, run exactly one `manage.py migrate`, one
   `collectstatic`, and `manage.py check --deploy`;
9. `--profile beat up -d --wait --scale beat=1`;
10. smoke checks: `/healthz`, `/readyz`, `/en/`, a static asset, HTTP→HTTPS
    redirect, unknown Host rejection, games host routing, all with
    `--resolve` and certificate validation;
11. only after all checks write an atomic protected release history entry
    (`tag|sha|timestamp`, newest first) under the state directory. A failure
    before that leaves the previous state untouched. `--check` runs only the
    preflight/cert/render/config/nginx checks.

`infra/scripts/rollback.sh`:

- requires `--confirm` before any action; otherwise exits nonzero;
- reads the protected history; requires at least a previous successful tag;
- requires `ba/app:<previous>` to exist locally and `IMAGE_TAG` to be a valid
  `sha-*` tag; refuses an invalid/missing state;
- runs compose with the previous `IMAGE_TAG`, rebuilds the static manifest
  with the previous image, and recreates only app services (web, worker,
  zip-worker, browser-autotest, one beat), not nginx/DB/Redis;
- waits for health and checks `/healthz` + the localized home page (not
  `/readyz`, whose backup-readiness gate belongs to PR #4 and must not block
  an application rollback); only then drops the current line from history
  (previous becomes current);
- never removes volumes, never runs `down -v`, `DROP DATABASE`, `pg_restore`,
  `migrate --fake`, schema rollback or automatic data rollback.

### Failed release recovery (ARCADE-PRODUCTION-RUNTIME-FOUNDATION-002)

The release flow additionally keeps a protected `pending-release` marker
(0600 in the 0700 state directory) recording candidate tag/SHA, saved
last-known-good tag, start timestamp and phase (`pre_migrate`, `migrating`,
`post_migrate`, `switching`, `post_services`, `committed`). It is written
after build/infra/`check --deploy` and before the first migration attempt;
preflight/build failures do not create it. Successful history is written only
after smoke, then pending is marked `committed` and removed. An interrupted
commit is reconciled by matching the candidate tag/SHA and timestamp in
history. Unresolved pending blocks a new release before build. Rollback with
pending targets the saved last-known-good tag (not `history[1]`), clears
pending only after health, and leaves successful history unchanged; failed
rollback leaves pending and history unchanged. No automatic DB/schema/data or
application rollback is performed after a failed migration/switch.

### Stack integration remediation (ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-001)

The release/rollback preflight now validates the PR #4 production backup
contract: forced encryption/upload/restore-verification and
`BA_BACKUP_CHECK_ENABLED=True`, non-empty credential-free s3 URI, passphrase or
regular 0600 non-symlink passphrase file, valid key ID, HTTPS S3 endpoint and
consistent optional static credentials. `.env.production.example` contains the
contract. Rollback fails closed before any mutation when `backup` or
`restore-check` is running, never stops it, and never starts profile services.
`infra/scripts/profile.sh` launches profile jobs with the current successful
immutable image tag from protected history. The PR #4 integration drill is
repeated in a temporary worktree; the three known documentation conflicts
remain (BACKLOG/PROJECT_STATUS/TASK_HISTORY) and are excluded from code tests.

`docs/runbook/rollback.md` documents the command, confirmation, state,
health checks, that application rollback is not data rollback, incompatibility
cases (new schema/columns/constraints, destructive or backfilled migrations,
old code with new data), forward-fix preference, and separation from PR #4
backup/restore.

## 5. Tests

`tests/unit/test_production_runtime.py` plus a small update to the existing
compose loader:

1. YAML parsing of compose files with `!override` support;
2. real `docker compose config` with fake test env (skip only when Docker is
   unavailable; CI/quality host runs it);
3. rendered environment never contains the dev `.env` sentinel and uses the
   production env file for all app services;
4. no published ports on DB/Redis/web/worker/zip/browser; nginx only
   HTTP/HTTPS; nginx off the internal DB network;
5. Nginx render with fake domains: no `${}` left, native `$variables`
   preserved, exact portal/games paths, default-host rejection, TLS/headers;
6. `nginx -t` in the pinned image on the rendered config with test
   certificates;
7. unknown Host/default server and portal/games separation assertions;
8. dev/test/localhost/placeholder domains and self-signed certs rejected by
   release preflight;
9. `bash -n` for release, rollback and the shared library;
10. release refuses missing env variables/placeholders;
11. rollback refuses without `--confirm`;
12. rollback/release scripts contain no destructive DB/volume commands;
13. smoke failure does not write a new successful tag and preserves the
    previous successful tag;
14. rollback uses only the registered previous tag, recreates app services,
    checks health, and updates state only on success;
15. release uses the immutable `sha-<full SHA>` tag, one migration step and
    no `latest`/`dev` release.
16. failed C after successful A/B keeps pending last-known-good B and leaves C
    out of successful history;
17. rollback after a single successful A and failed B targets A;
18. pre-migration failure creates no pending and no successful tag;
19. migration failure keeps phase `migrating` and performs no DB rollback;
20. failure after services keeps phase `post_services` and the candidate tag;
21. pending rollback uses last-known-good, not `history[1]`;
22. pending is cleared only after successful health;
23. failed pending rollback preserves pending and history;
24. a new release refuses an unresolved pending before build;
25. normal rollback without pending still uses the previous successful tag;
26. first failed release without last-known-good refuses automatic return;
27. interrupted successful-history/pending-clear is reconciled safely.

Tests use fake docker/git/curl executables and temporary state/env/cert
directories; no production DB or real deployment is touched. Docker-dependent
tests skip in the web test container when Docker is absent and are run on the
host/CI where Docker exists.

## 6. Documentation and QA

Update `docs/runbook/FULL_DEPLOYMENT_FROM_ZERO.md` only to distinguish dev from
production and point to the production templates (do not convert it into a
production runbook), `docs/handoff/NOW.md`,
`docs/status/PROJECT_STATUS.md`, `docs/status/BACKLOG.md`,
`docs/tasks/TASK_HISTORY.md`, add the task plan and
`docs/foundation/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_REPORT.md`.

QA: compose config, nginx render + `nginx -t`, targeted production tests,
full fresh-DB pytest, browser E2E only if the standard CI config is affected
(no dev compose changes are made), ruff check/format, mypy, Django check,
`makemigrations --check --dry-run`, JS check/test, `git diff --check`,
scope/secret scan, independent code/security review, and a Draft PR only if
GitHub auth exists; otherwise record the exact blocker and do not claim CI.

## 7. Acceptance criteria

- Production compose is valid, isolated from dev env/project/volumes, with
  only nginx public and the production settings/migration/static contract.
- Production nginx renders only allowlisted variables and passes `nginx -t`
  with test certs; unknown Hosts rejected and portal/games separated.
- Release performs strict preflight, immutable tag, single migration,
  collectstatic, start, health/smoke, and state update only on success.
- Failed releases leave an exact protected pending phase, never enter
  successful history, and are recovered only by explicit operator action.
- Rollback requires confirmation, uses only a saved successful immutable tag
  (or pending last-known-good), never touches volumes/DB/schema, and verifies
  health before clearing pending or changing history.
- Tests and documentation are complete; owner inputs and the lack of a real
  server/CI (when applicable) are explicit. **Not Production Ready.**

## 8. Risks and stop conditions

- Compose `!override` and env-file precedence must be proven with
  `docker compose config`, not assumed.
- Direct nginx proxy trust is the only supported topology; external LB/CDN
  and client-IP preservation require owner input and a future change.
- Release state/rollback is application-only; static assets and migrations
  may make an old image incompatible with current data.
- No real production deployment, DNS, certificates, SMTP, S3 or monitoring
  is exercised.
- Stop on any need to modify PR #4 files, base, existing PRs, or to weaken
  security controls; record unresolved owner inputs instead of inventing them.

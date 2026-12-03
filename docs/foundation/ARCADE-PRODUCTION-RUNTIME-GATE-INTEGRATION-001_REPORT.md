# ARCADE-PRODUCTION-RUNTIME-GATE-INTEGRATION-001 — report

**Date:** 2026-12-03
**Status:** TECHNICAL INTEGRATION VERIFIED — INDEPENDENT REVIEW PENDING;
**NOT PRODUCTION READY**. PR #6 + PR #10 integration only; Part B not
implemented.

## 1. Exact sources and integration

- PR #6: `infra/ARCADE-PRODUCTION-RUNTIME-001`,
  HEAD `2cb4dc32034d2d70488dce5653e96267bc27f3ab`
- PR #10: `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`,
  HEAD `3596fbf180ee3107ec1ad7bf1bd93f68e60207af`
- PR #9 / design: `docs/ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001`,
  HEAD `957dd92608b2c0214ea91d4dae4ef4ce56191bea`
- Merge-base: `662e5134e0adfa189cf0b261b6521e4b0783a437`
- Integration branch: `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`
- Local merge commit: `3c5b28c`
- Implementation commit: `62bccdbef76847bd8338b290bd4ef0252c1d2a23`
- Integration HEAD: `6bc7969bf16210df49d90e7180e00be909708c19`; this
  docs record commit is the pushed branch tip.
- Draft PR/CI creation: **BLOCKED** — this environment has SSH push only; no
  `gh`/GitHub write token is available. Existing PRs were not modified.
- Method: branch from exact PR #6 HEAD, `git merge --no-ff` exact PR #10 HEAD.
  No PR base/head, `main`, or historical branch was changed; no force-push,
  merge of PRs, or production deployment.

Conflicts: only `docs/handoff/NOW.md`, `docs/status/PROJECT_STATUS.md`,
`docs/status/BACKLOG.md`, `docs/risks/RISK_REGISTER.md`. Both sides were
preserved; no code conflict. Resulting branch contains:
`apps/core/runtime_gate.py`, `internal/runtime-gate` route, game-domain
`ALLOWED_HOSTS`, snapshot models/migrations, PR #6 production Nginx
`auth_request`, and Part A publication/snapshot logic.

## 2. Root cause of the earlier auth_request hang

The earlier lab omitted the Redis cache while running full production
middleware. `apps/i18n.middleware.LanguagePrefixMiddleware` calls
`get_active_language_codes_for_routing()`; with no cache it blocks the gate
request long enough that the Nginx auth subrequest appears to hang (client
499/000), while Gunicorn had already logged the gate request. This was an
incomplete integration environment, **not** an incompatibility between
`auth_request` and Gunicorn:

- Nginx mock upstream: works.
- Minimal WSGI 204 app: works.
- Gunicorn minimal WSGI app: works.
- Gunicorn Django without middleware or without `LanguagePrefixMiddleware`:
  works.
- Gunicorn Django with full production middleware and no Redis: hangs.
- Gunicorn Django with full production middleware and Redis cache: works.

The previous diagnostic `return`/`error_page` workaround was discarded; it
would bypass auth because `return` runs before `auth_request` access checks.

## 3. Additional integration fix

Production settings enable `SECURE_SSL_REDIRECT`. The gate subrequest therefore
needs `X-Forwarded-Proto: https`; without it Django returns 301 and
`auth_request` fails. The integration branch adds:

```
proxy_set_header X-Forwarded-Proto https;
```

to the `/_runtime_gate` proxy, with a contract assertion and mock-upstream
check. No authorization check was weakened.

## 4. Real end-to-end environment

- Nginx `1.29.8` unprivileged, rendered `infra/nginx/prod.conf.j2` from this
  branch (synthetic `portal.gate.test` / `gate.test`, temporary certificates).
- Gunicorn `27.0.1`, Django `5.2.19`, `config.settings.prod`.
- PostgreSQL `18` for the real DB; Redis `8` cache/throttle as required by
  production middleware.
- Real `Game`/`GameVersion`/`GameVersionCandidate` rows and runtime files under
  `/app/runtime/<host_label>/<hash>/`.

## 5. Real HTTP matrix (through Nginx → auth_request → Django → PostgreSQL)

| Scenario | Result |
|---|---|
| Current published version, correct hash | **200**, body `current-a` |
| Previous version hash | **403**, no runtime body |
| Candidate version hash (not current) | **403**, no runtime body |
| Hidden game | **403**, no runtime body |
| Wrong host label / other game hash | **403**, no runtime body |
| Unknown game host | **403**, no runtime body |
| Short hash | **404**, no runtime |
| Uppercase hash | **404**, no runtime |
| `..` traversal | **403**, no other runtime |
| `%2e%2e` / `%2E%2e` traversal | **403**, no other runtime |
| `%2f`, `%5c`, backslash traversal | **403**, no other runtime |
| Client-spoofed internal/original headers | **200 current runtime only**; no bypass |
| Direct `/_runtime_gate` (game and portal) | **404** |
| Direct `/internal/runtime-gate` (game and portal) | **404** |
| Candidate/draft public paths (game and portal, mixed case) | **404**, token absent from body |

The gate runs for every runtime request; `try_files` serves the physical file
only after a 204 gate response. Traversal is rejected on the raw
`X-Original-URI` before Nginx's normalized path can select another hash.

## 6. Logs and privacy

- Nginx access JSON uses `"uri":"[redacted]"`; no candidate token, no runtime
  hash, no query string; `request_id` is present.
- Gunicorn/Django logs contain no `SECRETTOKEN123`; request IDs are preserved.
- `error_log` remains `error`.
- Residual R-083: Nginx `error_log` may still contain a failing request line
  on some upstream errors; container stderr remains operator-restricted. This
  is documented, not hidden.

## 7. Migrations and checks

- Fresh PostgreSQL, full integrated migration chain: `manage.py migrate
  --noinput` **success**.
- `migrate --plan`: no planned operations.
- `makemigrations --check --dry-run`: `No changes detected`.
- `manage.py check` under `config.settings.prod`: no issues.

## 8. Tests

- Production runtime module: **86 passed** on host Docker, including rendered
  config, `nginx -t`, real nginx + mock upstream, spoof and traversal matrix.
- Full fresh-DB suite: **1667 passed, 21 skipped, exit 0** (1688 collected).
- `manage.py migrate --noinput`, `migrate --plan`, `makemigrations --check`,
  and production `manage.py check`: passed on the integration DB.
- Ruff check/format: `All checks passed!`, 577 files formatted.
- mypy: `Success: no issues found in 422 source files`.
- JS: 47/47, `check:js` pass.
- `nginx -t` on the rendered production config: success (also covered by the
  production runtime module).
- GitHub Actions on the final integration SHA: **PENDING**.

## 9. Residual risks / limitations

- **R-083 remains partially open:** real integration proof exists, but Nginx
  `error_log` can still include a failing request line and production
  deployment was not performed.
- Production uses the real owner domains/TLS/proxy/Redis/SMTP/S3 values; this
  integration used synthetic values. No production deployment.
- Redis is a hard dependency of production Django middleware; an unavailable
  cache makes the gate latency unacceptable even though it is fail-closed.
- Part B scheduled publishing remains unimplemented; PR #6/#9/#10 untouched.

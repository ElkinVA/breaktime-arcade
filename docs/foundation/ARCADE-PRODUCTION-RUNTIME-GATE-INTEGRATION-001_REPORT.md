# ARCADE-PRODUCTION-RUNTIME-GATE-INTEGRATION-001 — report

**Date:** 2026-12-04 (integration started 2026-12-03)
**Status:** TECHNICAL INTEGRATION VERIFIED — AUTOMATED E2E ADDED;
INDEPENDENT REVIEW PENDING; **NOT PRODUCTION READY**. PR #6 + PR #10
integration only; Part B not implemented.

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
- Integration HEAD at task start: `4afb67a40730fe0e4cb6509ca4671c67e08fb105`.
- Draft PR #11: `https://github.com/ElkinVA/breaktime-arcade/pull/11`,
  base `infra/ARCADE-PRODUCTION-RUNTIME-001`; opened as Draft and left
  open/unmerged. PR #6/#9/#10 were not modified by this task.
- Final implementation SHA and GitHub Actions evidence: section 10; the final
  PR-head Actions result is recorded on PR #11 and in the final acceptance
  message. Earlier CI run `47162502424` on start SHA `4afb67a`
  completed with all five jobs successful.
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
The final implementation instead:

- adds 1 s `SOCKET_CONNECT_TIMEOUT`/`SOCKET_TIMEOUT` to the default Redis cache
  so cache failure falls back to PostgreSQL quickly;
- excludes **only the exact** `/internal/runtime-gate` path from
  `LanguagePrefixMiddleware`, preserving all other middleware and all other
  internal paths;
- keeps PostgreSQL as the authorization source of truth.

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
| Redis paused (not responding) | **200 current**, latency < 3 s |
| Redis stopped (connection refused) | **200 current**, latency < 3 s |
| PostgreSQL stopped | **fail closed**, no current/old runtime body |

The gate runs for every runtime request; `try_files` serves the physical file
only after a 204 gate response. Traversal is rejected on the raw
`X-Original-URI` before Nginx's normalized path can select another hash.
Redis is not an authorization source: the exact gate route bypasses the
language registry, cache waits are bounded at 1 s, and PostgreSQL alone
authorizes the current runtime. With PostgreSQL unavailable the gate returns
a non-200 response and never serves a runtime.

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
- **Automated end-to-end test**: **1 passed, exit 0** on Docker host;
  `tests/e2e/test_production_runtime_gate_e2e.py` spins isolated PostgreSQL
  18, Redis 8, Gunicorn 27.0.1, Django 5.2.19 `settings.prod`, real Nginx
  1.29.8 and the rendered `prod.conf.j2`; it exercises the full HTTP matrix
  with status and body checks, Redis pause/stop, PostgreSQL stop, spoofed
  headers, private paths and log redaction. Run:
  `BA_E2E=1 uv run pytest tests/e2e/test_production_runtime_gate_e2e.py -m e2e`
  (or the existing `make e2e` in CI).
- Full fresh-DB suite: **1670 passed, 21 skipped, 0 failed/errors, exit 0**
  (1691 collected; the E2E module is skipped without `BA_E2E=1`).
- `manage.py migrate --noinput`, `migrate --plan` (`No planned migration
  operations`), `makemigrations --check` (`No changes detected`), and
  production `manage.py check` (`no issues`) passed on the integration DB.
- Ruff check/format: `All checks passed!`, 579 files formatted.
- mypy: `Success: no issues found in 422 source files`.
- JS: 47/47, `check:js` and `test:js` pass (JS files unchanged by this task).
- `nginx -t` on the rendered production config: success (also covered by the
  production runtime module).
- GitHub Actions run `47264025980` on head `2bbabc30314a01eb73788642c1d851d4bf9f70ff`:
  **quality, django-next, frontend, e2e and image all completed successfully**
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47264025980`).
  This docs-only follow-up records that result; the exact final PR head is
  shown on PR #11.

## 9. Residual risks / limitations

- **R-083 remains partially open:** real integration and automated E2E
  proof exists, but Nginx `error_log` can still include a failing request line
  and production deployment was not performed.
- Production uses the real owner domains/TLS/proxy/Redis/SMTP/S3 values; this
  integration used synthetic values. No production deployment.
- Redis is not on the runtime-gate authorization path: only the exact
  `/internal/runtime-gate` route bypasses the language registry, remaining
  middleware paths have bounded 1 s cache waits, and with Redis paused/stopped
  the gate still authorized the current runtime in under 3 s. General portal
  routes still depend on Redis as infrastructure, but can fall back to
  PostgreSQL rather than block indefinitely.
- Part B scheduled publishing remains unimplemented; PR #6/#9/#10 untouched.

## 10. Final SHA and CI

- Start SHA: `4afb67a40730fe0e4cb6509ca4671c67e08fb105`.
- Final implementation SHA: `bb926b1df03f33f71f8015ea6772f428358d82a1`
  (Redis timeout/middleware bypass/unit tests/automated E2E).
- Verified CI head: `2bbabc30314a01eb73788642c1d851d4bf9f70ff`; Actions run
  `47264025980` completed with quality, django-next, frontend, e2e and image
  all successful. This documentation addendum is the subsequent branch tip;
  the authoritative final PR head is shown on PR #11. No merge, force-push,
  retarget, deployment or `main` change was performed.
- Local regression on the implementation SHA: full fresh-DB **1670 passed,
  21 skipped, 0 failed/errors, exit 0**; automated E2E **1 passed, exit 0**;
  production runtime module **86 passed**; Ruff 579 files; mypy 422; JS 47/47;
  migration plan/check and production `manage.py check` clean.
- Earlier Actions run `47162502424` on start SHA `4afb67a` completed with all
  five jobs successful: quality, django-next, frontend, e2e, image.
- Final Actions result on the exact PR head is recorded in the final
  acceptance message and PR #11 checks; if it is not green, this status must
  not be read as accepted.

## 11. Snapshot taxonomy delete protection — 2026-12-04

**Status:** IMPLEMENTED — LOCAL TECHNICAL VERIFICATION COMPLETE AND GITHUB
ACTIONS GREEN; INDEPENDENT REVIEW AND OWNER ACCEPTANCE PENDING; **not
Production Ready**.

### Defect

The immutable snapshot relations to taxonomy were declared with
`on_delete=CASCADE`:

- `GameVersionGenre.genre`
- `GameVersionTag.tag`
- `GameVersionTranslation.language`

CRM POST deletion of a genre or tag checked only active `GameGenre`/`GameTag`
links. A genre/tag present only in an older published version or in an
unpublished candidate could therefore be deleted through the ORM collector,
cascading through the snapshot. The database foreign keys were already
`NO ACTION`, but that does not protect against Django's ORM cascade.

### Fix

- Changed the three snapshot foreign keys to `on_delete=PROTECT`; the
  existing protected `GameVersionCatalog.primary_genre` remains `PROTECT`.
- `delete_genre()` now refuses active games, `GameVersionGenre`,
  `GameVersionCatalog` primary-genre references and protected races.
- `delete_tag()` now refuses active games and `GameVersionTag` references,
  and catches `ProtectedError`.
- Both services audit only inside the transaction; a refusal/pre-check or a
  `ProtectedError` leaves no "deleted" audit record.
- No change to snapshot row deletion by version retention: deleting the
  version remains the only intentional cascade path.

### Migration

`catalog.0018_snapshot_taxonomy_delete_protection` is a state-only
`AlterField` migration. `sqlmigrate` reports `(no-op)` because the
PostgreSQL constraints already use `NO ACTION`; the fix is the ORM
`PROTECT` behavior. Reverse migration was applied and reapplied successfully
(`0017` → `0018`); no data migration or existing migration edit.

### Mandatory scenarios

- **A — historical tag:** v1 published with `reflex`; v2 published without
  it; CRM delete rejected, v1 `GameVersionTag` intact, no delete audit;
  rollback v1 restored the active tag.
- **B — historical additional genre:** v1 snapshot with an extra genre; v2
  published without it; CRM delete rejected, snapshot intact, no audit;
  rollback restored the active genre.
- **C — unpublished candidate:** candidate snapshot with a tag and an
  additional genre absent from the active card; both CRM deletes rejected,
  candidate and `effective_catalog_hash` unchanged, no audit.
- **D — language snapshot:** deleting a `Language` used by
  `GameVersionTranslation` raises `ProtectedError`; translation remains.
- **E — retention:** an expired never-published terminal candidate still
  deletes its version, all five snapshot tables, private runtime and assets.
- **F — regression:** existing taxonomy, snapshot immutability, draft
  isolation, publishing, rollback and retention suites are part of the full
  run below.

### Verification

- New regression module: **5 passed**.
- Related taxonomy/retention/draft-isolation/publish-gate/immutability
  subset: **94 passed**.
- Full fresh-DB suite: **1675 passed, 21 skipped, 0 failed/errors, exit 0**
  (1696 collected).
- Production runtime module: **86 passed**.
- `makemigrations --check --dry-run`: `No changes detected`.
- `migrate --plan`: `No planned migration operations`.
- Production `manage.py check`: no issues.
- Ruff: **All checks passed**, **580 files** formatted.
- mypy: **Success, 422 source files**.
- Implementation SHA: `849fdea74e19bb40796be18aed069c6f8987890d`.
- Docs/CI-record SHA: `74fed398d00144984af272508eb6c8fe5554126c`; GitHub Actions
  run `47273489907` completed with quality, django-next, frontend, e2e and
  image all successful.
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47273489907`).
- The docs/CI record commit and final PR head follow this implementation;
  CI evidence is recorded in the final acceptance message and PR #11.
- R-091 is mitigated in code/tests; independent review and owner acceptance
  remain outstanding.
- PR #11 description could not be edited from this environment: there is no
  `gh` binary or GitHub write token; the branch, checks and this report are
  the available evidence. Do not treat the stale description as current.

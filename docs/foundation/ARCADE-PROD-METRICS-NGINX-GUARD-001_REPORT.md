# ARCADE-PROD-METRICS-NGINX-GUARD-001 — report

**Status: IMPLEMENTED / LOCAL TECHNICAL VERIFICATION PASS; DRAFT PR/CI EXTERNALLY BLOCKED; AWAITING OWNER ACCEPTANCE; not Production Ready.**
**Source PR #6:** `infra/ARCADE-PRODUCTION-RUNTIME-001`
**Source SHA:** `1fd83ff43d405622458d9b1de9df5a64fc962405`
**Branch:** `fix/ARCADE-PROD-METRICS-NGINX-GUARD-001`
**Base for the stacked PR:** `infra/ARCADE-PRODUCTION-RUNTIME-001`
**Implementation commit:** `e5e67eb4840e032916768c7c136a8c147206cadb`
**Models:** implementation `deepseek-flash[1m]`; independent text-only reviews
`deepseek-v4-pro` (code-reviewer, security-auditor).
**Deployment:** none; no production domains, certificates, credentials or
monitoring destination were used.

## 1. Scope

This is a stacked fix on top of PR #6. The source branch and PR #6 were not
modified. The app-level metrics guard from PR #7
(`BA_METRICS_ENABLED`, `BA_METRICS_ALLOWED_CIDRS`, `REMOTE_ADDR`,
X-Forwarded-For/X-Real-IP/Forwarded rejection, middleware, recorder) is not
changed and is not part of this PR6-based branch.

Changed files:

| File | Purpose |
|---|---|
| `infra/nginx/prod.conf.j2` | public 404 for `/internal/metrics` and `/internal/metrics/...` on HTTP 8080 and HTTPS 8443 portal server blocks |
| `tests/unit/test_production_runtime.py` | renderer assertions and real Docker HTTP/HTTPS runtime proof |
| `docs/foundation/ARCADE-PROD-METRICS-NGINX-GUARD-001_REPORT.md` | this report |
| `docs/handoff/NOW.md`, `docs/status/PROJECT_STATUS.md`, `docs/status/BACKLOG.md`, `docs/tasks/TASK_HISTORY.md`, `docs/risks/RISK_REGISTER.md` | status/risk records |

`compose.prod.yml`, proxy/XFF trust, throttle behavior, the monitoring overlay
and PR #3/#4/#5/#6/#7 were not changed.

## 2. Behavior before and after

Before this fix, the production portal HTTP server redirected every request to
HTTPS, including `/internal/metrics`; the HTTPS portal server had no explicit
metrics location, so the request could fall through to `location /` and be
proxied to Django. The app-level guard from PR #7 would reject/disable the
route, but production Nginx did not itself block it.

After this fix:

- HTTP `8080`, `server_name ${PROD_DOMAIN}`:
  - `location = /internal/metrics { return 404; }`;
  - `location ^~ /internal/metrics/ { return 404; }`;
  - `location ~* ^/internal/metrics(?:/|%2f|$) { return 404; }` as a
    contractual fallback for a literal encoded slash and case variants;
  - every other URL still receives the same `308` HTTPS redirect via
    `location /`.
- HTTPS `8443`, `server_name ${PROD_DOMAIN}`:
  - the same exact/prefix/regex 404 rules, evaluated before `location /`;
  - ordinary portal traffic still proxies to `web-proxy:8000`.
- Unknown Host HTTP/TLS default servers still return `444`.
- Game host blocks remain static-only and never proxy to Django.
- No metrics request reaches the upstream web backend.

## 3. Verification

| Check | Result |
|---|---|
| Renderer from test values | pass; template renders with the allowlist |
| Explicit metrics blocks | exactly two exact, two `^~` prefix and two regex fallback blocks in the rendered config |
| `nginx -t` for rendered production config | pass; pinned Nginx image/digest |
| All existing production runtime tests | 85 passed |
| New real HTTP/HTTPS runtime proof | pass (details below) |
| Ruff / format | pass; 561 files formatted |
| mypy | pass; 414 source files |
| Django check | no issues |
| `makemigrations --check --dry-run` | no changes detected |
| Full fresh-DB suite | 1562 passed, 21 skipped, 0 failed, exit 0 (1583 collected); branch-alone suite, PR #4 merge not included |
| Draft PR / five-job CI | blocked: no `gh`/GitHub write token; CI triggers only on PR or `main` push |

Real Docker runtime proof (`test_live_nginx_blocks_metrics_on_both_portal_listeners`):

- synthetic portal/game domains and locally generated test certificates;
- real pinned `nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79...` frontend;
- a synthetic `web-proxy` backend records every upstream request;
- HTTP `/internal/metrics?probe=1` and `/internal/metrics/child` => `404`;
- HTTPS exact and subpath => `404`; encoded/dot/slash/case variants
  (`/internal/%6detrics`, `/internal/metrics%2Fchild`,
  `/internal/metrics%2fchild`, `/Internal/Metrics`, `//internal//metrics`,
  `/internal/./metrics`) => `404`;
- ordinary HTTP `/healthz` => `308` to
  `https://<portal>:<https-port>/healthz`;
- ordinary HTTPS `/healthz` => `200` with the backend body;
- unknown HTTP/HTTPS Host => `000`/`444`;
- game-host `/internal/metrics` => `404`;
- backend access log contains normal `/healthz` and no `/internal/metrics`.

## 4. Reviews

- Code review (`deepseek-v4-pro`, text-only): **ACCEPT** on frozen
  `e5e67eb4840e032916768c7c136a8c147206cadb`; exact/prefix/regex precedence,
  redirect preservation, per-listener runtime proof and no-upstream-request
  assertion verified. Residual note: `/internal%2Fmetrics` at the boundary is
  covered by the app-level PR #7 guard in all cases; optional owner hardening.
- Security review (`deepseek-v4-pro`, text-only): **ACCEPT**, no
  blocker/major findings; the recommended encoded/dot/slash regression probes
  were added to the live test. Encoded normalization cannot escape the guard;
  normalization that moves away from the metrics path cannot route to the
  Django metrics view.

## 5. Remaining limitations

- No Draft PR or GitHub CI run could be created in this environment because
  `gh` and a GitHub write token are absent; the workflow triggers only on
  pull requests or pushes to `main`. The branch is pushed for an owner-created
  stacked Draft PR. All five CI jobs remain unverified.
- No real production deployment, production domain, certificate, monitoring
  overlay or alert delivery was exercised.
- The fix is on a stacked branch based on PR #6 and is not merged into PR #6.
  PR #6 remains Draft/open and unchanged; R-084 tracks this residual.
- The app-level PR #7 guard is not part of this PR6-based branch; this Nginx
  guard is independent defense-in-depth.
- No owner acceptance is claimed.

**Not Production Ready.**

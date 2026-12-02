# ARCADE-THROTTLE-FAILOPEN-MONITORING-001 — report

**Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
**Base:** `662e5134e0adfa189cf0b261b6521e4b0783a437`
(`feature/ARCADE-HOME-DISCOVERY-001`)
**Branch:** `feat/ARCADE-THROTTLE-FAILOPEN-MONITORING-001`
**Implementation commit:** `823062e6467c9e957bd33944e54555230789680c`
**Models:** implementation `deepseek-flash[1m]`; independent text-only reviews
`deepseek-v4-pro` (code-reviewer, security-auditor).
**Deployment:** none; no Sentry/Alertmanager/webhook/email credentials or
owner notification destination were configured.

## 1. Implemented

| File | Purpose |
|---|---|
| `apps/core/metrics.py` | bounded Prometheus counter, multiprocess render, source-CIDR endpoint view |
| `apps/gameplay/api/throttling.py` | records the metric from the existing failure hook; no policy/limit changes |
| `config/urls.py`, `config/wsgi.py` | internal metrics route and multiprocess directory preparation |
| `config/settings/base.py` | early metrics middleware keeps the scrape path independent of DB/session/i18n |
| `gunicorn.conf.py` | master-only multiprocess directory cleanup; worker restart retains cumulative files |
| `compose.monitoring.yml` | optional monitoring overlay; internal network; no public Prometheus ports |
| `infra/monitoring/prometheus.yml`, `alerts.yml`, `alerts.test.yml` | scrape config and temporary technical alert rules/tests |
| `infra/nginx/dev.conf`, `infra/nginx/e2e.conf`, `infra/nginx/staging.conf.j2` | explicit public 404 for `/internal/metrics` |
| `pyproject.toml`, `uv.lock` | pinned `prometheus-client` dependency |
| `tests/unit/test_throttle_metrics.py` | metric, label, endpoint, Gunicorn multiprocess and Prometheus tests |

Architecture:

- `ResilientThrottleMixin` keeps its existing fail-open/fail-closed rules,
  process-local counter, logging and limits. `_record_throttle_failure` also
  calls the best-effort Prometheus recorder; recorder exceptions are swallowed
  and cannot change the throttle decision or response.
- Labels are only `scope`, normalized `exception_type`
  (`RedisError`/`OSError`/`other`) and `fail_closed` (`true`/`false`).
  Invalid scopes become `unknown`; exception text and request identities are
  never labels.
- Gunicorn workers share `PROMETHEUS_MULTIPROC_DIR` when the optional overlay
  is active. The Gunicorn master clears the directory on a full start; worker
  restart files are deliberately retained so the aggregate is cumulative for
  the container lifetime. A full container restart produces a new counter
  series, which Prometheus treats as a reset.
- `/internal/metrics` is disabled by default (404). It is enabled only by
  `BA_METRICS_ENABLED=1`, accepts only `REMOTE_ADDR` in
  `BA_METRICS_ALLOWED_CIDRS`, rejects X-Forwarded-For/X-Real-IP/Forwarded
  headers, and returns 503 if metrics rendering is unavailable. It serves
  only GET/HEAD. Nginx returns 404 on its public path.
- The optional monitoring overlay attaches only `web` and Prometheus to an
  internal network. Prometheus has no published ports/UI; ZIP worker,
  browser-autotest and nginx receive no monitoring network/secret.
- Alert rules use temporary zero-tolerance technical thresholds, explicitly
  marked `slo_status=temporary`. **Prometheus firing does not mean owner
  notification delivery**; Alertmanager/Sentry/on-call/SLO remain owner-blocked.

## 2. Verification

| Check | Result |
|---|---|
| Existing throttle fail-open/fail-closed tests | pass |
| New metric/endpoint/multiprocess tests | 25 passed combined host run (12 new + 13 existing) |
| Real Gunicorn 2-worker aggregation + worker SIGTERM restart | pass; cumulative count 12, no reset/double count |
| Prometheus `promtool check config` | pass |
| Prometheus `promtool test rules` firing scenarios | pass |
| Effective monitoring Compose merge | web networks `internal,edge,autotestnet,monitoring`; Prometheus no ports; monitoring `internal: true` |
| Nginx public metrics path | explicit 404 in dev/e2e/staging configs; production template residual |
| XFF/source-CIDR test | Client full-chain XFF spoof remains 403; direct allowed CIDR 200 |
| Real Docker monitoring network + Prometheus | one-off web on `172.31.254.0/28` returned 200 and the metric body after an increment; empty XFF, Forwarded and POST rejected; Prometheus target `up` and query returned the `proof_scope` metric; public nginx 404 |
| Ruff / format / mypy | pass; 562 files formatted; 415 mypy files |
| Django check / makemigrations | no issues; no changes detected |
| Independent code review | **ACCEPT** — full-restart cleanup test added; method/X-Real-IP/Forwarded checks added; `DJANGO_ALLOWED_HOSTS`/Host behavior documented; base/overlay Compose merge manually checked; one-off real network/Prometheus scrape passed; production template residual |
| Independent security review | **ACCEPT with reservations** — F1 XFF/source boundary fixed, F2 staging nginx 404 added, F4 Prometheus limits/retention added; minor method/Forwarded/README findings fixed; F3 production nginx template residual; one-off real network/Prometheus scrape passed, full overlay deployment remains |
| Full fresh-DB suite | 1498 passed, 12 skipped, exit 0 (1510 collected), web container `--create-db`; Docker-dependent promtool test skipped there and run separately on the host |

## 3. Owner-blocked

- Alertmanager/Sentry/webhook/email destination, on-call rotation, escalation,
  notification credentials and approved SLO thresholds.
- Production/staging deployment of the optional monitoring overlay; PR #6
  production runtime and `compose.prod.yml` were not modified.
- Real production Redis outage drill and dashboard policy.

## 4. Limitations

- No external notification delivery is implemented or claimed.
- Monitoring is an optional overlay on the feature baseline, not integrated
  into PR #6 or normal `make up`.
- The metrics endpoint relies on Docker network isolation plus source-CIDR
  allowlisting; it has no bearer-token layer (no monitoring secret was added).
  The early `MetricsMiddleware` runs before the pre-existing ClientIP XFF
  rewrite, and the view additionally rejects XFF/X-Real-IP/Forwarded headers
  (including empty values), so a spoofed forwarding header cannot satisfy the
  CIDR. The path is served before Django Host validation, so
  `DJANGO_ALLOWED_HOSTS` does not gate this scrape; generated dev/staging envs
  and the PR #4 production template still include `web`, and a custom env
  should be checked. Do not rely on the short-circuit if middleware order
  changes.
- `infra/nginx/prod.conf.j2` is empty on this feature baseline; the future
  production template must include the same public 404. The app-level
  source-CIDR check remains fail-closed meanwhile.
- Full container/Gunicorn restart resets the counter series by design; worker
  restarts are cumulative. Prometheus alert rates must account for counter
  resets. A one-off real network/Prometheus scrape passed; the full
  `compose.monitoring.yml` overlay has not been deployed end-to-end and remains
  a deployment check. The overlay is not integrated into PR #6 or normal
  `make up`.
- Temporary alert thresholds are not owner-approved SLOs.

**Not Production Ready.**

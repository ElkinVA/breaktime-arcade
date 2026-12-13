# Throttle monitoring (technical foundation)

This directory contains the optional Prometheus configuration and alert rules
for `ba_throttle_cache_failures_total`. External notification delivery,
Alertmanager, on-call, Sentry and SLO approval are intentionally **not**
configured here; a firing rule in Prometheus is only a local technical signal.

The metric labels are bounded to `scope`, `exception_type` and `fail_closed`.
No IP, user, guest, session, request or URL data is used.

## Run locally

```bash
docker compose -f compose.yml -f compose.monitoring.yml up -d
```

Prometheus has no published ports and is attached only to the internal
`monitoring` network. The web service accepts `/internal/metrics` only from
`MONITORING_SUBNET`; public nginx explicitly returns 404 for that path.
`PROMETHEUS_MULTIPROC_DIR` is shared by all Gunicorn workers and cleared only
by a full Gunicorn master start; worker restarts retain cumulative files.

The metrics path is served by `MetricsMiddleware` before Django's normal
middleware, so `DJANGO_ALLOWED_HOSTS` does not gate this scrape. Keep `web` in
the applied allowlist anyway: generated dev/staging envs and the PR #4
production template include it for normal Django paths, and the short-circuit
must not be relied on if middleware order changes. An existing custom env
must be checked before enabling the overlay.

## Validation

```bash
docker run --rm --entrypoint promtool \
  -v "$PWD/infra/monitoring:/etc/prometheus:ro" \
  prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996 \
  check config /etc/prometheus/prometheus.yml
docker run --rm --entrypoint promtool \
  -v "$PWD/infra/monitoring:/etc/prometheus:ro" \
  prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996 \
  test rules /etc/prometheus/alerts.test.yml
```

The thresholds are temporary technical defaults, not owner-approved SLOs.
`MONITORING_SUBNET` (default `172.30.254.0/28`) must not collide with an
existing Docker bridge or host route; a collision fails Compose loudly, so
override it explicitly on hosts with many networks.

# Internal Prometheus monitoring

The optional overlay collects two sets of metrics from Gunicorn.

- Every 15 seconds, `/internal/metrics` exports throttle failures, Django
  responses by status class, request time and ZIP preflight, import, static test and
  browser test durations by outcome. The timings cover web calls only.
  Health probes, metric scrapes and streamed response bodies are excluded
  from request timings. Labels contain no request URLs or user identifiers.
- Every minute, `/internal/metrics?operations=1` checks readiness dependencies,
  Redis queue depths, scheduled publication, quarantined results and storage
  visible to web. When backup checks are enabled and the database is available,
  the operational scrape also reads the newest terminal full backup by start
  time. `ba_backup_last_attempt_failed` is 1 for failure and 0 for success.
  A running retry or a restore check does not clear a failure. With no terminal
  full run the series is absent. Readiness still checks usable copies separately.
  Database connections cover the current database. Pool figures sample only
  the Gunicorn worker handling the scrape when pooling is enabled. Cache hit
  ratio covers the cache Redis instance since its last statistics reset.
  Memory usage and finite limits refer to the web container cgroup.
  A failed probe reports `ba_probe_success=0`. Missing measurements must
  never be interpreted as healthy zero values.

Prometheus evaluates alerts locally. External delivery, Alertmanager, on-call,
Sentry, public uptime and TLS certificate checks remain separate launch work.

## Run locally

```bash
docker compose -f compose.yml -f compose.monitoring.yml --profile beat up -d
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

## Triage

1. Check both `up` series first. If either is zero, check the target error,
   web logs, shared subnet and metrics allowlist before interpreting other data.
2. For a failed dependency, inspect the named probe and readiness checks.
   Queue depths count waiting tasks across Redis priority buckets. They
   exclude tasks already reserved by workers.
3. A silent scheduler means the default worker has not recorded a recent
   completed publication tick in the shared cache. Check Beat, the worker,
   broker and cache. A successful tick can have zero games due. For overdue
   releases, failures or expired leases, inspect the CRM audit before retrying.
4. For storage alerts, check the named mount and underlying disk. These probes
   cannot measure unrelated host volumes. For a quarantine spike, review
   non-test results created in the last 15 minutes in CRM.
5. Confirm the relevant series recovered and the alert cleared. The failure
   count for publications includes failed and expired releases for one hour.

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

## Failed full backups

`BreaktimeBackupFailed` fires on the first evaluation after a failed full
attempt is observed, even if the preceding copy is fresh enough for readiness.
Check the backup journal, free disk space and configured remote destination.
Do not delete the last usable copy. Retry after resolving the cause and
verify the new object and restore status. A missing sample, scrape failure
or alert resolution alone cannot establish that recovery succeeded.
Inspect the `backup_attempt` probe and confirm the gauge returned to zero.
No storage credentials, object keys or exception text are exported.

## Rehearse email delivery locally

Run `bash infra/monitoring/drill/run.sh` with Docker Compose and Python 3.
CI also runs this check in the image job. The script starts an isolated
Compose project with no host ports on an internal network. The drill runs
`promtool test rules` and serves synthetic publication and backup failures,
then explicitly resets both values to zero. The remote readiness probe stays
healthy. Prometheus evaluates the actual `BreaktimePublicationFailed` and
`BreaktimeBackupFailed` rules at a shorter interval. Alertmanager groups by
alert name. The check requires a firing email for each alert before clearing
the failures and a resolved email for each afterwards. It checks the recipient
in a fresh Mailpit instance and removes the temporary project and volumes.

The fixture uses a local capture mailbox and a reserved invalid address.
Keep the drill configuration separate from the monitoring overlay. Before
launch, verify delivery and recovery through the selected external channel
with the designated operator. This drill covers neither production SMTP
authentication and TLS nor receipt by a person.

# ARCADE-LIVE-BEAT-VERIFY-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED (technical verification; no
schedule, cadence, product or production change). **Scope:** prove that the
dev-lite stack starts Beat, loads the full schedule, and actually executes the
three 5-minute tasks. No rate, schema, permission, secret or production
configuration change.

## 1. Premise correction

The earlier task attempts were blocked on `Makefile`/`compose.dev-lite.yml`
because the task assumed the dev-lite `manual` profile prevented `make up`
from starting Beat. Live verification showed the opposite: compose merges the
base Beat profile (`beat`) with the dev-lite profile (`manual`), and
`docker compose ... --profile beat config` exposes both. `make up` started
the Beat container. No Makefile or compose profile change was needed.

What was actually broken was the worker healthcheck: a 5-second
`celery inspect ping` deadline was too short; `-t 10` succeeded. That fix is
recorded separately in `compose.yml` (`8fefa24`).

## 2. Observed state

- `make up` completed; `docker compose ps` showed `web`, `worker`, `beat`,
  database, Redis instances, nginx, mailpit and zip-worker present.
- `beat` and `worker` reached `healthy`.
- Beat scheduler loaded `PersistentScheduler` and the full schedule; the
  schedule contains 15 entries including the hourly/daily jobs and:
  - `gameplay-expire-stale-sessions` every 300 s;
  - `pipeline-reap-stale-zip-jobs` every 300 s;
  - `rooms-expire` every 300 s.
- `/readyz` returned ready: db/cache/broker/i18n/backup all `ok` (the
  backup task below repaired the previously stale dev backup state).
- `./verify_stack.sh` passed all required healthy/HTTPS checks.

## 3. Actual execution evidence (worker logs)

At the first Beat tick after startup:

- `crm.backup_status_alert` received at 15:48:27 UTC; it correctly reported
  the previous backup age (83.4 h) as an error in the log;
- `crm.backup_full` received at 15:48:28 UTC and completed **success** at
  15:48:31 UTC (`size=628927`);
- `apps.pipeline.tasks.reap_stale_zip_jobs`,
  `apps.gameplay.tasks.expire_stale_sessions`, retention, cleanup and
  ratings tasks were received at 15:48:31 UTC.

At the next 5-minute tick (15:53:26-28 UTC):

- `apps.rooms.tasks.expire_rooms` received at 15:53:26 UTC and completed at
  15:53:27 UTC: `room.expire_task`, `outcome=completed`, `duration_ms=586`,
  `expired_count=40`, `cleaned_count=54`;
- `apps.pipeline.tasks.reap_stale_zip_jobs` and
  `apps.gameplay.tasks.expire_stale_sessions` were received again at
  15:53:28 UTC.

No `celery.task.failure`, `celery.task.retry`, traceback or schedule error
appeared in the observed window. Task success is evidenced by the room task's
own completed event, the successful backup result, and the absence of failure
signals; the structured observability channel intentionally logs received,
failure and retry events, not a separate success event.

## 4. Verification

- `docker compose -f compose.yml -f compose.dev-lite.yml --profile beat config`
  — valid; Beat profiles merge to `beat` + `manual`.
- `docker compose ... ps` — beat/worker healthy.
- Beat schedule file updated after startup (mtime 15:48 UTC), so the Beat
  healthcheck passes.
- `./verify_stack.sh` — **stack healthy**; `/healthz` 200, `/en/` 200,
  CRM 302, CSS 200, expected game-host 404.
- `/readyz` — **ready** after the actual backup.

## 5. Residuals

- This verifies dev-lite only. Staging/production Beat, worker and backup
  remain separate owner/infrastructure gates.
- The backup is local and unencrypted; off-site/DR remains P0 in the website
  master plan.
- The three scheduled task definitions/cadences were not changed.

# ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001 — report

**Date:** 2026-12-03
**Status:** IMPLEMENTED — INDEPENDENT CODE/SECURITY REVIEW ACCEPTED
(technical); OWNER ACCEPTANCE PENDING; **NOT PRODUCTION READY**. Part A
review fixes only; Part B remains proposed and not implemented.
**Branch:** `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001` (existing branch)
**Pull request:** #10 (existing Draft PR; base unchanged)
**Exact base:** `957dd92608b2c0214ea91d4dae4ef4ce56191bea`
**Original Part A HEAD:** `6ce830dca76df38f3556157e09a6b1c0684552e3`
**Review-fix implementation commit:** `9b302e70e638cafd4b3a02a91383ac6d3bf54ef6`
**Runtime-gate host-label fix commit:** `f89e64cdd122092cd1b513f59c1ef9736180f311`
**Documentation closeout commit:** follows this report; the final branch HEAD
is recorded in `NOW.md`, `TASK_HISTORY.md` and the PR body.
**Owner authorization:** all `PROP-LIFECYCLE-001…012` approved 2026-12-03.
`PROP-CANDIDATE-RETENTION-001` is **NOT APPROVED**; candidate cleanup is
disabled by default.

## 1. Scope

This package fixes the findings of the independent review of Part A:

1. effective snapshot hash integrity and asset-byte verification;
2. public runtime availability before the publication commit;
3. additional genres in snapshot/materialization/rollback;
4. database-level snapshot immutability against `QuerySet.update()`/bulk
   updates;
5. candidate/artifact retention and quota accounting;
6. capability-token removal from access logs.

Part B (`GameScheduledPublication`, Celery Beat scheduled publish,
claim/lease/reaper/retry, cancel UI, automatic `Game.publish_at`) was not
touched. No merge, rebase, force-push, retarget, `main` change, PR #11 or
production deploy was performed. No owner product/legal acceptance and no
Production Ready claim is made.

## 2. Effective snapshot hash integrity

`apps/pipeline/services/snapshot.py`:

- canonical SHA-256 remains sorted JSON (`ensure_ascii`, double quotes);
- the payload now covers every snapshot entity:
  `GameVersionCatalog`, `GameVersionTranslation`, `GameVersionGenre`,
  `GameVersionTag`, `GameVersionAsset` (type, order, alt, dimensions, bytes,
  declared SHA-256, file name);
- effective tags/assets honor live override flags and conflict decisions;
- live active additional genres and live published-card values used by
  materialization are included;
- non-empty translation override flags and sorted conflict decisions are
  included;
- `override_flags` intentionally includes only translations with non-empty
  overridden fields, so an unrelated later draft cannot destabilize a
  candidate hash.

Failure modes:

- a snapshot without `catalog_hash` returns `V_SNAPSHOT_HASH_MISSING` before
  materialization (publish and rollback); a version with no catalog row is
  treated the same way, so rollback can no longer switch `current_version`
  through a fallback branch without materialization;
- a candidate whose recomputed hash differs from the live one returns
  `V_CANDIDATE_OVERRIDE_CHANGED`; an empty candidate hash no longer passes;
- `verify_snapshot_assets()` validates every asset file: valid 64-hex SHA,
  file readable, SHA-256 equal to the frozen value, size equal when recorded.
  Missing/invalid SHA → `V_ASSET_HASH_MISSING`; missing file →
  `V_ASSET_UNAVAILABLE`; content mismatch → `V_ASSET_HASH_MISMATCH`; size
  mismatch → `V_ASSET_SIZE_MISMATCH`;
- before materialization, publish locks `Game`, `GameVersion` and the
  candidate row in one transaction and recomputes the effective hash on those
  rows; rollback locks `Game` and `GameVersion`, requires a non-empty stored
  snapshot hash and verifies asset bytes. Snapshot rows themselves are
  protected from `UPDATE` by DB triggers (INSERT/DELETE are not blocked by
  the trigger — residual R-090), so the hash cannot change between the check
  and the write through normal ORM updates.

`publishing.py` verifies the current snapshot hash/assets before the candidate
gate and recomputes the effective hash under the row lock. `rollback.py`
requires a non-empty snapshot hash, verifies asset bytes, and materializes the
immutable snapshot under the row lock; it does not re-derive a candidate
effective hash (no candidate decision applies to a historical rollback).

## 3. Public runtime availability before commit

Candidate runtime is still promoted into the public runtime volume before the
database commit, but it is not served publicly until the commit succeeds:

- `infra/nginx/dev.conf` and `infra/nginx/e2e.conf`: game-domain
  `/v/<hash>/...` matches only a full 64-hex hash and uses
  `auth_request /_runtime_gate`;
- `/_runtime_gate` is `internal`, proxies to
  `http://django/internal/runtime-gate`, passes `X-Internal-Runtime-Gate`,
  `X-Original-Host`, `X-Original-URI` and request ID, and has
  `access_log off`;
- `apps/core/runtime_gate.py` and `config/urls.py` expose
  `/internal/runtime-gate`: it requires the internal header, rejects any raw
  path with dot-segments, encoded separators or backslashes (nginx normalizes
  the URI it serves, while the auth subrequest carries raw `$request_uri`;
  without this check `/v/<current>/../<candidate>/...` could pass the gate
  and serve the candidate), accepts only a full 64-hex `/v/<hash>/` path,
  resolves the game by `host_label` equal to the first host label or the full
  host (probe/dev fixtures use a full `*.games.test` label), requires
  `Game.status == published` and
  exact `current_version.runtime_hash` equality, then returns 204; otherwise
  403/404;
- portal nginx blocks return 404 for `^~ /internal/`, `^~ /candidate-runtime/`
  and `^~ /draft-runtime/`; the candidate/draft 404 locations use
  `ba_runtime`, so tokens do not enter portal access logs;
- old current runtime remains available on any failure; cleanup is not the
  isolation mechanism. `cleanup_orphan_runtimes()` protects only current
  versions, published candidates and versions present in publication/rollback
  audit; a bare `GameVersion` row is not proof of publication.

Actual dev-lite HTTP harness (temporary gate nginx + real runtime volume):

- current hash `c` → 200 before publication; candidate hash `d` → 403;
- raw `/v/<c>/../<d>/index.html` and `%2e%2e` variants → 403 (the gate rejects
  the raw traversal before nginx can normalize and serve `d`);
- after switching current to `d`: `d` → 200, old `c` → 403; the old runtime
  directory remained on disk for rollback;
- portal-host and game-host `/candidate-runtime/<uuid>/<token>/...` requests
  → 404; nginx access log recorded `"uri":"[redacted]"` on both hosts and no
  token; request IDs remained present.

## 4. Additional genres

- `create_version_snapshot()` copies active `GameGenre` links into
  `GameVersionGenre` (in addition to the mandatory primary genre in
  `GameVersionCatalog`);
- `materialize_version()` deletes active `GameGenre` links and recreates them
  from the snapshot for both publication and rollback;
- source rules are documented in `docs/runbook/publish_version.md` §5.1:
  package genres come from the manifest, CRM choice is stored in the
  candidate/overrides, package values do not silently overwrite CRM choice,
  catalog filters read active links only after commit;
- integration tests cover creation, update, publication, rollback and catalog
  filter.

## 5. Database-level snapshot immutability

- `catalog.0016_snapshot_update_guard` creates
  `catalog_reject_snapshot_update()` and BEFORE UPDATE triggers on all five
  snapshot tables;
- `catalog.0017_refresh_snapshot_update_guard` replaces the function with the
  JSONB form (`to_jsonb(OLD)->>'catalog_hash'`), because 0016 had already been
  applied on dev with column references that fail for non-catalog tables;
- any `UPDATE`, including `QuerySet.update()` and bulk operations, is
  rejected; the only allowed change is empty→non-empty `catalog_hash` with
  every other column unchanged (migration backfill);
- the slug-collision test no longer bypasses immutability with `.update()`;
  it inserts a new translation row and verifies the service collision path.

## 6. Retention and quota

- `GameImportDraft` keeps the normative 7-day retention.
- BA-PLAT-4.2 Appendix D has no separate term for terminal non-published
  candidates. No term was invented: `CANDIDATE_RETENTION_DAYS` defaults to
  `0` (disabled/fail-safe); the owner question is
  `PROP-CANDIDATE-RETENTION-001` (`OWNER_DECISIONS.md` §F, **NOT APPROVED**).
- When a term is configured, only `cancelled`/`expired`/`failed` candidates
  past `expires_at` (or the configured `updated_at` cutoff) are purged, under
  a row lock, idempotently. Current/published/audited versions are skipped;
  private runtime and asset files are removed after commit; audit action
  `game.candidate_cleaned` is recorded (`crm.0010`).
- `cleanup_pipeline_retention()` returns separate counts for
  `game_import_drafts` and `game_version_candidates`.
- `StorageQuota.from_settings` includes both candidate roots
  (`ZIP_CANDIDATE_RUNTIME_ROOT`, `ZIP_CANDIDATE_ASSET_ROOT`), including when
  they are nested under the pipeline storage; nested roots are deduplicated,
  so candidate runtime/assets are counted without double counting.

## 7. Access-log redaction

- nginx candidate/draft locations on both game and portal hosts use
  `log_format ba_runtime` with `"uri":"[redacted]"`; portal candidate/draft
  paths return 404 and the game block's internal gate has `access_log off`;
- Gunicorn access log in `Dockerfile` is JSON with `"uri":"[redacted]"` and
  preserves `request_id` from `X-Request-ID`;
- Django logging attaches `redact_capability` (`apps/core/logging.py`), which
  redacts candidate UUID/token path segments, draft token paths and
  `token=` query values from messages and args, including Django request
  warnings;
- actual log-line verification on dev showed `"uri":"[redacted]"` and no
  capability token; request IDs remained present.
- nginx `error_log` can include the raw request line on an upstream error;
  `log_format` cannot redact it. Capabilities stay short-lived, access to
  container stderr is treated as trusted, and this is recorded as residual
  R-089. The production template should keep the error-log level at `error`
  or stricter.
- The production nginx template (`infra/nginx/prod.conf.j2`, 0 bytes in this
  repository/branch) must add the same `auth_request` gate and redacted log
  format in its own change. This package documents the dependency; it does
  not modify production configuration.

## 8. Migrations

- `catalog.0015_backfill_snapshot_assets_and_genres` — fills blank asset
  SHA/bytes from files and copies active `GameGenre` into `GameVersionGenre`
  for full snapshots;
- `catalog.0016_snapshot_update_guard` — trigger creation;
- `catalog.0017_refresh_snapshot_update_guard` — corrected trigger function;
- `crm.0010_alter_adminauditlog_action` — adds `game.candidate_cleaned`.

Applied migrations were not edited. `makemigrations --check --dry-run`
reports `No changes detected`; `showmigrations` shows 0013–0017 and
`crm.0010` applied on the dev database.

## 9. Tests and checks

Local checks on the review-fix tree (unless stated otherwise):

- targeted review-fix selection (draft isolation, runtime gate, candidate
  retention, runtime orphan cleanup, retention cleanup, log redaction, runtime
  store, pipeline, publish-gate hardening, CRM games/roles/wizard, dev seed) —
  **184 passed, exit 0**;
- full fresh-DB suite — **1591 passed, 11 skipped, exit 0** (1602 collected);
- `ruff check` — `All checks passed!`;
- `ruff format --check` — `576 files already formatted`;
- mypy — `Success: no issues found in 422 source files`;
- `manage.py check` — `System check identified no issues (0 silenced)`;
- `makemigrations --check --dry-run` — `No changes detected`;
- JavaScript — 47/47 passed; `check:js` clean;
- `nginx -t` — dev and e2e configurations syntax OK and test successful;
- populated-DB upgrade rehearsal — separate `ba_upgrade_rehearsal` database
  migrated to `catalog.0012`, populated with a published game/version/
  translation/asset/additional genre, then upgraded through 0013–0017:
  `UPGRADE_REHEARSAL_OK`; current full snapshot, legacy snapshot, asset SHA,
  genre row and trigger block verified.

Local vs GitHub evidence is kept separate. Local results above were produced
in the dev-lite compose environment with a bind-mounted worktree; they are
not GitHub CI results.

## 10. GitHub CI — exact HEAD

Run **47103471099** on `f89e64cdd122092cd1b513f59c1ef9736180f311`
(PR #10, Draft): all five jobs **success**:

- quality — success (https://github.com/ElkinVA/breaktime-arcade/actions/runs/47103471099/job/144242982769)
- django-next — success (https://github.com/ElkinVA/breaktime-arcade/actions/runs/47103471099/job/144242982896)
- frontend — success (https://github.com/ElkinVA/breaktime-arcade/actions/runs/47103471099/job/144242982687)
- e2e — success (https://github.com/ElkinVA/breaktime-arcade/actions/runs/47103471099/job/144242982579)
- image — success (https://github.com/ElkinVA/breaktime-arcade/actions/runs/47103471099/job/144242982174)

Run URL: `https://github.com/ElkinVA/breaktime-arcade/actions/runs/47103471099`.

An earlier run on `a73f4d9` passed four jobs; e2e failed because
`probe_seed` stores the full `host_label="probe.games.test"` while the runtime
gate resolved only the first label. The gate now matches either the first
label or the full Host, with a regression test; the full fresh-DB suite was
rerun and the e2e job passed on `f89e64c`.

A docs-only closeout commit follows this report; its exact-head CI run is
recorded in the final handoff/PR body. No CI PASS is claimed beyond the run
above.

## 11. Residual risks and open items

- **R-085 remains open/partial**: Part A draft isolation is implemented;
  target-bound scheduled publishing, Beat claim/cancel/retry and
  `Game.publish_at` migration remain unimplemented. Part B stays proposed.
- **R-086 remains open/partial**: private candidate runtime/assets and the
  publication gate are implemented and verified in dev-lite HTTP; production
  nginx/deployment topology is not deployed/verified.
- **R-087 (new)**: no normative candidate retention term exists; cleanup is
  disabled by default pending `PROP-CANDIDATE-RETENTION-001`.
- **R-088 (new)**: the production nginx template must add the runtime gate and
  access-log redaction; until then production runtime serving is unsupported
  and would fail closed on `/v/` (runbook documents the contract).
- **R-089 (new)**: nginx `error_log` can contain a capability path on an
  upstream error; access logs are redacted, error-log access is trusted and
  capabilities are short-lived.
- **R-090 (new)**: snapshot DB triggers block `UPDATE` but not
  `INSERT`/`DELETE`; only trusted snapshot/import code writes these rows.
  Normal ORM updates cannot change a frozen snapshot; this residual is
  documented rather than claimed as fully locked.
- `Game.publish_at` remains legacy/deprecated; no automatic schedule is
  created.
- Owner product/legal acceptance is pending. No Production Ready claim is
  made.

## 12. Files of record

- `docs/runbook/publish_version.md` — hash/assets, runtime gate, genres,
  immutability, retention, log redaction, deployment contract;
- `docs/decisions/OWNER_DECISIONS.md` §F — `PROP-CANDIDATE-RETENTION-001`;
- `docs/handoff/NOW.md`, `docs/status/PROJECT_STATUS.md`,
  `docs/status/BACKLOG.md`, `docs/tasks/TASK_HISTORY.md`,
  `docs/risks/RISK_REGISTER.md`;
- prior Part A report: `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001_REPORT.md`.

## 12a. Independent review status

- **code-reviewer (deepseek-v4-pro, text-only): accept; delta accept.** Initial
  minors (portal-host log redaction, fresh-store runtime hash verification,
  retention guard-branch tests) were fixed and re-reviewed with no remaining
  findings.
- **security-auditor (deepseek-v4-pro, text-only): initial reject → delta
  accept.** The reject found a real runtime-gate bypass via nginx URI
  normalization (`/v/<current>/../<candidate>/...`), portal-host capability
  logging and minor hardening gaps. Fixes were re-audited: all accepted, no
  remaining blocker/major; its one new minor (mixed-case candidate/draft
  paths bypassing case-sensitive nginx locations and redaction) was fixed
  with case-insensitive deny locations on both server blocks and a
  case-insensitive Django redaction regex, and covered by tests. Neither
  verdict is owner acceptance.

## 13. Models used

- implementation and checks: `deepseek-flash[1m]`;
- independent review/security (prior Part A and this package, when run):
  `deepseek-v4-pro`, text-only. No self-review is claimed as independent
  acceptance; owner acceptance remains separate.

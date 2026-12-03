# ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001 — report

**Status: DESIGN PROPOSAL / AWAITING OWNER DECISIONS; docs-only; not
implemented; not Production Ready.**
**Base branch:** `fix/ARCADE-PUBLISH-GATE-HARDENING-001`
**Base SHA:** `e8c88ddcff66d3d8cb9e6b382ff56d65beb216d4`
**Design branch:** `docs/ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001`
**Models:** design `deepseek-flash[1m]`; independent reviews
`deepseek-v4-pro` text-only (architect/code/security; see §4).
**Runtime changes:** none. No models, migrations, importer, publishing,
Celery schedule, CRM views/templates, settings, production configuration or
`V_PUBLISHED_UPDATE_BLOCKED` behavior were changed.

## 1. Deliverables

- [ADR/design](../decisions/ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001.md) —
  complete design for draft isolation and scheduled publishing, including
  schema, state machines, atomic boundaries, race semantics, implementation
  map, test plan, risks and owner decisions.
- This report.
- [OWNER_DECISIONS.md](../decisions/OWNER_DECISIONS.md) §E — **unapproved
  proposals** `PROP-LIFECYCLE-001…012` only, explicitly not accepted.
- Updates: `NOW.md`, `PROJECT_STATUS.md`, `BACKLOG.md`, `TASK_HISTORY.md`,
  `RISK_REGISTER.md` (R-085).
## 2. Research facts established on the exact base SHA

- `GameVersion` is immutable; `Game.current_version` is the only current
  pointer (§2.14.1); unique `(game, semver)` and `GameVersion.manifest` already
  carry technical/version evidence.
- `Game` still stores the public imported fields; `GameTranslation`,
  `GameAsset`, `GameGenre`, `GameTag` are game-scoped. `GameAsset.version`
  exists but is nullable and public queries do not filter inactive versions.
- `_persist()` in `apps/pipeline/services/importer.py` updates `Game`,
  translations, tags, assets and then creates `GameVersion`; for
  published/hidden/archived it raises `PublishedUpdateBlocked` under lock.
  The pre-check and the locked re-check produce `V_PUBLISHED_UPDATE_BLOCKED`.
- `GameImportDraft` retention is 7 days and cascades its extraction jobs;
  there is no long-lived candidate record.
- `publish_version()` is the atomic publication path: locks `Game` and target
  version, checks `ExpectedPublishState`, first-version manual review,
  validation, autotest and epoch decision; `force` does not bypass review or
  epoch; repeated current publication is `ALREADY_CURRENT` no-op.
- `rollback_version()` requires a prior publish audit, validation/autotest and
  epoch when rules differ; it switches only the version pointer/score/epoch.
- `schedule_publish()` writes only `Game.publish_at`; there is no target
  version, cancel model, claim/lease, retry or Beat task. `apps/pipeline/tasks.py`
  has no publication task; `CELERY_BEAT_SCHEDULE` has no publish entry.
- CRM step 5 and version actions expose “publish now”/rollback only; no schedule
  UI or URL exists. `AdminAuditLog` has no candidate/schedule actions.
- Public catalog views read active `Game`/`GameTranslation`/`GameAsset`; the
  catalog API files are empty stubs. `Game.publish_at` has no version binding.
- `docs/runbook/publish_version.md` is empty.
- Normative §2.14.6/§2.14.9 require published-game updates, immutable version
  history, manual/browser/epoch gates, publication by `publish_at`/Celery and
  cancellation before publication; §2.14.4 requires overrides/conflict diff.

## 3. Recommendation summary

**Draft isolation:** version-scoped immutable candidate snapshot
(`GameVersionCatalog`, `GameVersionTranslation`, `GameVersionGenre`,
`GameVersionTag`, `GameVersionAsset`) plus a `GameVersionCandidate` state
record, with private candidate assets/runtime. The existing public tables stay
a materialized active projection; `Game.current_version` remains authoritative.
Import writes only the snapshot; publication/rollback materializes the
projection atomically. The JSON-only snapshot and direct version-scoped public
read paths were compared and rejected/deferred in ADR §A1.

**Scheduled publishing:** `GameScheduledPublication` binds `game_id` and
immutable `target_version_id`, stores UTC `publish_at`, requester,
expected current version/epoch, epoch decision, score-rules fingerprint,
idempotency key and status/lease/attempt fields. Beat claims due rows with
`FOR UPDATE SKIP LOCKED`, then calls the existing `publish_version()` with
`ExpectedPublishState`; it never duplicates gates. Cancel races, two workers,
stale current/epoch, target invalidity, browser evidence, repeated current
publication, retry, lease reaping, expiry/retention and owner CRM flow are
described in ADR §§B1–B4.

**Owner decisions:** 12 proposals are listed in ADR §8 and OWNER_DECISIONS §E.
None is approved. The current stopgap remains in force until the owner accepts
the draft-isolation decision.

## 4. Independent reviews

- Architect review (`deepseek-v4-pro`, text-only): **ACCEPT** after delta
  closure. Initial verdict was ACCEPT WITH RESERVATIONS; majors on game-level
  override flags and hidden/archived status policy are closed, minors addressed.
- Code review (`deepseek-v4-pro`, text-only): **ACCEPT** after delta closure.
  Initial verdict was ACCEPT WITH RESERVATIONS; majors on live override
  re-resolution, candidate runtime transport and identity-only first Game row
  are closed; implementability confirmed.
- Security review (`deepseek-v4-pro`, text-only): **ACCEPT** after delta
  closure. Initial verdict was ACCEPT WITH RESERVATIONS; both majors and all
  five minors are closed; predictable runtime URL remains R-086. Gate
  preservation and unapproved-decision marking verified PASS.

Review scope included model/transaction/state-machine integrity, reuse of
`publish_version()`, public-reader isolation, gate bypass, stale state,
race/idempotency and private candidate artifact leakage. No runtime tests were
claimed or run; this is a docs-only design.

## 5. Security findings closed in the design

| Finding | Closure in design |
|---|---|
| Major: candidate runtime could remain publicly fetchable before publish | ADR `Candidate runtime transport`: private candidate root, no public game-host route, internal-only browser origin, session-auth preview, promote only at publication; acceptance test R-086 |
| Major: preview/diff auth/cache/noindex/analytics unspecified | ADR `Preview/diff transport`: CRM session auth/capability, candidate UUID, no-store/noindex, no sitemap/CDN, preview/autotest session mode, no public links |
| Minor: cross-game IDOR on schedule/cancel | ADR §B4: `GAMES_PUBLISH`, POST/CSRF/step-up, `(schedule_id, game_id)` scoped lock; IDOR test in §6 |
| Minor: idempotency key replay across games | ADR §B0/§B4: replay only for same `(game, requested_by)`; bounded conflict otherwise |
| Minor: expected-state target construction implicit | ADR §B3 spells out full `ExpectedPublishState(..., target_version_id=target.id)` |
| Minor: concurrent candidate slug collision | ADR §A3: materialization-time active `(slug, language)` re-check, rollback with `V_SLUG_CONFLICT` |
| Minor: predictable content-addressed runtime URL | ADR §7 / RISK_REGISTER R-086: private-origin boundary; optional capability component |

## 6. Verification

This is a docs-only task. **No runtime test pass is claimed.** Checked:

- all cited code paths exist on the exact base SHA and were read;
- no runtime/model/migration/Celery/CRM/production files were modified;
- no migrations were generated;
- no production scheduled publishing was enabled;
- no protected files or secrets were touched.

No CI is claimed unless a Draft PR is actually created and a run exists.

## 7. Remaining limitations / open issues

- No implementation, migration or runtime proof; candidate storage,
  materialization, schedule model and Beat task remain future work.
- Legacy historical versions have no complete per-version catalog metadata;
  only the current version can be backfilled reliably (ADR §A3.1).
- Snapshot + materialized projection duplicates data and requires a
  consistency/drift check and file-copy failure cleanup.
- Candidate runtime privacy depends on a future private-origin implementation;
  R-086 records the predictable content-addressed URL residual.
- Browser evidence freshness, candidate/schedule retention, hidden/archived
  publication, cancel cutoff, timezone precision and stale-schedule behavior
  are unapproved owner decisions.
- `Game.publish_at` legacy values cannot be converted to target-bound schedules
  automatically.
- No production deployment or scheduled publishing was exercised.

## 8. Review findings and closure

No blocker remained. All architect/code/security majors were closed in the ADR
before closeout; minors were either closed or explicitly carried as open
implementation constraints in the ADR.

| Source | Finding | Closure |
|---|---|---|
| Architect M1 | `overridden_fields` must remain game-level CRM state, not snapshot | ADR §A1/A3/§8 #4: flags excluded from snapshot; materialization applies package values only to unflagged fields; flags survive import/publish/rollback |
| Architect M2 | `publish_version()` unconditionally sets `status=published`, conflicting with hidden/archived preservation | ADR §A2 status-policy paragraph: explicit `preserve_status`/policy required in future service; owner policy §8 #3 |
| Architect minors | Duplicate/legacy path; lease/conditional update; slug collision; `published_at`; expired rows; runtime cleanup; open-candidate statuses; removed languages; legacy backfill; diagnostic gate snapshot | ADR §A2/A3/A4/B1/B2 and §5 updated accordingly |
| Code M1 | Live CRM override changes during candidate/schedule can race materialization | ADR §A2 step 6/11: re-read live flags/values and re-resolve under Game lock; hash mismatch → `V_CANDIDATE_OVERRIDE_CHANGED` |
| Code M2 | Candidate runtime/preview transport not named | ADR `Candidate runtime transport`/`Preview/diff transport`: internal-only origin + HMAC ticket, CRM auth proxy, no public root before publish; acceptance test |
| Code M3 | First-import Game row path under NOT NULL identity fields | ADR new-game paragraph: identity-only `Game` (`draft`, `current_version=NULL`), CRM reads candidate snapshot; no candidate values in active projection |
| Code minors | `superseded` enum; slug provenance; public readers; cleanup/retention; override-eligible platform/score fields; translation `save()`/FTS; docs status | ADR §A1/A2/A3/B0/B2/§5; `result_reason` replaces `superseded`; Appendix J override eligibility; published snapshots retained |
| Security majors/minors | Runtime transport, preview/cache/noindex, IDOR, idempotency scope, expected-state target, slug collision, predictable URL | ADR §§A1/A2/A3/B0/B3/B4/§7; R-086 registered |

No review finding is recorded as an approved owner decision. The remaining
owner decisions are §8 #1–#12 / `OWNER_DECISIONS.md` §E.

**Not Production Ready.**

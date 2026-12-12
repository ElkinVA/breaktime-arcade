# ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001 — report (Part A)

**Date:** 2026-12-03
**Status:** IMPLEMENTED — AWAITING INDEPENDENT REVIEW / OWNER ACCEPTANCE;
**NOT PRODUCTION READY**. Part A only; Part B not implemented.
**Branch:** `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`
**Code commit:** `95f7b43828d767b9bc8635090dc95264c9e5a674`
**Exact base:** `957dd92608b2c0214ea91d4dae4ef4ce56191bea` (design branch /
PR #9)
**Owner authorization:** all `PROP-LIFECYCLE-001…012` approved 2026-12-03
(`docs/decisions/OWNER_DECISIONS.md` §E).

## 1. Scope

Implemented isolated candidate updates for published/hidden/archived games and
identity-only import for new games. The public catalog remains the materialized
projection; package data is stored in a version-scoped immutable snapshot until
an explicit publication.

Not implemented: `GameScheduledPublication`, Celery Beat scheduled publish,
claim/lease/reaper/retry, schedule cancel UI, automatic migration of
`Game.publish_at`, new production overlays, AI HQ, unrelated analytics/SEO/
features/cosmetics. No merge or production deploy was performed.

## 2. Changed components

### 2.1 Models and migrations

- `apps/catalog/models/snapshot.py`: `GameVersionCatalog`,
  `GameVersionTranslation`, `GameVersionGenre`, `GameVersionTag`,
  `GameVersionAsset`; private `CandidateAssetStorage` for candidate assets.
- `apps/pipeline/models/candidate.py`: `GameVersionCandidate` with state
  machine, one open candidate per game (partial unique constraint), private
  runtime path, gate snapshot, conflict decisions and effective hash.
- `apps/crm/models/audit.py`: candidate conflict/cancel/publish/state audit
  actions.
- `apps/core/storage.py`: dynamic private `CandidateAssetStorage`.
- `config/settings/base.py`: `ZIP_CANDIDATE_RUNTIME_ROOT`,
  `ZIP_CANDIDATE_ASSET_ROOT`, `CANDIDATE_PREVIEW_TOKEN_TTL_SECONDS`.
- Migrations:
  - `catalog.0013_gameversionasset_gameversioncatalog_gameversiongenre_and_more`
  - `catalog.0014_backfill_version_snapshots`
  - `pipeline.0004_gameversioncandidate`
  - `crm.0008_alter_adminauditlog_action`
  - `crm.0009_alter_adminauditlog_action` (candidate state audit action)

### 2.2 Import and snapshot

- `apps/pipeline/services/importer.py`: published/hidden/archived and new-game
  imports use `GameVersionCandidate`; new games are identity-only
  (`technical_id`, `host_label`, `slug`, `primary_genre`, `status=draft`,
  `current_version=NULL`); no active translations/assets/metadata are written.
  Candidate runtime is stored under `ZIP_CANDIDATE_RUNTIME_ROOT`; candidate
  assets under `ZIP_CANDIDATE_ASSET_ROOT`.
- `apps/pipeline/services/snapshot.py`: snapshot creation, conflict generation,
  effective hash, conflict decisions, cancellation, audited state transitions,
  runtime promotion and materialization.
- `apps/pipeline/services/candidate_runtime.py`: signed short-lived candidate
  and pre-persist draft runtime tickets; path-traversal-safe resolution.
- `apps/pipeline/services/browser_autotest.py`, `browser_client.py`,
  `browser_service.py`: optional private `runtime_url`; browser evidence stays
  version-bound; capability query tokens are stripped from persisted reports.
- Private runtime preview uses a cookie-free `CANDIDATE_PREVIEW_HOST`
  (`preview.<GAMES_DOMAIN>`) served by nginx through the game-domain block,
  not the portal origin. The Django runtime views reject every other host;
  their responses use a game-runtime CSP with
  `frame-ancestors <PORTAL_ORIGIN>` and are X-Frame-Options-exempt only on that
  preview host. Portal session/CSRF cookies are host-only and are not sent to
  the preview origin.
- Candidate/draft runtime trees are stored with private `0700`/`0600` modes;
  only the publication promotion path applies the existing public runtime
  modes.

### 2.3 Publication and rollback

- `apps/pipeline/services/publishing.py`: existing single `publish_version()`
  extended to recheck candidate readiness, unresolved conflicts and live
  effective hash under row locks; promotes private runtime; materializes the
  snapshot; preserves hidden/archived unless explicit `publish_publicly`;
  keeps manual-review/epoch/validation/browser gates; `force` cannot bypass
  candidate/manual/epoch gates.
- `apps/pipeline/services/rollback.py`: materializes the target snapshot with
  current game-level override flags; does not replay historical conflict
  decisions; legacy snapshot fails with `V_LEGACY_SNAPSHOT_INCOMPLETE`.
- `apps/crm/views.py`, `urls.py`, templates: candidate diff/decisions,
  preview, cancel, status/effective-hash display and explicit
  hidden/archived reveal; candidate runtime endpoint with staff/ticket access,
  `Cache-Control: private, no-store`, `X-Robots-Tag: noindex`.
- `apps/crm/services/imports.py`: readiness includes candidate status,
  unresolved conflicts and version selection.

### 2.4 Legacy backfill

`catalog.0014_backfill_version_snapshots` creates a full snapshot only for the
game's current version; for a draft/review game without a current pointer, the
newest version (the last active import) is treated as that full snapshot
source. Every older version receives `legacy_snapshot=true` and no invented
translations/assets/genres/tags. It does not change active catalog,
`current_version`, ratings, leaderboards, results, slug history or publication
audit; it is repeatable and reverse is non-destructive.

## 3. Tests and checks

Targeted affected integration suite:
`tests/integration/test_pipeline.py`, `test_crm_wizard.py`,
`test_archer_import.py`, `test_neon_snake_import.py`,
`test_draft_isolation.py` plus `tests/unit/test_browser_autotest.py` —
**90 selected tests passed, exit 0**. New `test_draft_isolation.py` contains
13 tests.

New `tests/integration/test_draft_isolation.py` covers:

- published update creates a candidate without changing active
  card/translation/assets/current version; private runtime/assets;
- new game is identity-only before first publication;
- hidden/archived updates stay hidden/archived until explicit reveal;
- public detail/search/sitemap do not expose candidate data;
- candidate endpoint denies anonymous requests, serves private files with
  no-store/noindex, and supports the pre-persist draft ticket;
- snapshot/materialization, conflict decisions and stale effective hash;
- cancel and `force` cannot bypass candidate gate;
- rollback uses current override flags, not historical snapshot flags;
- legacy snapshot publication fails closed;
- legacy backfill gives a full snapshot only to current version and is
  repeatable.

Commands and results:

- `ruff check apps config tests devcontrol autonomy scripts` — **PASS**.
- `ruff format --check` on changed Python files — **PASS**.
- `mypy` (project config, 421 files) — **PASS**.
- `manage.py makemigrations --check --dry-run` — **No changes detected**.
- `manage.py check` — **no issues**.
- Full fresh-DB suite (`pytest --create-db` in the web container) —
  **1568 passed, 11 skipped, exit 0** (collected 1579).
- GitHub CI — **not run/not available** in this environment (no GitHub write
  credentials); no CI PASS is claimed.

## 4. Security evidence

- Candidate runtime is outside `ZIP_PUBLIC_RUNTIME_ROOT`; public runtime root
  contains only published versions. Candidate/draft trees are `0700`/`0600`.
- Runtime preview/autotest is served from a cookie-free game-domain preview
  host, not the portal origin; Django rejects portal hosts and non-preview
  hosts. Responses carry `Cache-Control: private, no-store`,
  `X-Robots-Tag: noindex, nofollow`, `Referrer-Policy: no-referrer`, a
  game-runtime CSP with `frame-ancestors <PORTAL_ORIGIN>`, and are
  X-Frame-Options-exempt only on the preview host. Portal session/CSRF cookies
  are host-only to the portal and unavailable to the preview origin.
- Anonymous access to candidate runtime is denied; authorized preview is
  staff/ticket-only. Path traversal and symlink targets are rejected.
- Browser/autotest tickets are signed, short-lived and bound to runtime hash.
  The capability is carried in the URL path so relative runtime asset requests
  inherit it without relying on third-party cookies; candidate and draft token
  path/query segments are redacted before version evidence is persisted, with
  a regression test. Tokens are not persisted in version evidence.
- `preview` is reserved as a service host label and cannot be allocated to a
  game.
- The game-domain nginx block proxies both `/candidate-runtime/` and
  `/draft-runtime/`; no third-party cookie is required because the capability
  token is a path segment inherited by relative runtime assets. `preview` is
  reserved as a service host label.
- Existing CSRF, permissions, step-up and append-only audit are retained;
  candidate conflict decisions, cancellation, publication and state changes
  are audited.
- Draft/review direct imports now also create an immutable snapshot, and the
  legacy backfill treats the newest version of a draft/review card as the
  trustworthy active projection; every real imported version can therefore be
  materialized later instead of leaving a snapshot-less active pointer.
- No secret values were printed or committed.

## 5. Known limitations / residual risks

- No production/staging deploy was executed. The dev/e2e nginx configs now
  proxy `/candidate-runtime/` and `/draft-runtime/` only on the game-domain
  preview host; staging and production nginx/topology,
  `CANDIDATE_PREVIEW_HOST`, `BA_GAMES_FRAME_SRC` port matching and wildcard
  certificate are owner/infra work.
- Real-browser verification of the preview iframe and relative asset transport
  was not run; Django-level transport, headers and path-token flow are tested.
  Third-party cookie behavior is intentionally avoided by path-scoped tokens.
- Legacy migration is covered by a direct migration-function test and fresh-DB
  migration application, not by an upgrade of a real populated production DB.
- Candidate/terminal retention cleanup is not automated; published versions,
  public runtimes, immutable ZIPs and publication audit are never deleted by
  draft cleanup. `expires_at`/`expired` fields exist in the candidate state
  model but are not yet driven by a cleanup task.
- Part B scheduled publishing and its fail-closed rules are unimplemented.
- Owner product/legal acceptance is pending; independent review is pending.

## 5a. Independent review status

- **Code review:** initial `incomplete` (three major findings); after fixes
  and the delta review: **accept (technical)**. All majors verified fixed; only
  non-blocking residuals remained, including the path-token transport and the
  reserved preview host.
- **Security audit:** initial report contained a false Python-syntax blocker
  (PEP 758 tuple-except is valid on the pinned Python 3.14) and found the
  portal-origin preview issue. After moving runtime serving to the cookie-free
  preview origin, private modes, path tokens and path-token redaction, the
  final security delta is **accept (security)**. Acknowledged residuals:
  tokens in access logs (short TTL), model-level snapshot/audit immutability,
  candidate expiry/retention not automated, staging/production preview
  topology not deployed, and no external browser E2E.
- **Owner/product/legal acceptance:** pending; not claimed.

## 6. Files of record

- ADR: `docs/decisions/ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001.md`
- Owner decisions: `docs/decisions/OWNER_DECISIONS.md` §E
- Runbook: `docs/runbook/publish_version.md`
- Status: `docs/status/PROJECT_STATUS.md`,
  `docs/status/BACKLOG.md`, `docs/tasks/TASK_HISTORY.md`,
  `docs/handoff/NOW.md`, `docs/risks/RISK_REGISTER.md`

## 7. Exact final evidence

- Affected integration/unit selection:
  `tests/integration/test_pipeline.py`, `test_crm_wizard.py`,
  `test_archer_import.py`, `test_neon_snake_import.py`,
  `test_draft_isolation.py`, `tests/unit/test_browser_autotest.py` —
  **90 passed, exit 0**.
- Full fresh-DB: **1568 passed, 11 skipped, exit 0**; collected 1579.
- `ruff check apps config tests devcontrol autonomy scripts` — **All checks
  passed**.
- `ruff format --check apps config tests devcontrol autonomy scripts` —
  **572 files already formatted**.
- `mypy` — **Success: no issues found in 421 source files**.
- `makemigrations --check --dry-run` — **No changes detected**.
- `manage.py check` — **System check identified no issues**.
- `npm run check:js` — exit 0.
- Worktree dev nginx config `nginx -t` (temporary test certificates) —
  **syntax ok / test successful**.
- GitHub CI — **not run** (no GitHub write credentials available); no CI PASS
  claimed. Browser E2E / staging / production deploy — not run.

# NOW — Breaktime Arcade

## PR13 backup review fix — 2026-12-12

- **Status: IMPLEMENTED — EXACT-SHA CI PENDING; PR #13 Draft/Open; OWNER
  ACCEPTANCE PENDING; NOT PRODUCTION READY.** Branch
  `security/BA-OFFSITE-BACKUP-REWORK-001`.
- Fixed the AWS decimal single-PUT ceiling (5 GB = 5 000 000 000 bytes) with
  startup/preflight validation and boundary/failure tests; ordinary restore now
  rejects the service `ba_restore_check` DB while `run_restore_check()` keeps
  its advisory-locked path; S3 `StreamingBody.close()` is guaranteed on
  success/read/size/checksum/network failures; restore runbooks now describe
  retained target DBs, `--drop-target`, partial-DB cleanup and manual remote
  drill evidence.
- Build/CI: `config.settings.build` lets `collectstatic` run without owner DR
  secrets; quality CI installs PostgreSQL 18 client tools and GnuPG for the
  real backup/restore tests.
- Evidence before final CI: backup-focused **121 passed**; MinIO S3 **3
  passed**; production runtime **93 passed / 10 skipped**; full suite **1917
  passed / 39 skipped / 0 failed / exit 0**; coverage **87.89%**; Ruff/format/
  mypy/check/makemigrations clean; Compose and shell syntax valid.
- Independent code/security review of the review-fix diff: **accept** (no
  blockers/majors; build-profile and shell-limit minors fixed).
- CI run `48978375371` on the prior SHA failed `image`, `e2e`, `quality`.
  Full logs required GitHub authentication and were not retrievable; the
  reproducible failures found locally were the production backup validation
  during image `collectstatic` and missing PostgreSQL client tools in the
  quality runner. A new exact-SHA run is required after push.

## Off-site backup rework — 2026-12-12

- **Status: IMPLEMENTED — TECHNICAL VERIFICATION COMPLETE; SECOND-ROUND
  INDEPENDENT REVIEW ACCEPT (CODE + SECURITY); OWNER ACCEPTANCE PENDING; NOT PRODUCTION
  READY.** Branch `security/BA-OFFSITE-BACKUP-REWORK-001` from
  `635a355d977d633b1973a3ff8bdd6bf3609f178b`; PR #12 remains Draft/Open/
  Unmerged and was not modified; code commit `e05a11d5027aa3d0569e990ffd7936c91aa2c1bc`; no production deployment.
- Implemented BAENC v1 + GnuPG AES-256/MDC with passphrase only via file
  (`0600`, no symlink) or pipe (`--passphrase-fd`), S3-compatible upload with
  conditional create/unique key/bounded timeout+retry, native
  `ChecksumSHA256` or streaming read-back (composite multipart checksum is not
  treated as whole-file SHA-256), fail-closed single-PUT cap, atomic local
  finalization, layered readiness, stale `RUNNING` handling, retention minimum
  and active-restore protection, full remote restore into an isolated new DB,
  production startup/preflight contract, docs and env examples.
- Restore is deliberately independent of readiness freshness: an old local
  copy remains usable when S3 is unavailable; explicit restore still requires
  SHA-256, production encryption, header/key ID, GPG MDC and `pg_restore -l`.
  Readiness uses a separate `BACKUP_RESTORE_MAX_AGE_HOURS` (default 90 days)
  for drill evidence and `BACKUP_RESTORE_STALE_HOURS` (24h) for restore
  cleanup, so daily backups do not invalidate a quarterly drill.
- Evidence: backup suite **121 passed**; real MinIO S3 API **3 passed**;
  production runtime/preflight **93 passed / 10 skipped**; full
  suite **1917 passed / 39 skipped / 0 failed / exit 0**;
  Ruff/format/mypy/`manage.py check`/`makemigrations --check` clean; coverage **87.89%** (threshold 70%); dev and
  staging Compose config valid; production Compose syntax valid; shell syntax
  valid. Staging remains 11 healthy, 3 published; latest backup
  `ba-20261212T121743Z.dump`, SHA-256
  `8ef42c04839d9e56a5148907a6692c3a725d9708af6d0c96834ee3c0934bc048`,
  `pg_restore -l` 560 lines; no staging volume/backup deleted. Staging still
  runs the base commit and its current plaintext artifact is mode `0644`;
  this branch writes `0600` but was not deployed to staging.
- Residual/blockers: real provider/bucket/credentials, object-lock/lifecycle
  policy and a production restore drill remain owner inputs; multipart upload
  is intentionally not implemented (objects >5 GB (5 000 000 000 bytes) fail closed); no GitHub CI
  run or Draft PR yet; production is not deployed. Python 3.14 PEP 758
  permits `except A, B:`; the earlier candidate audit claim of a syntax error
  was false (verified with `/opt/venv/bin/python` 3.14.11 and `py_compile`).

## Production gates readiness — 2026-12-12

- **Status: PARTIALLY COMPLETED — TECHNICAL GATES HARDENED; DRAFT PR/CI PENDING;
  NOT PRODUCTION READY.** Branch `security/BA-PRODUCTION-GATES-READINESS-001`
  from `8f1d7aa6e197ca59b79e31056087bcb32e02069f`; code commit
  `b08b3f56bf85f4de245c16063d34fbfe77f244d6`.
- Browser publish gate now requires the exact current runtime hash, browser
  kind/playwright, complete portal/sdk/page-error checks, nested static and
  browser provenance, empty errors and a fresh timestamp (7 days default);
  missing, failed, incomplete, stale, future and wrong-hash evidence is
  rejected. CRM publish, update/reuse and rollback paths are covered.
- Runtime gate is bound to `GAMES_DOMAIN`, resolves an exact full-domain
  host_label deterministically, and fails closed on empty domain, repeated
  slash, NUL, encoded traversal, foreign hosts and every non-published status;
  Nginx internal/header boundaries have config tests.
- Supply chain: Dockerfile uses `package-lock.json` + `npm ci`; production
  preflight forces browser flags true, insecure browser TLS false and positive
  report max age. Added production readiness, build and off-site backup docs.
- Evidence: targeted **230 collected / 220 passed / 10 skipped / 0 failed**
  (134 s); Ruff/format/mypy/check/makemigrations clean; npm ci and Tailwind
  asset build passed with a temporary mirror (official registry is
  network-blocked on this VPS); staging backup restored into a temp DB
  (97 migrations, 9 users, 7 games, 9 versions, 3 published), temp DB dropped;
  staging 11 healthy, 3 published, backups preserved; runtime gate measured
  771 gate calls for 771 requests, p50 about 6 ms, p95 about 8.5 ms sequential,
  8x50 p95 about 68.7 ms.
- Residual: production browser topology and runtime-gate e2e are not run in
  this package; off-site encryption/upload is absent at the target SHA
  (candidate branch `origin/infra/ARCADE-BACKUP-OFFSITE-001-main`, `3912c06`,
  is outside this branch); Draft PR is pending GitHub auth; protected
  `.env.production.example` browser lines were not committed (bash guard);
  owner DNS/TLS/SMTP/legal/SSH decisions remain; CI is pending.

**Дата:** 2026-12-12

## Owner-approved SEO index policy — implemented 2026-12-05

- **Status: IMPLEMENTED — OWNER-APPROVED INDEX/NOINDEX POLICY; CODE/SECURITY
  REVIEWS ACCEPT; CI GREEN; OWNER ACCEPTANCE PENDING; NOT
  PRODUCTION READY.** Branch `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`,
  PR #11 Draft/open on base `infra/ARCADE-PRODUCTION-RUNTIME-001`; start
  `bfc026f5be1922b90eb57292352f0bb55f07aac7`; implementation
  `5207dbbcdc040b86ad1db83f5ab955e077abe228`.
- Clean home/catalog, published game detail, genre with published games and
  useful published `ContentPage` with a real ready-locale translation are
  indexable. Search, filters, sort/query variants, empty genres, play shell,
  account/auth and stale/deep pages are `noindex`; account/auth/play use
  explicit `X-Robots-Tag`, and robots no longer blocks those headers.
- Sitemap index/maps use only the existing ready-locale registry (active EN
  plus active languages with `ui_ready_at`). Empty genres, non-published games
  and untranslated/empty ContentPages are excluded. No translations or
  readiness statuses changed; no migration added.
- Game pages in a ready locale without a localized game translation keep the
  existing English fallback/coverage badge. Leaderboard-page indexing remains
  an owner-policy decision; this package does not invent it.
- Evidence: focused SEO/index/sitemap **58 passed**; broader catalog/genre/
  content/portal/home **191 passed**; account/core/legal **64 passed**; full
  fresh-DB **1777 collected/1755 passed/22 skipped/0 failed/errors** (CI
  `47506017229`); browser E2E passed; CI all five jobs success; Ruff/format/
  mypy/makemigrations clean; code/security **ACCEPT**.

## Owner-private hidden PB visibility — implemented 2026-12-05

- **Status: IMPLEMENTED — OWNER-PRIVATE HIDDEN RESULT; CODE/SECURITY REVIEWS
  ACCEPT; GITHUB ACTIONS GREEN; OWNER ACCEPTANCE PENDING; NOT PRODUCTION
  READY.** Branch `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11
  Draft/open on base `infra/ARCADE-PRODUCTION-RUNTIME-001`; start
  `ed083abad013969f7e0c70c49de17d64a83b5915`; implementation
  `7e61f6dfc8ae37d2eaa473e867a30a4c54d50734`.
- OD-PB-001 remains unchanged. The owner profile now shows a hidden
  `LeaderboardEntry` and the best hidden `GameResult` per published game in
  the current epoch, with EN/RU “Hidden result” / “Скрытый результат”
  markers and no rank. Public PB, public leaderboard and `/me/best` keep
  `is_public=True` filters; hidden values are owner-only and never public.
- Public and hidden rows can coexist without replacing the public PB. Hidden
  rows from stale epochs, unpublished games, quarantine or test/preview are
  excluded; playtime remains visible independently. The profile is
  `Cache-Control: private, no-store`.
- Data-only migration `i18n.0022` seeds the markers; no schema change. No
  production hide/privacy writer exists yet, so hidden state remains dormant
  until a separate flow is implemented.
- Evidence: targeted profile **14 passed**; leaderboard/results **43 passed**;
  full fresh-DB **1768 collected / 1747 passed / 21 skipped / 0 failed/errors**
  (CI quality `47496357268`); browser E2E passed; Ruff/format/mypy clean;
  code and security reviews **ACCEPT**. CI run `47496357268` on
  implementation SHA `7e61f6d` all five jobs successful. No owner acceptance,
  merge or deployment.

## Legal closeout and owner input register — implemented 2026-12-04

- **Status: IMPLEMENTED — COOKIE INVENTORY CORRECTED; OWNER/LEGAL INPUTS STILL
  NOT PROVIDED; NOT PRODUCTION READY.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11 Draft/open on base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; start
  `601662e9f9711f20ba50cf719a620a9a6b99ccf7`; implementation
  `191bc6b75514526f04f94a2feb3d77ef21c20ee1`; docs `b13e39b`; final
  docs-only `a592229`; metadata reconciliation `136ee17` with CI
  `47383578633`; final metadata baseline `46b766e` with CI `47386124716`.
- `django_language` is set only by the game play view
  (`apps/catalog/views.py:283-291`): session cookie, `max_age=None`, Path=/,
  Secure on HTTPS, SameSite=Lax, used by the unprefixed game session API.
  Legal pages and the URL language switcher do not set it. The Privacy Notice
  row was corrected and browser E2E now verifies actual cookies/Set-Cookie
  behavior; no new endpoint/cookie setter was added.
- `docs/decisions/LEGAL_AND_INFRA_OWNER_INPUTS.md` records every A–F owner/
  legal/infrastructure field as `NOT PROVIDED`; no invented values.
- R-094 remains OPEN; R-095 remains OPEN. The production gate accepts only
  draft-free, correctly shaped labels, but a valid label is not a legal
  approval record.
- Targeted legal/retention **69 passed**; legal browser E2E **7 passed**
  including actual cookie assertions; full fresh-DB **1739 passed, 21 skipped,
  0 failed/errors, exit 0**. CI runs `47375676794` on `b13e39b`,
  `47378902530` on `a592229`, `47383578633` on `136ee17` and `47386124716` on
  `46b766e` each completed all five jobs successfully. The sequence after
  `b13e39b` — `a592229`, `136ee17`, `46b766e` and the record-finalization
  changes — is docs-only. The full suite belongs to the `b13e39b` tested
  tree; it was not re-run after that tree, and 1739/21/0 is not a new result
  for the later docs-only commits. No merge, deploy or legal approval.

## Minimum legal pages — implemented drafts 2026-12-04

- **Status: IMPLEMENTED — DRAFT TEXTS AND OWNER/LEGAL APPROVAL PENDING;
  LOCAL AND GITHUB ACTIONS VERIFICATION GREEN; NOT PRODUCTION READY.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11 Draft/open on base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; start head
  `cce1c5263d962dfc9187d984374d98277edfa822`; implementation
  `15fd3224742aca2d96aa482768e81bb3bac03b35`; final legal package head
  `601662e`.
- Added EN draft Terms & Game Rules at `/en/legal/terms/` and Privacy Notice
  with cookies at `/en/legal/privacy/`; legacy URLs localize with 302 instead
  of 404. RU and other incomplete locales are redirected to EN, not presented
  as ready; canonical/hreflang list only ready locales; draft pages are absent
  from sitemaps.
- Draft banner is visible. Production `manage.py check` and WSGI/ASGI startup
  fail closed while `TERMS_VERSION`/`PRIVACY_VERSION` are draft/unapproved.
  Registration and footer links are locale-aware; both consent checkboxes are
  mandatory; acceptance stores the exact displayed versions and timestamp;
  marketing stays separate.
- Privacy inventory lists actual account, gameplay, moderation, security,
  recovery/deletion, acceptance, IP-hash and cookie data with per-category
  purposes/retention. Cookie table: `sessionid`, `csrftoken`,
  `django_language`, `ba_theme`, `ba_anon`; `django_language` is set only by
  the game play view as a session cookie. No ads/tracking added.
- Owner/legal inputs still missing: controller identity/address/contact/
  representative, jurisdiction, effective date, version labels, processors,
  game rights, moderation/acceptance retention and RU completeness. No legal
  approval or Production Ready claim is made.
- Candidate retention is now an immutable exactly-7-day policy from
  `terminal_at`; env/settings overrides (missing, zero, invalid, shorter,
  longer) are ignored; `GameImportDraft` remains unchanged.
- Evidence: targeted legal/retention **69 passed**; legal E2E **5 passed**;
  production runtime gate E2E **1 passed**; full fresh-DB **1739 passed,
  21 skipped, 0 failed/errors, exit 0** (1760 collected); Ruff/mypy/check
  clean; JS 47/47; production check and WSGI/ASGI startup fail closed on
  drafts. Code and security reviews **ACCEPT** after fixes. CI run
  `47353801409` on final legal head `601662e` completed all five jobs
  successfully; earlier runs `47348528816`/`47351144425` are historical.
- Next: independent verification of the final package and owner/legal
  completion of the marked inputs. Do not merge, deploy or treat the drafts
  as approved.

## Owner decisions and candidate retention — implemented 2026-12-04

- **Status: IMPLEMENTED — LOCAL TECHNICAL VERIFICATION COMPLETE AND GITHUB
  ACTIONS GREEN; INDEPENDENT CODE/SECURITY REVIEWS ACCEPT (delta); OWNER
  ACCEPTANCE PENDING; not Production Ready.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, start head
  `c9f1b6fc627f73b0977be8146fd63501f5fd7af5`; implementation SHA
  `645217cdb4420552b01ea921dc79c828a7c5a850`; docs SHA
  `d57a2d2ccbd0e4cbf44c864308800569e0e7ef0d`; final package head
  `cce1c5263d962dfc9187d984374d98277edfa822` (start of the legal package);
  PR #11 Draft/open on base `infra/ARCADE-PRODUCTION-RUNTIME-001`.
- Owner policy recorded in `OWNER_DECISIONS` A.17/F and master plan: four-game
  launch target, language/PB/SEO/legal policy, Live Room current rules,
  Part B post-launch deferral, backup targets, infrastructure still unselected.
- Candidate retention now uses an explicit `terminal_at` and deletes
  `cancelled`/`expired`/`failed` only after **7 days from terminal transition**.
  `expires_at` no longer shortens retention; missing/legacy timestamps are not
  deleted early; blocked/open are untouched. Migration `pipeline.0005` gives
  legacy terminal rows a conservative migration-time `terminal_at`.
- Published/current/rollback versions, snapshots and publication audit remain
  protected; private runtime/assets cleanup is after commit; `GameImportDraft`
  remains 7 days. Targeted regression 95 passed; full fresh-DB **1687 passed,
  21 skipped, 0 failed/errors, exit 0**; production module 86; Ruff 580;
  mypy 422. Code/security delta reviews ACCEPT. CI run `47325517533` on
  `d57a2d2` and final CI run `47327529310` on `cce1c52` each completed all
  five jobs successfully. The 1687/21/0 figure belongs to the tested local
  tree; the final PR head is `cce1c52`, not `d57a2d2`. Full evidence is in the
  package report and PR #11.
- Next bounded package: `ARCADE-LEGAL-MINIMUM-PAGES-001` — implemented drafts
  are recorded below; legal texts/controller details remain owner/legal gates.
  Independent review required.

## Snapshot taxonomy delete protection — implemented 2026-12-04

- **Status: IMPLEMENTED — LOCAL TECHNICAL VERIFICATION COMPLETE AND GITHUB
  ACTIONS GREEN; INDEPENDENT REVIEW AND OWNER ACCEPTANCE PENDING; not
  Production Ready.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, start head
  `67217f70878f56fae6957fb1415537957593e773`; implementation SHA
  `849fdea74e19bb40796be18aed069c6f8987890d`; PR #11 Draft/open.
- Fixed the CRM cascade defect: `GameVersionGenre.genre`,
  `GameVersionTag.tag` and `GameVersionTranslation.language` are now
  `PROTECT`; `delete_genre()` and `delete_tag()` reject historical/candidate
  references before audit and handle `ProtectedError` without a false
  deleted-audit.
- Migration `catalog.0018_snapshot_taxonomy_delete_protection` is a
  state-only reversible `AlterField`; database FK constraints already used
  `NO ACTION`. Retention still deletes a terminal unpublished version and
  its snapshots/assets.
- New scenarios A–E and related regression subset are green; full fresh-DB
  suite **1675 passed, 21 skipped, 0 failed/errors, exit 0**; production
  module 86 passed; Ruff 580; mypy 422. CI run `47273489907` on
  `74fed39` completed with all five jobs successful; final PR head is in
  PR #11.
- R-091 mitigated in code/tests; independent review/owner acceptance remain.

## Production runtime gate integration — verified 2026-12-03

- **Status: TECHNICAL INTEGRATION VERIFIED — INDEPENDENT REVIEW PENDING;
  NOT PRODUCTION READY.** Integration branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`; PR #11 Draft/open, base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; PR #6/#9/#10 unchanged.
- Real stack Nginx 1.29.8 → Gunicorn 27.0.1 → Django 5.2.19 (`settings.prod`)
  → PostgreSQL 18, with Redis. Verified current 200; old/candidate/hidden/
  wrong-host/unknown denied; traversal denied; spoofed headers denied;
  private and internal paths 404.
- Root cause of the earlier apparent auth_request hang was a missing Redis
  cache in the lab (`LanguagePrefixMiddleware` blocked on cache), not
  Gunicorn. Default cache now has 1 s connect/read timeouts and the exact
  `/internal/runtime-gate` path is excluded from `LanguagePrefixMiddleware`;
  Redis outage no longer affects gate authorization, and PostgreSQL
  unavailability fails closed.
- Added X-Forwarded-Proto: https to the gate proxy (production SSL redirect)
  and a reproducible `tests/e2e/test_production_runtime_gate_e2e.py` covering
  the full matrix with status/body checks, Redis pause/stop, PostgreSQL stop,
  log redaction and request IDs.
- Automated E2E is **1 passed, exit 0**; full fresh-DB suite is **1670
  passed, 21 skipped, 0 failed/errors, exit 0**. Production module 86 passed;
  Ruff 579 files; mypy 422; JS 47/47. Implementation SHA
  `bb926b1df03f33f71f8015ea6772f428358d82a1`; CI evidence and the final PR
  head are in the integration report/PR #11. Actions run `47264025980` on
  `2bbabc3` completed with all five jobs successful.
- R-083 partially closed: real gate path and automated E2E proven; error_log
  residual and staging/production deployment remain. Part B not implemented.
- Next: independent review and owner acceptance; no next task chosen.

## Production stack integration fix 003 — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-003` on PR #6 branch, base
  `662e5134`; PR #6 remains Draft/open; no merge or deployment.
- Reproduced on Docker Compose 5.7.1 / Engine 29.9.3 with the real
  `compose.yml` + `compose.prod.yml`: `prepare_backup_secret()` succeeded, then
  ordinary `compose --profile beat up -d --wait ... --scale beat=1` created
  `backup-secret-init-1` again; it exited 0 but `up --wait` returned **1**
  because the one-shot exited.
- Fixed by moving `backup-secret-init` to profile `backup-secret-init` and
  making `prepare_backup_secret()` run
  `compose --profile backup-secret-init run --rm --no-deps backup-secret-init`.
  The service is excluded from the normal `beat` startup; no init container
  is created by ordinary `up --wait`. A controlled after-fix `up --wait`
  (synthetic dev image had an unrelated zip-worker health failure) returned
  **0** with `--scale zip-worker=0`, and `/run/backup-secret/backup_passphrase`
  was `600 10001:10001 regular file`.
- Verification: 84 production-runtime + 13 ZIP tests; actual compose profile
  selection and normal-up exclusions covered; full merged fresh-DB **1636
  tests: 1616 passed, 20 skipped, 0 failed/errors, exit 0**. Independent
  reviews: **code ACCEPT; security ACCEPT** (minor test-pinning guidance
  addressed).
- Owner inputs unchanged; no production deployment.

## Production stack integration fix 002 — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-002` on PR #6 branch, base
  `662e5134`; PR #6 remains Draft/open; no merge or deployment.
- File-mode backup passphrase is now transmitted via a Docker Compose secret
  and a root-only `backup-secret-init` one-shot, which copies it to a named
  volume as a 0600 regular file owned by app UID 10001. The read-only volume
  is mounted only on `web`, `worker`, `beat`, `backup` and `restore-check`;
  `zip-worker`, `browser-autotest` and `nginx` receive no secret. Inline
  `BACKUP_PASSPHRASE` mode remains supported; the committed empty secret
  source keeps Compose config valid when no file is configured.
- Rollback detects active `backup`/`restore-check` jobs through a read-only
  Compose `ps --all` with explicit profiles, including running/restarting/
  paused and one-off `compose run` jobs, before collectstatic, image inspect,
  secret init, recreation, pending or history changes. A real Docker Compose
  test starts and pauses profile jobs and starts a one-off run job; normal
  rollback still uses the previous immutable tag and starts no profiles.
- Verification: 83 production-runtime + 13 ZIP tests passed on the PR #6 tree;
  merged PR #4 drill-004 production + ZIP 83 + 13, backup/restore 92; real
  merged container `manage.py check` passed with the 0600 synthetic file; full
  merged fresh-DB **1631 tests: 1613 passed, 18 skipped, 0 failed/errors,
  exit 0**; CI status is in the final task report. Independent reviews:
  **code ACCEPT after B1/B2 remediation; security ACCEPT; minors addressed
  (cron profile wrapper, `.gitignore`, passphrase-mode exclusivity, R-081).**
- Owner inputs unchanged: real backup target/passphrase/credentials/restore
  drill, domains/TLS/server/SMTP/S3/CDN. No production deployment.

## Production stack integration fix — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-001` on the same PR #6 branch,
  base `662e5134`; PR #6 remains Draft/open; no merge.
- `release.sh`/`rollback.sh`/`profile.sh` enforce the complete PR #4 backup
  contract before build/mutation; `.env.production.example` contains it.
  Rollback fails closed before collectstatic/recreate/state changes when
  backup/restore-check is running/restarting/paused and never starts profile
  services. `profile.sh` pins profile jobs to the current successful immutable
  tag. `release.sh --bootstrap` is the supported one-time first-deployment
  path while `/readyz` is still backup-degraded.
- Verification: targeted 62 production + 13 ZIP host tests passed; merged
  PR4 tree backup tests 92/92; full fresh-DB **1633 tests: 1608 passed, 25 skipped, 0 failed/errors, exit 0**;
  reviews **code ACCEPT + security ACCEPT** (no blockers/majors; bootstrap
  deadlock fixed).
- GitHub/PR #6/CI: PR #6 remains Draft; branch push updates its head; exact
  Actions status for the final SHA is reported in the final task report.
  `gh`/write token are absent, so the PR description was not edited.
- Owner inputs unchanged: real backup target/passphrase/credentials/restore
  drill, domains/TLS/server/SMTP/S3/CDN. No production deployment.

## Failed release recovery — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-RUNTIME-FOUNDATION-002` on the same
  `infra/ARCADE-PRODUCTION-RUNTIME-001` branch, base `662e5134`; PR #6 stays
  Draft; no merge.
- `release.sh` now writes a protected `pending-release` marker (candidate
  tag/SHA, last-known-good tag, timestamp, phase) after build/infra/check and
  before migrations. Failed releases never enter successful history; new
  releases refuse unresolved pending; rollback with pending targets
  last-known-good instead of `history[1]` and clears pending only after health.
  Successful history is written first, then pending is marked committed and
  removed; an interrupted commit is reconciled from history. No automatic DB/
  schema/application rollback is performed.
- Verification: targeted production tests **42 passed** on host (including real
  compose/nginx/routing/re-resolution) and **38 passed + 4 Docker-dependent
  skips** in the web container; JS **47/47**; full fresh-DB **1550 tests: 1525 passed, 25 skipped, 0 failed/errors, exit 0**;
  ruff **pass**, mypy **414 files success**, Django check **no issues**,
  makemigrations **no changes**; independent reviews **code ACCEPT + security
  ACCEPT (no blockers/majors; M1/M2 addressed)**.
- GitHub: branch pushed; PR #6 remains Draft and its head is updated by the
  push; the Actions `pull_request` run is triggered. `gh`/write-capable token
  are absent, so the PR description/draft state cannot be edited via API;
  exact CI status is recorded in the task report. Owner infrastructure inputs
  are unchanged.
- Models: implementation — deepseek-flash[1m]; independent review —
  code-reviewer and security-auditor (Pro, text-only).

## Production runtime foundation — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001` on
  `infra/ARCADE-PRODUCTION-RUNTIME-001`, base
  `662e5134e0adfa189cf0b261b6521e4b0783a437`; no merge, no real deployment.
- Added `compose.prod.yml` (isolated project, production env-file override,
  immutable `sha-<git SHA>` app tag, digest-pinned nginx/postgres,
  nginx-only public ports, proxy/autotestnet isolation, no Mailpit, one
  migration/static release path), `infra/nginx/prod.conf.j2` with allowlist
  renderer, `.env.production.example`, release/rollback scripts/state and
  `docs/runbook/rollback.md`.
- Verification: targeted production tests **25 passed** on host (including
  real `docker compose config`, `nginx -t`, live Host/TLS routing and live
  Nginx re-resolution after web recreation), **21 passed + 4 Docker-dependent
  skips** in the web container; existing compose tests **13 passed**; JS
  **47/47**; full fresh-DB **1533 tests: 1508 passed, 25 skipped, 0
  failed/errors, exit 0**; ruff **pass**, mypy **414
  files success**, Django check **no issues**, makemigrations **no changes**;
  independent reviews **code ACCEPT + security ACCEPT (2nd pass; N1 fixed)**.
- GitHub CI/Draft PR: **not created/verified**; SSH push auth exists, but
  `gh` and a GitHub API token are absent, so a Draft PR cannot be created and
  CI (workflow `push: main` / `pull_request`) cannot be triggered/verified.
- Owner inputs remain: real portal/games domains, TLS certificates/paths,
  server IP/ingress, trusted proxy CIDRs/XFF policy, production secrets, SMTP,
  and S3/CDN if required. Only direct public nginx is supported for XFF.
- PR #4 files (`compose.yml`, `config/settings/prod.py`, `Dockerfile`,
  `infra/scripts/restore.sh`) were not modified; backup/restore remains its
  scope. Rollback is application-only and never touches DB/volumes/schema.
- Models: plan — architect (Pro); implementation — deepseek-flash[1m];
  independent review — code-reviewer and security-auditor (Pro, text-only).
- Next: owner/ChatGPT review and infrastructure inputs; no merge.

## Published-game draft isolation — review fixes 2026-12-03

- **Status: IMPLEMENTED — INDEPENDENT CODE/SECURITY REVIEW ACCEPTED
  (technical); OWNER ACCEPTANCE PENDING; NOT PRODUCTION READY.**
  `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001`
  continues Part A on the existing branch
  `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`, existing Draft PR #10;
  base `957dd92608b2c0214ea91d4dae4ef4ce56191bea`; original HEAD
  `6ce830dca76df38f3556157e09a6b1c0684552e3`; review-fix commits
  `9b302e70e638cafd4b3a02a91383ac6d3bf54ef6` and
  `f89e64cdd122092cd1b513f59c1ef9736180f311`; docs closeout commit follows.
  No merge/rebase/force-push/retarget, no PR #11, no `main` change, no
  production deploy.
- Effective snapshot hash now covers all five snapshot entities, effective
  tags/assets/overrides/conflict decisions and active additional genres; asset
  bytes are verified against the frozen SHA before materialization; missing or
  invalid hash and SHA fail closed; publish recomputes the effective hash
  under Game/Version/candidate row locks, rollback verifies the stored
  immutable hash and assets.
- Public runtime isolation no longer depends on cleanup: game-domain nginx
  `/v/<hash>/` uses `auth_request` to the internal Django gate, which allows
  only the exact current `runtime_hash` of a published game. A promoted
  candidate runtime returns 403 before commit and 200 after; the old current
  runtime stays 200 until the switch and remains on disk for rollback.
- Additional genres are copied to `GameVersionGenre`, materialized on
  publication/rollback and filtered by the catalog; package-vs-CRM source is
  documented. PostgreSQL triggers reject `UPDATE` (including
  `QuerySet.update()`) on all snapshot tables; only empty→non-empty
  `catalog_hash` fill is allowed.
- Candidate retention: **superseded by owner approval 2026-12-04** (7 days
  from terminal transition; see the top section/OD-CANDIDATE-RETENTION-001).
  Historical record: no normative term in Appendix D, cleanup was disabled by
  default; configured purge was terminal-only, audited, idempotent, row-locked
  and skipped current/published/audited versions. Quota counts candidate runtime/assets
  roots with nested-root deduplication.
- Capability tokens are removed from nginx, Gunicorn and Django access logs;
  request IDs are preserved. The production nginx template must add the gate
  and log format in its own change (out of scope, documented).
- Independent review: code-reviewer **accept** (delta accept); security-auditor
  initially **reject** on a real nginx-normalization gate bypass and
  portal-host capability logging, then **delta accept** after fixes (the one
  new minor — mixed-case paths — was also fixed and tested). Technical review
  only; owner acceptance remains separate.
- Evidence: targeted selection **184 passed, exit 0**; full fresh-DB
  **1591 passed, 11 skipped, exit 0** (1602 collected);
  ruff/format, mypy 422, Django check, `makemigrations --check`, JS 47/47 and
  dev/e2e `nginx -t` passed locally; populated-DB upgrade rehearsal
  `UPGRADE_REHEARSAL_OK`; GitHub CI run **47103471099** on
  `f89e64cdd122092cd1b513f59c1ef9736180f311` — all five jobs **success**.
  A docs-only closeout commit follows; its exact-head CI is recorded in the
  final handoff.
- R-085/R-086 remain open/partial; owner lifecycle decisions remain approved
  2026-12-03; no owner acceptance or Production Ready claim. Part B stays
  proposed/not implemented. Report:
  `docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001_REPORT.md`.
  Next action: owner review/acceptance; no next task chosen.

## Published-game draft isolation — implemented 2026-12-03

- **Status: IMPLEMENTED — AWAITING INDEPENDENT REVIEW / OWNER ACCEPTANCE;
  not Production Ready.** `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001` (Part A)
  on branch `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`, exact base
  `957dd92608b2c0214ea91d4dae4ef4ce56191bea` (design branch/PR #9). Draft PR
  to be opened against the design branch; no merge/rebase/retarget.
- Version-scoped immutable snapshots + materialized active projection;
  `Game.current_version` remains the only authoritative pointer. Candidate
  imports for published/hidden/archived and identity-only new games; private
  candidate runtime/assets; signed preview/autotest tickets on a cookie-free
  `preview.<GAMES_DOMAIN>` origin; candidate state machine, conflicts, audited
  decisions; hidden/archived explicit reveal only. Direct draft/review imports
  also receive an immutable snapshot for later publication.
- Existing `publish_version()`/`rollback_version()` gates retained: validation,
  browser evidence, manual review, epoch, candidate readiness, conflicts and
  live override hash. `force` cannot bypass them. Legacy backfill creates full
  snapshot only for current version; legacy rollback fails closed.
- Part B is **not implemented**: no `GameScheduledPublication`, Beat schedule,
  claim/lease/reaper/retry, cancel UI or automatic `Game.publish_at`.
- `V_PUBLISHED_UPDATE_BLOCKED` no longer gates ordinary ZIP imports; the
  candidate workflow replaces the stopgap. All `PROP-LIFECYCLE-001…012` are
  owner-approved in `OWNER_DECISIONS.md` §E.
- Report/evidence:
  `docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001_REPORT.md`;
  runbook: `docs/runbook/publish_version.md`. Evidence: affected selection
  90 passed; full fresh-DB **1568 passed, 11 skipped, exit 0** (1579
  collected); ruff/format, mypy 421, migrations/check, JS and dev nginx `-t`
  passed. GitHub CI/browser E2E/staging/production not run. Independent code
  review and security delta: technical **accept** after fixes; owner
  product/legal acceptance pending. Next action: owner review; no next task
  chosen.

## CRM publish integration — completed 2026-11-29

- **Status: COMPLETED (technical); not owner-accepted.** `ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001`.
  A real-view test now drives ZIP upload → analysis/card/check → wizard publish
  v1 → public detail/play → game-card publish v2 → public detail/play →
  rollback v1 → public detail/play, then proves a post-publish upload is
  rejected by `V_PUBLISHED_UPDATE_BLOCKED` and a malformed ZIP by
  `V_ARCHIVE_BAD`.
- Evidence: targeted module **13/13**; full fresh-DB gate **1487 passed, 21
  skipped, 1 warning, exit 0, 1228.19 s**; ruff/format clean (560 files);
  mypy 414 files clean; JS 47/47; makemigrations no changes. Independent
  reviewer and security audits **ACCEPT** (minor wording/public-client notes
  fixed). No browser E2E is claimed; ZIP extraction uses the established
  inline worker fixture.
- Report: `docs/foundation/ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001_REPORT.md`.
- Next READY: `ARCADE-BACKUP-OFFSITE-001` (category A code portion); owner
  target/passphrase remain blocked category B.

## STRATEGIC CORRECTION — website first, AI HQ second

- **Owner directive 2026-11-29:** finish Breaktime Arcade as a complete,
  launch-ready game website first; AI Headquarters expansion is deferred until
  the website passes full QA, blockers are closed and the owner accepts it.
  AI HQ remains only the development/QA substrate needed for website work.
- The current website audit and ordered plan are in
  [`docs/status/WEBSITE_COMPLETION_MASTER_PLAN.md`](../status/WEBSITE_COMPLETION_MASTER_PLAN.md).
  Verdict: substantial dev/demo product, **not launch-complete**. P0 blockers
  include missing legal pages/consent, production stack/nginx/TLS/proxy
  parameters, backup/DR/monitoring, transactional email, published-game update
  and scheduled-publish workflow, launch catalogue/rights, and final
  current-HEAD/staging QA.
- The autonomous timer was paused during the audit to prevent it from
  consuming unrelated READY/R-074/R-075 tasks. It remains enabled and is
  re-enabled only after the website queue and the first safe task are chosen.
- `ARCADE-DEV-WORKER-HEALTH-001` completed in its original scope: the
  worker healthcheck now allows a realistic Celery control round trip
  (`-t 10`, 25 s timeout) and the worker is healthy. `make up` starts Beat
  (base `beat` plus dev-lite `manual` merge); Beat/worker are healthy, the
  backup task ran, `/readyz` is ready, and the three 5-minute tasks were
  observed — `rooms-expire` completed 40 expired/54 cleaned. Report:
  `docs/foundation/ARCADE-LIVE-BEAT-VERIFY-001_REPORT.md`.
- Source mode 600 caused a live 502 on `web`; modes were restored to 644 and
  `tests/unit/test_source_permissions.py` now guards readability. Missing or
  stale backups now fail `/readyz`.
- Public static content route `/<lang>/pages/<slug>/` and language-specific
  sitemap entries were implemented for the existing `ContentPage`
  model/template with tests; actual about/help/legal content still needs
  owner/CRM data and legal texts.
- Current-HEAD full fresh-DB gate: **1487 passed, 21 skipped, exit 0,
  1228.19 s**. The reuse-db gate retains two false failures from missing
  `i18n.0021` test data; this is a P2 test-infrastructure issue.
- `ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001` is completed with reviewer and
  security ACCEPT. Next category-A work `ARCADE-BACKUP-OFFSITE-001`
  (encrypted off-site backup code/tests; real target/passphrase remain
  owner-provided) is now **RUNNING** (timer-triggered at 21:45:28 MSK).
  Queue: **55 COMPLETED / 19 BLOCKED / 1 RUNNING**. No new AI HQ features,
  throttle experiments or automatic unrelated READY consumption while the
  website plan is active.

## Real logging handler failure — implemented 2026-11-29

- **Status: IMPLEMENTED (technical candidate); trusted sandbox checks, QA,
  independent review and security evidence are produced after handoff; not
  owner-accepted; R-075 remains OPEN; no production/staging or external alert
  claim.** `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001` (tests/docs only,
  dependency `f0589512`).
- Adds real logging sinks in
  `tests/unit/test_throttle_failopen_counter.py`: a real `logging.Handler`
  whose `emit` raises and a real `logging.Formatter` that raises (driven by a
  handler that does not swallow the failure). With `RedisError` forced, no
  exception escapes `allow_request`: fail-open returns `True`, fail-closed
  returns `False`, the exact `(scope, exception class, fail_closed)` counter
  increments by one, and the captured bounded event carries only
  `event`/`scope`/`error`/`fail_closed`/message with no raw
  IP/user/session/guest/exception text.
- A control proves the real sink failure escapes ordinary logging dispatch, so
  the guard tests are not vacuous; a restoration test proves handlers, level,
  `propagate`, `disabled` and global `logging.disable` are restored in
  `finally`. Existing mocked-logger tests are unchanged. No production code,
  rate, settings, permission, CSRF, CSP, fail-open, schema or alert change.
  Report: `docs/foundation/ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001_REPORT.md`.

## Command-subject HTTP 429 — implemented 2026-11-29

- **Status: IMPLEMENTED (technical candidate); trusted sandbox checks, QA,
  independent review and security evidence are produced after handoff; not
  owner-accepted; R-074 remains OPEN; no production/staging claim.**
  `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001` (tests/docs only,
  dependency `fe50b6c`).
- New integration test
  `tests/integration/test_live_rooms.py::test_room_command_subject_primary_http_429_and_retry_after`
  uses a real room member and the real `RoomCommandView`. After a real allowed
  command creates the subject key, the real `rooms_command` bucket (cap read
  from settings, 120/min) is filled; the next command returns HTTP 429,
  `E_RATE_LIMIT` and a `Retry-After` header.
- The bounded `room.throttle.rejected` event is asserted to have
  `scope=rooms_command`, `layer=subject`, `window`/`suppressed` only — no
  `retry_after` and no raw IP/user/session/guest identity. A different client
  IP still gets 429 (subject primary); the exact subject-denial counter is 2
  (second denial counted, log-suppressed), deterministic, cache cleaned in
  `finally`.
- `RoomLeaveView` shares the same subject and IP scope; leave's IP-layer 429
  was already covered. No rate/settings/permission/CSRF/CSP/fail-open/schema/
  alert change. Report:
  `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001_REPORT.md`.

## Live Room command-load replay — completed 2026-11-29

- **Status: COMPLETED (technical, `fe50b6c`, timer-triggered); trusted
  sandbox full pytest/ruff/mypy/makemigrations/JS exit 0; QA PASS;
  independent reviewer ACCEPT with no findings; independent security audit
  ACCEPT with four minor/informational findings; not owner-accepted.**
  `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001`.
- New deterministic event-driven replay
  (`tests/unit/test_room_command_throttle_load_replay.py`) drives the real
  `RoomSubjectRateThrottle` (`rooms_command`) and `RoomCommandIpRateThrottle`
  (`rooms_command_ip`) for one full 12-player room behind one IP; rates are
  read from settings, no polling loop.
- Measured offered/allowed/subject-429/IP-429: `round_phase_events`
  61/61/0/0; `ip_boundary_events` 1200/1200/0/0; `subject_cap_envelope`
  1440/1200/0/**240**. The 1200/min IP bucket binds before the 12 × 120/min
  subject caps above 100 commands/min/player average.
- Recommendation only — **no rate change**: `rooms_command_ip` minimum
  1440/min, prefer 1800/min (~25% headroom). Identity-free summary/telemetry;
  subject decision and fail-open policy unchanged; no schema/permission/CSRF/
  CSP/alert change. Actual HTTP 429/`Retry-After` remains covered by existing
  integration tests; command-subject HTTP coverage and multi-room command
  replay are separate READY tasks. Report:
  `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001_REPORT.md`.

## Fail-open logger guard — completed via timer 2026-11-29

- **Status: COMPLETED (technical, `f0589512`, timer-triggered); trusted
  sandbox full pytest/ruff/mypy/makemigrations/JS exit 0; QA PASS;
  independent reviewer ACCEPT (one minor); independent security audit
  ACCEPT (two minor and one informational); not owner-accepted; R-075
  remains OPEN.**
  `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001`.
- `contextlib.suppress(Exception)` now guards the rate-limited
  `logger.error` call, so a broken handler/formatter cannot escape
  `_record_throttle_failure` -> `allow_request` and turn a cache outage into a
  500. The exact failure counter and fail-open/fail-closed decisions are
  unchanged; logging stays outside the counter lock; `Exception` (not
  `BaseException`) preserves interrupt semantics.
- Two new tests inject a raising `logger.error`: fail-open returns `True` with
  exact counter delta 2; fail-closed returns `False` with delta 1; one bounded
  event, logging outside the lock, no raw identity/exception text.
- Report:
  `docs/foundation/ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001_REPORT.md`.

## Live Room throttle observability — completed 2026-11-29

- **Status: COMPLETED; trusted sandbox checks + QA PASS; independent reviewer
  ACCEPT with two minor findings; independent security review ACCEPT with no
  findings. Not owner-accepted, not Production Ready.**
  `ARCADE-ROOM-THROTTLE-OBSERVABILITY-001` (commit `504cd8b`).
- Identity-free `room.throttle.rejected` telemetry was later bounded by
  `ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001`; the current event carries
  `scope`/`layer`/`window`/`suppressed`, not `retry_after`. 429 `Retry-After`
  remains a response header. The original 1/2/3/4 × 12-player replay remains:
  1/2/3 rooms 0 false 429, 4 rooms 600/2400 (25%).
- Checks: full pytest exit 0, ruff check/format exit 0 (538 files), mypy exit
  0 (414 files), makemigrations no changes, JS 47/47; QA pass; reviewer accept.
- Recommendation only — limits unchanged: `rooms_read_ip` ≥2400/min (prefer
  3000), `rooms_command_ip` ≥1440/min (prefer 1800). No schema, permission,
  CSRF, CSP or fail-open change.
- Report: `docs/foundation/ARCADE-ROOM-THROTTLE-OBSERVABILITY-001_REPORT.md`.

## Fail-open counter — completed via timer 2026-11-29

- **Status: COMPLETED (technical, `92f212d`, timer-triggered); QA PASS;
  reviewer ACCEPT (3 minor); security audit ACCEPT (2 minor); not
  owner-accepted.** `ARCADE-THROTTLE-FAILOPEN-COUNTER-001`.
- Process-local lock-protected counter `(scope, exception class, fail_closed)`
  increments on every RedisError/OSError; existing 60s rate-limited
  `throttle.cache_failed` event retained with bounded fields. No raw IP/user/
  session/guest/exception text; fail-open/fail-closed decisions unchanged.
- Full pytest, ruff/format (539 files), mypy (414 files), makemigrations and
  JS 47/47 exit 0. No external alert is claimed;
  `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` remains BLOCKED.
- Report: `docs/foundation/ARCADE-THROTTLE-FAILOPEN-COUNTER-001_REPORT.md`.

## Bounded room-throttle logs — completed via timer 2026-11-29

- **Status: COMPLETED (technical, `1faf31c`, timer-triggered); QA PASS;
  reviewer ACCEPT (3 minor); security audit ACCEPT (3 minor); not
  owner-accepted.** `ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001`.
- Exact process-local counter `(scope, layer)`; at most one bounded
  `room.throttle.rejected` event per 60-second window with only
  `scope`/`layer`/`window`/`suppressed`; no identity/secrets. Full pytest,
  ruff/format (539 files), mypy (414), makemigrations and JS 47/47 exit 0.
- Report: `docs/foundation/ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001_REPORT.md`.

## Fail-open counter hardening — completed via timer 2026-11-29

- **Status: COMPLETED (technical, `b3b1e75`, timer-triggered); QA PASS;
  reviewer ACCEPT; security audit ACCEPT (3 minor); not owner-accepted.**
  `ARCADE-THROTTLE-FAILOPEN-HARDENING-001`.
- 60s log rate-limit timestamp moved under the counter lock; OSError and
  32-thread concurrency tests; `error` whitelist convention documented. Full
  pytest/ruff/mypy/makemigrations/JS exit 0; fail-open/rates unchanged.
- Report: `docs/foundation/ARCADE-THROTTLE-FAILOPEN-HARDENING-001_REPORT.md`.

## READY queue for R-074/R-075 — expanded 2026-11-29

- Queue after the timer cycles: **3 READY / 15 BLOCKED / 50 COMPLETED**.
  Both original READY tasks are now COMPLETED:
  `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001` (`fe50b6c`) and
  `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001` (`f0589512`).
- New READY safety tasks (tests/docs only; no rates, product policy,
  permissions, secrets or production infrastructure):
  - `ARCADE-ROOM-THROTTLE-COMMAND-MULTI-ROOM-001` — deterministic 2/3-room
    command replay behind one IP; exact aggregate counts; recommendation only.
  - `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001` — actual HTTP 429 and
    `Retry-After` coverage for the `rooms_command` subject bucket, including
    different-IP bypass and identity-free telemetry.
  - `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001` — real logging
    `Handler`/`Formatter` failure test, complementing the mocked-logger guard.
- BLOCKED: `ARCADE-PRODUCTION-PROXY-TRUST-001` (missing production topology
  and trusted-proxy parameters) and `ARCADE-THROTTLE-FAILOPEN-MONITORING-001`
  (missing Sentry DSN/alert destination/owner). No external alert is claimed.
- Creating a task is not completion: no task is accepted yet; require
  orchestrator checks, QA and independent review evidence. R-074 and R-075
  remain **OPEN**; no rate change or production claim is made.

## AI HQ WSL timer — activation 2026-11-29

- **Status: timer enabled/active with OnCalendar; real timer-triggered runs
  observed and next elapse provided by the calendar schedule. WSL must be
  running; autonomy is confirmed for timer-triggered execution, not for
  production readiness.**
- After local `main` integration, one bounded service run completed
  `ARCADE-ROOM-THROTTLE-OBSERVABILITY-001` (QA pass, reviewer/security accept).
  The timer then triggered real service runs at **13:20:24** and **13:39:58**
  MSK; the second run completed `ARCADE-THROTTLE-FAILOPEN-COUNTER-001`
  (`92f212d`, QA pass/reviewer accept). The first attempt failed pytest and
  retried with a corrected candidate.
- Later actual timer-triggered runs: **15:00:24** MSK started the service and
  completed `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001` at **15:23:46**;
  **15:29:13** started the next service (the `15:30` calendar slot fired
  inside the 1-minute `AccuracySec`) and completed
  `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001` at **15:47:33**. There was no
  separate `15:30` start because the service was still running; WSL was not
  suspended.
- Immediately after that service exited, systemd fired a catch-up run at
  **15:47:38**; the queue had no READY task, so the run entered the
  empty-queue architect path. The timer was stopped at **15:48:29** and that
  unfinished run was stopped at **15:50:28** for the documentation/registry
  integration. The closeout commit `b127409` was pushed to the feature branch;
  the timer was re-enabled at **15:57:13** and showed
  `ActiveState=active`, `SubState=waiting`, `NextElapse=16:00:00 MSK`. It was
  paused again at 15:57:24 only to record this evidence, then re-enabled.
  This is a maintenance pause, not a schedule change.
- Enabling the original timer produced `SubState=elapsed` with
  `NextElapse=infinity`: `OnBootSec`/`OnUnitActiveSec` were already in the
  past, so the timer would not fire. The canonical timer now also has
  `OnCalendar=*-*-* *:00,30:00`; `daemon-reload` and a restart are required.
- Earlier root cause: at diagnosis `~/.config/systemd/user` contained only the
  service symlink; `is-enabled` returned `No such file or directory`. A
  manually started timer had run every 30 min (06:07–10:08) and was stopped at
  10:17; it was not persistently linked/enabled. Added
  `autonomy/vps/wsl/install.sh` (idempotent, links both units, refuses
  unrelated files, checks unit/dir ownership and group/other-writable bits,
  daemon-reload, no enable/start); ran it. WSL package unit tests: 13 passed;
  ruff clean. Security audit: ACCEPT with minors M2–M4; M2 mode-bit checks
  (`find -perm /022`) implemented, M3 env 0600 documented, M4 monotonic-timer
  caveat documented. Independent code review initially rejected the invalid
  `-o`/`-g` permission test; after the fix — delta **ACCEPT**.
- Service `failed` cause: `autonomy.orchestrator._assert_main_clean` requires a
  clean `main`; the earlier repo state was the feature branch, so the unit
  exited 2. ExecStart (`.venv/bin/python`, import), `claude` 2.1.332 on the
  unit PATH, `~/.config/ba/deepseek.env` (0600), unit ownership/permissions and
  `systemd-analyze --user verify` were checked; the unit itself is valid.
- The previous timer runs were failures, not evidence of a working heartbeat.
  Do not claim autonomy until a real timer-triggered service run is observed;
  `reset-failed`/`linked`/`Result=success` are not proof.

## Live Room secondary throttling — 2026-11-29

- **Status: TECHNICALLY ACCEPTED FOR DEVELOPMENT (owner 2026-11-29) / NOT
  PRODUCTION READY / FINAL OWNER ACCEPTANCE OPEN; R-074/R-075 open.**
  `ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001`, base `fc2397d`.
- R-059: room `read`, `command` and `leave` now have IP-secondary buckets
  (`rooms_read_ip` 1800/min, `rooms_command_ip` 1200/min) while the subject
  buckets stay primary; create/join keep `rooms_ip` 300/hour. `leave` shares
  the command IP bucket.
- `ready` now requires a JSON boolean; `"false"`, `"true"`, `0`, `1`, `null`
  return `E_INVALID_PAYLOAD` and do not change readiness.
- Checks: 5 new targeted tests; live-room integration set **62 passed**;
  ruff/format/mypy/makemigrations clean; full fresh-DB gate **1462 tests:
  1441 passed, 21 skipped, 0 failed/errors, exit 0, 1656.27 s**; isolated
  live-room browser E2E **4 passed, exit 0, 340.01 s**; code review and
  security audit **ACCEPT**.
- R-074/R-075 check: cartridge polls every 1200 ms (50 reads/min/player,
  600/min per 12-player room); `rooms_read_ip` 1800/min supports exactly
  **3** full rooms per IP, 4+ rooms need 2400/min and would get false 429s;
  1799/1800 boundary and fail-open read+command tests pass. Production
  `infra/nginx/prod.conf.j2` is a 0-byte placeholder; no fail-open alert.
  Both risks remain open; report
  `docs/foundation/ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001_R074_R075_VERIFICATION.md`.
- Risks: bets remain owner decision; GET `read_room` presence/sweep and
  per-phase timeout remain; R-074/R-075 are not closed and the task is not
  production-ready.

## Card experience and LR-3 option B — 2026-11-29

- **Status: ACCEPTED (owner product acceptance 2026-11-29); technical
  evidence: independent code review and security audit ACCEPT.**
- Recovery: the WSL host shut down with card work uncommitted. The branch was
  level with origin at `f067f44`; seven modified and six new files were
  preserved unchanged in recovery checkpoint `3dbca57`; final code HEAD
  `37df8d7` (docs closeout follows). No reset, clean,
  rebase, force push, worktree or unknown-file deletion. Autonomy state had no
  active task; two orchestrator runs were blocked by its `main`-only guard.
  Timer off; PR #1, `main` and the review branch were not changed.
- Delivered: 16:9 cover/placeholder, direct Play CTA, 120-character clamp,
  §2.8 duration labels (`i18n.0021`), genres immediately after the hero,
  EN/RU, responsive 360/390/768/1280/1440 and six real screenshots.
- LR-3 option B: disposable `ba-e2e` project with separate DB/Redis/volumes,
  loopback ports 8543/8001/8026, real import/publish of both current-source
  games; the unchanged host-loss test passes in the isolated suite.
- Checks: targeted integration 103 + clamp/alt; card browser 15/15 in 189 s;
  full isolated E2E **59 passed, exit 0, 959.51 s**; fresh-DB gate
  **1454 passed, 21 skipped, exit 0, 990.25 s**; ruff, format, mypy,
  makemigrations clean; post-run isolated surface exactly the two canonical
  published games.
- Review: code reviewer and security auditor — **ACCEPT**; residuals
  R-071/R-072/R-073 documented.
- Next: owner product acceptance of cover/CTA/clamp/duration/hierarchy;
  staging-like browser run optional. No push to `main`, PR #1 change, deploy or
  timer activation.

## Public platform acceptance stage — 2026-11-28/29

- **Status: technical package complete; independent QA verdict pending; owner
  decisions pending.** `ARCADE-PUBLIC-PLATFORM-ACCEPTANCE-STAGE-001`, branch
  `feature/ARCADE-HOME-DISCOVERY-001`, starting HEAD `cabd588`, final code HEAD
  `705d262`; docs closeout follows.
- Dev catalog hygiene: 15 `e2ecrm*` rows (3 published), the test-only
  `probe`, archived test versions and 16 test runtime directories were cleaned;
  published catalog is exactly `whos_undercover` and
  `whos_undercover_live`. The final E2E exposed a leaked public `e2ecrm` genre
  and three empty runtime parents from the CRM fixture; they were cleaned and
  the fixture now resets/deletes the genre, removes the empty parent and fails
  loudly (`705d262`). Genres are `['casual']`; every sitemap has 5 URLs.
- E2E fixtures: shared compose helper fails fast on missing Docker/container/
  timeout; throttle reset is checked; `seed_live_room` partial state and
  repeated cleanup are covered; probe module owns its lifecycle; CRM cleanup
  owns genre/runtime. Targeted CRM 4/4, probe 6/6, catalog 11/11.
- SEO: live HTTP/DOM audit in
  `docs/foundation/ARCADE-SEO-TECH-ACCEPTANCE-001_REPORT.md`; technical PASS
  with filtered/search indexing, play-shell noindex, auth pages and
  empty-genre sitemap policy as owner observations. The empty-genre risk was
  observed via the fixture leak and fixed at fixture level; sitemap policy was
  not changed.
- Visual: `ARCADE-PUBLIC-CATALOG-VISUAL-ACCEPTANCE_REPORT.md`; P0 card cover
  and Play CTA gaps recorded, no redesign applied.
- LR-3: `ARCADE-LR3-E2E-DECISION_PACKAGE.md` recommends fresh isolated runtime
  (B) over a test-only room allowlist (A); not implemented without owner.
- Residuals: repeated tag params capped at 32; duplicate reset reduced to one
  action; supported_languages seq scan and `_ui_string` query counts measured,
  no index/migration without owner approval.
- Final verification at `705d262`: fresh-DB gate 1 **1424 passed, 20 skipped,
  1 warning, 1375.06 s, exit 0**; gate 2 **1424 passed, 20 skipped, 1 warning,
  1461.34 s, exit 0**; full browser E2E **43 passed, 1 failed (LR-3 host-loss)
  in 923.96 s — not an overall PASS**; SEO live checks clean; lint 551 files
  formatted; mypy 413 files no issues; Django check no issues, no migrations;
  stack core healthy with the separate `worker` container unhealthy
  (pre-existing, independent). Code reviewer **ACCEPT** at `705d262`; security
  **ACCEPT WITH RESERVATIONS** at `dab81d3` (dev-only notes; `705d262` is
  test-only teardown); independent QA **PASS WITH RESERVATIONS** at `705d262`
  (50/50 targeted unit+integration, 11/11 targeted browser E2E, clean public
  surface after tests; CRM teardown re-run depth and pre-existing dev
  `/readyz`/worker notes). Product acceptance owner-level.

## Catalog reliability and discovery stage — 2026-11-28

- **Status: technical closeout in progress; product acceptance pending.**
  `ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001` on
  `feature/ARCADE-HOME-DISCOVERY-001`, base `d074b4e`.
- Code/test commits: `58b6ca4`, `9deb6b4`, `e06307c`, `1d4ac64`, `8849dee`,
  `03e709d`; a docs-only closeout commit follows. No PR, no merge to `main`,
  no PR #1 change.
- Reliability root cause: the WSL host clock steps backward; step-up now has a
  bounded clock-skew tolerance and session activation boundary tests freeze
  the service clock. Two full fresh-DB gates at `d074b4e` were green
  (`1409 passed, 19 skipped`, exit 0).
- Catalog vertical: game-language filter via effective supported languages,
  combined filters/sort/pagination/HTMX state, explicit empty states, popular
  suggestions that respect filters, query-preserving canonical/hreflang,
  localized EN/RU filter/card/detail/error/rating/leaderboard strings, 360px
  header wrap and hardened local language-path overrides.
- Full integration suite after fixes: exit 0 (expected skips). Two consecutive
  final fresh-DB gates: gate 1 **1418 passed, 20 skipped, 1 warning, 1021.97 s,
  exit 0**; gate 2 **1418 passed, 20 skipped, 1 warning, 867.18 s, exit 0**.
- Full browser E2E (final HEAD): **43 passed, 1 failed in 724.90 s** — pre-existing LR-3 host-loss test
  with the stale published dev runtime; current-source republish is rejected
  by `V_PUBLISHED_UPDATE_BLOCKED` and a disposable id is rejected by the
  static `LIVE_ROOM_GAMES` allowlist. No 44/44 claim and no bypass.
- Independent code reviewer: **ACCEPT WITH RESERVATIONS**, no blockers; its
  genre-page hreflang/query reservation was fixed in `03e709d` and re-checked
  closed. Independent security auditor: **ACCEPT**; its control-character
  reservation was fixed in `8849dee` and re-checked closed. Independent QA:
  **PASS WITH RESERVATIONS** — targeted integration 168/168 exit 0, targeted
  browser 11/11, cleanup verified; the leftover disposable dev game was
  archived and screenshots recaptured. Product acceptance remains owner-level.

## Genre discovery milestone — 2026-11-28

- **Status: Partial** — code/test closeout done; full fresh-DB gate is not
  green and remains a test-stability residual.
- `ARCADE-GENRE-DISCOVERY-STAGE-001` on
  `feature/ARCADE-HOME-DISCOVERY-001`, based on baseline `fb2b45f`.
  Implementation commits: `9f30113`, `3e39a5f`, `4f461e8`, `901cdc7`.
  Acceptance closeout code commit: `b2309a7`; this docs-only commit follows
  it.
- Home links localized genres to genre pages; genre pages render description,
  count, sort, breadcrumb, image/alt and canonical/hreflang/JSON-LD.
- Acceptance closeout adds the full EN/RU real-browser journey
  home → genre → card → detail → play/runtime with disposable fixtures,
  query-preserving cross-language 301/canonical regressions and ambiguous
  same-slug resolution with a same-genre language switcher.
- Genre browser E2E (`BA_E2E=1`): **2 passed (en, ru), ~46 s**; nginx logs show
  both generated runtime requests 200, the served script executed, and cleanup
  left zero fixture genres/runtime dirs; archived Game rows remain by design.
- Full local browser suite: **37 passed, 1 failed**. The failure is the
  pre-existing LR-3 host-loss test (`#claim-host` timeout, R-060 stale local
  runtime), not genre discovery; all other E2E scenarios passed.
- Two full fresh-DB runs each ended with **1405 passed, 19 skipped, 1 failed**
  and a different test outside this diff: CRM rating restore in run 1,
  GameSession activation expiry in run 2. Both pass in isolation; the full
  gate is **not green**. Independent reviewer **ACCEPT**; independent QA
  **PASS WITH RESERVATIONS** (six-file targeted 97 passed; both full-gate
  failures pass in isolation/modules; new E2E 2/2).
- Dev-lite was restored from a host-side source-permission failure
  (`PermissionError`/nginx 502) without content changes; migrations
  `i18n.0014`–`0016` applied and both health endpoints returned 200.
- No feature PR or hosted CI is claimed; PR #1 was not modified. Product
  acceptance remains owner-level.

## Product completion mode — 2026-11-28

- ChatGPT follow-up fixes are implemented on
  `review/platform-integration-baseline-20261128`:
  heartbeat preflight (`fc00333`, `5bc8a81`), post-commit password-reset
  delivery (`b6cb1d1`), CRM E2E teardown/ZIP checks (`ba36d8e`,
  `636259f`) and CI-scope Makefile lint (`3716d52`).
- Final fresh-database local regression: **1395 passed, 18 skipped, 1 warning,
  88.29% coverage, 800.89 s, exit 0** at `636259f`. Independent code review
  ACCEPT after the game-delete invariant fix; independent QA PASS for the
  code/delta and targeted tests.
- Review branch HEAD `e7b1b0e`; PR #1 is Draft/open/unmerged. CI #174
  (`46126028661`) completed **success**: GitHub Python **1406 passed,
  8 skipped**, coverage **88.32%**, Browser E2E **36 passed in 321.37 s**;
  `quality`, `frontend`, `e2e`, `image` and `django-next` are green.
- Local vs GitHub counts: the dev-lite `web` container lacks `git`, so ten
  tests skip locally (nine autonomy-worktree tests plus one devcontrol test)
  while GitHub runs them. The local full run predates test-only `21beb4b`;
  comparable local is 1396/18 vs CI 1406/8. This is an environment
  difference, not a failure.
- PR #1 remains Draft/open/unmerged; no product acceptance claimed. A
  docs-only commit follows the code/test HEAD; no CI result is claimed for
  that docs commit.

### Baseline history (99cb379)

- Owner switched development to large product blocks. Autonomous task
  selection is paused: `ba-autonomy-orchestrator.timer` is stopped
  (it was already inactive; no active cycle was interrupted). The active
  `ARCADE-CATALOG-GAME-TAXONOMY-001` cycle completed naturally at 09:01 MSK;
  the service is inactive.
- Actual local `main` is `b035720`, **9 commits ahead** of `origin/main`
  (`b59cc12`): the eight forensic-audit commits plus
  `ARCADE-CATALOG-GAME-TAXONOMY-001`. No reset, clean, stash drop or
  worktree deletion was performed.
- Platform Integration Baseline review branch:
  `review/platform-integration-baseline-20261128`; it adds `721fedc`
  (formatting-only fix in `autonomy/orchestrator.py`). Local `main` is not
  merged into it and no merge to `main` has been made.
- Initial Platform Integration Baseline at `99cb379`: CI-scope checks and
  full Python regression green (**1387 passed, 18 skipped, 1108.54 s**,
  `--reuse-db`), independent review/QA accepted the static evidence; the
  later ChatGPT follow-up supersedes those results with the fresh-database
  run above. Browser E2E was not run locally because the pre-existing
  dev-lite web service is unhealthy. Timer remains stopped; no next product
  block starts without owner instruction.

## Autonomous timer activated (2026-11-27)

- `ba-autonomy-orchestrator.timer` **enabled and active (waiting)** since
  17:52:58 MSK; schedule `OnBootSec=5min`, `OnUnitActiveSec=30min`,
  `AccuracySec=1min`, `Persistent=true`; next activation **18:22:56 MSK**.
- Service: `Type=oneshot`, `--max-tasks 1`, `RUN_LOCK` via `flock`,
  `recover_running`, journal/events/report; QA and Reviewer remain
  mandatory. READY=0 does not spin: one bounded architect/propose run per
  timer activation, then next 30-min slot.
- Control cycle before enable completed `ARCADE-RESTORE-CHECK-SERIALIZE-001`
  (`e84c90e`, advisory lock; QA/Reviewer accept). First timer-triggered cycle
  completed `ARCADE-RATINGS-RECALC-QUERIES-001` (`6719929`, single GROUP BY;
  QA/Reviewer accept).
- SEO acceptance candidate `b47f240` blocked: full pytest regression
  `test_unknown_language_prefix_is_404` sees new custom 404 `lang-menu`;
  exact cause retained, not bypassed. Queue now **BLOCKED 5, COMPLETED 33,
  READY 1**; next READY `ARCADE-PLAYER-RESTART-CONTROL-001`.
- Timer logs: `journalctl --user -u ba-autonomy-orchestrator.service`;
  event/report paths in `.autonomy/events.jsonl`,
  `.autonomy/reports/last_run_report.json`.

## CRM browser E2E (2026-11-27)

- **ARCADE-CRM-E2E-001** — **COMPLETED / QA PASS / REVIEWER ACCEPT**
  (`0eca6a0`): host Playwright suite для staff login + 2FA, dashboard,
  games list/card/versions, step-up, complaint resolve и audit log.
  Host CRM E2E **2/2**; без `BA_E2E` — module-level clean skip.
- `make lint` — 516 formatted; `make types` — 412; standard suite
  **1366 passed / 17 skipped**. Full local `make e2e` остаётся 31/1 из-за
  unrelated LR-3 stale published runtime; CRM acceptance не блокируется,
  skip/маскировки нет.
- Autonomy cycle сначала упал на `ruff format` нового теста; файл
  отформатирован и проверен вручную, затем независимые QA/Reviewer
  приняли `0eca6a0`. Reviewer сначала ошибочно принял Python 3.14 PEP 758
  `except A, B:` за Python-2 синтаксис; после проверки вердикт исправлен
  на ACCEPT.
- Evidence:
  `.autonomy/evidence/crm-e2e-001-evidence-2026-11-27.json`,
  `qa-independent-crm-e2e-001-2026-11-27.json`,
  `reviewer-independent-crm-e2e-001-2026-11-27.json`,
  `crm-e2e-001-integration-evidence-2026-11-27.json`.
  Report: `docs/foundation/ARCADE-CRM-E2E-001_REPORT.md`.

## Accounts browser E2E (2026-11-27)

- **ARCADE-ACCOUNTS-E2E-002** — **COMPLETED / QA PASS / REVIEWER
  ACCEPT** (`5442127`): export download, password change, deletion
  request/cancel, staff 2FA enrollment/verify/disable added to host
  Playwright runner. Accounts E2E **5/5**; baseline shell/account
  scenarios **13/13**; standard suite **1366 passed / 17 skipped**.
- Full local `make e2e`: **31 passed, 1 failed**. The only failure is the
  later LR-3 `test_host_loss...`: published `whos_undercover_live` dev
  runtime lacks `#claim-host`; reseed is rejected by
  `V_VERSION_DUP`/`V_PUBLISHED_UPDATE_BLOCKED`. It is outside the
  baseline 13, not skipped or masked; follow-up requires runtime
  republish/fresh DB.
- Evidence:
  `.autonomy/evidence/accounts-e2e-002-evidence-2026-11-27.json`,
  `qa-independent-accounts-e2e-002-2026-11-27.json`,
  `reviewer-independent-accounts-e2e-002-2026-11-27.json`,
  `accounts-e2e-002-integration-evidence-2026-11-27.json`.
  Report: `docs/foundation/ARCADE-ACCOUNTS-E2E-002_REPORT.md`.

## Player start-error i18n (2026-11-27)

- **ARCADE-PLAYER-ERROR-I18N-001** — **COMPLETED / QA PASS /
  REVIEWER ACCEPT**; product acceptance owner. Play page injects
  `{% ba_t 'gameplay.start_error' %}` through `data-start-error`;
  `player.js` uses it as the fallback with no hardcoded Russian.
  Migration `0013` seeds published en/ru rows; other active locales use the
  English fallback and the coverage badge remains truthful.
- Product candidate: `e0c6230` (tree `874631d`); operational evidence fix:
  `8d55edc`; integration merge: `377fa6f`. Candidate and fix remain
  separate commits; no history rewrite.
- Integrated trusted checks: pytest, `makemigrations-check`
  (`python manage.py makemigrations --check --dry-run` → `No changes
  detected`), ruff (515 formatted), mypy (412), js (47/47) — all exit 0.
  Independent QA pass; Reviewer ACCEPT (only three non-blocking minors).
- Evidence: `.autonomy/evidence/qa-independent-player-i18n-2026-11-27.json`,
  `.autonomy/evidence/reviewer-independent-player-i18n-2026-11-27.json`,
  `.autonomy/evidence/player-i18n-integration-evidence-2026-11-27.json`.
- Task status changed through `StateStore.transition`; previous QA failure
  history remains in `last_error`/`qa_failures`.

## Email reset race + sandbox checks (2026-11-27)

- **ARCADE-EMAIL-RESET-RACE-001** — **COMPLETED / CODE REVIEW ACCEPT /
  SECURITY REVIEW ACCEPT / SANDBOX FULL SUITE GREEN**; product acceptance
  owner. `_update_email` и POST `password_reset_confirm` сериализуются на
  `User.objects.select_for_update()`; email-change notice отправляется после
  коммита. Коммиты `401df05` + `11ea832`; новый race suite **4/4**.
- **AUTONOMY-SANDBOX-CHECKS-001** (`71177d2`) — trusted sandbox не копировал
  `ruff.toml`/`mypy.ini`, поэтому два первых запуска задачи падали на
  environment-конфигурации (ruff: 430 ошибок defaults; затем 4 ошибки
  `.claude/hooks` вне `make lint`). Конфигурации добавлены, sandbox ruff
  приведён к `make lint`; review ACCEPT.
- Полный sandbox suite: **1359 passed, 11 skipped, exit 0**
  (1370 collected). Ruff: **515 formatted**; mypy: **412**; `make lint/types`
  на main clean. Без schema/migrations.
- Bounded-run после `resume` дошёл до кандидата, но упал на двух новых
  race-тестах: `force_login` в потоке email-change блокировался на
  `update_last_login` о lock reset-confirm. Тест исправлен аутентификацией
  до старта конкурирующей транзакции; кандидат принят технически.
- **ARCADE-RATINGS-OFFSET-001** — **COMPLETED / CLEAN BOUNDED-RUN /
  QA+REVIEWER ACCEPT** (`cef14b5`): `recalculate_ratings --offset`,
  детерминированные pk-страницы, тесты offset/limit и invalid offset.
  Orchestrator run завершился `status=completed`; service `Result=success`;
  queue COMPLETED 28. Это подтверждает end-to-end autonomy-loop (developer
  Flash, QA/reviewer Pro) после починки trusted sandbox.
- `ARCADE-SUBMIT-RESTART-CLEANUP-001` — **BLOCKED /
  PROTECTED_PATH_SCOPE**: developer предложил менять `sdk/1.1.0/ba-sdk.js`;
  `sdk/` защищён и требует решения владельца. Задача не обходилась.
- **Gate verification:** `autonomy pause` → `autonomy run --max-tasks 1`
  вернул `status=paused`, `OWNER_ACTION_REQUIRED`, без claim/current;
  очередь не изменилась; gate затем очищен через `resume`.
- Full suite на merged main: **1363 passed, 17 skipped, exit 0**
  (666.30 s); ruff 515 formatted, mypy 412. Main запушен в origin
  (`dcc6070`); CI run не проверен из этой среды (`gh` отсутствует).
- **Timer остаётся OFF:** `systemctl --user enable --now
  ba-autonomy-orchestrator.timer` заблокирован auto-mode permission
  harness; владельцу нужно выполнить команду вручную. Отчёты:
  `docs/foundation/AUTONOMY_SANDBOX_CHECKS_FIX.md`,
  `docs/foundation/ARCADE-EMAIL-RESET-RACE-001_REPORT.md`.

## Product vision mapping (2026-11-26)

- Новые требования владельца сопоставлены с текущей архитектурой:
  `docs/foundation/OWNER_PRODUCT_VISION_MAPPING_2026-11-26.md`.
- Текущий план не переориентирован. Уже есть гостевой запуск, каталог,
  профиль/рекорды, per-game ratings, i18n, ZIP/SDK/Host Bridge, базовая
  SEO-инфраструктура.
- Future-only пункты (avatar/site rating/collections/social/ads/SEO
  analytics/AI factory) добавлены в BACKLOG как DEFERRED; минимальный
  SEO-acceptance — `ARCADE-SEO-TECH-ACCEPTANCE-001` (audit only, не начат).
  Mass/low-quality SEO pages и game factory сейчас не создаются.

## Owner checkpoint & notifications (2026-11-26)

`AUTONOMY-CHECKPOINT-001` — **IMPLEMENTED / CODE+SECURITY REVIEW ACCEPT /
FULL GATE GREEN / CI #163 SUCCESS**; timer OFF.
- `OWNER_ACTION_REQUIRED` gate отдельно от STOP; `pause/checkpoint/
  resume/status`; проверка до claim/каждого model-call/merge; malformed
  gate fail-closed; STOP приоритетнее.
- Статусы `RUNNING/WAITING_FOR_NEXT_RUN/PAUSED_FOR_OWNER/
  MILESTONE_COMPLETED/BLOCKED/STOPPED_ERROR` + `STOPPED`; RUNNING только
  по flock+PID; systemd/timer/next-run/log paths.
- Windows toast best-effort для pause/milestone/critical; sanitized 0600
  `.autonomy/reports/last_run_report.json`; Telegram paused/milestone.
- Focused **28 passed**; autonomy/control suite pass; full gate
  **1355 passed, 17 skipped, exit 0**; ruff/mypy clean (412); real
  pause/status/resume и toast; CI **#163 success**.
- Отчёт: `docs/foundation/AUTONOMY_CHECKPOINT_POLICY_REPORT.md`.

## Autonomy heartbeat (2026-11-26)

- Owner approved 30-минутный WSL systemd user timer для существующего
  `autonomy.orchestrator` (Pro architect/reviewer + Flash developer/QA,
  текущие лимиты). Units `autonomy/vps/wsl/*` связаны в
  `~/.config/systemd/user`; `daemon-reload` выполнен.
- **Timer НЕ включён.** Текущий credential file система принимает;
  bounded-run использовал architect `deepseek-v4-pro` и developer
  `deepseek-flash[1m]`. После исправления trusted sandbox задача
  `ARCADE-EMAIL-RESET-RACE-001` технически завершена; повторный bounded-run
  для проверки autonomy-loop и gate ещё required.
- `ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic`; историческая
  journal-запись с секретом относится к старому `export`-файлу; в Git
  секрет не попал. WSL должен быть запущен; Windows/WSL autostart не
  настраивался.
- **Статус:** PARTIAL / AUTH VERIFIED / TIMER OFF; owner review перед
  включением timer и успешный bounded-run обязательны.
  `docs/tasks/AUTONOMY-CONTINUATION-001_PLAN.md`,
  `docs/status/BACKLOG.md`.

## Player submit/restart hardening (2026-11-26)

- **ARCADE-SUBMIT-RESTART-HARDENING-001** (`80eabad`): exit отменяет
  queued `newSession` и закрывает replacement, созданный в гонке;
  `HostBridge.markExited()` делает `exited` терминальным
  (`sendResult`/`sendSession` не переоткрывают); boundary submit
  получает `E_SESSION_FINISHED` вместо silent drop; redundant
  `setSession` удалён.
- **Проверки:** JS **45/45**, `check:js` clean, player/SDK contracts
  **15 passed**; exact-commit CI **#159** (`80eabad`) — **success**
  (quality, frontend, e2e, image, django-next), включая full Python gate:
  https://github.com/ElkinVA/breaktime-arcade/actions/runs/45837754405
- **Статус:** COMPLETED / CODE-REVIEW ACCEPT + DELTA ACCEPT / CI #159
  SUCCESS. Остатки: duplicate close (idempotent 204), exit-during-create
  test gap, `E_SESSION_FINISHED` часто гасится SDK `cancelPending`, 30-s
  heartbeat после exit. Browser E2E/staging NOT TESTED; продуктовая
  приёмка владельца.

## Live Room LR-3 (2026-11-26)

- **Idempotency:** `RoomCreateRequest` + migration `0002`; SDK 1.2 create
  `requestId`, host bridge, `live.js`; atomic room/member/request create;
  same subject+payload replay, different subject/payload 409, deleted
  room 410, expired record 409; TTL 7 дней; anonymous cookie-loss key не
  является access token.
- **Races:** 12 PostgreSQL concurrency tests; найден и исправлен
  `read_room` vs cleanup race (`Room.DoesNotExist` → `E_ROOM_NOT_FOUND`).
- **Load/recovery/host-loss:** load baseline и бюджеты в
  `docs/foundation/LIVE_ROOM_LR3_LOAD_BASELINE.md`; restart и повторный
  Celery expire в `LIVE_ROOM_LR3_RECOVERY.md`; `#claim-host` + real
  125-s browser E2E (4 contexts) в committed test. Локальный host-loss
  **NOT VERIFIED**: published dev runtime старше source, in-container
  topology без nginx, ad-hoc current-source прогон упёрся в 30/30
  `sessions` throttle. Exact-commit CI **#157** (fresh DB +
  `make undercover-live-seed`) e2e job **success**, включая host-loss.
- **Observability:** safe structured events; 4 negative log-redaction
  tests; unknown command names сворачиваются в `other`.
- **Reviews/QA:** code-reviewer ACCEPT (must-fix race assertion fixed;
  delta ACCEPT), security-auditor ACCEPT (M1 residual), QA PASS WITH
  RESERVATIONS; 32 targeted + 26 existing/guard executed, load point
  reproduced.
- **Evidence:** idempotency 13, races 12, observability 4, recovery 3,
  Live Room 25, loadtest guard 1; JS 40/40; ruff/mypy clean; full gate
  **1324 passed, 17 skipped, exit 0** (640.78 s). Exact-commit CI run
  **#157** на `e3c9d21` — **success** (quality, frontend, e2e, image,
  django-next), e2e включает host-loss:
  `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45828666386`.
  LR-3 технически подтверждён, но **product acceptance владельца
  остаётся**, Live Room не production-ready.

## Live Room LR-2b + CI restore (2026-11-26)

- **CI Stage 1:** commit **`f89ece6`** восстановил Landlock-доступ к
  interpreter roots и тестовый `checks_runner`; GitHub Actions run
  **#154** на этом коммите завершился success (quality, frontend, e2e,
  image, django-next):
  `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45786462804`.
- **LR-2b:** новый картридж `games-src/whos_undercover_live` 1.0.0
  (SDK `^1.2`): create/join по коду, lobby readiness, приватный reveal,
  clues, secret vote, tie, Mr. White guess, final reveal/replay,
  reconnect, stale retry с тем же requestId (до трёх коллизий), en/ru +
  fallback-бейдж, server-side `E_BALANCE`/`E_UNDERCOVER`/`E_PLAYERS`.
- **E2E:** три Playwright-сценария с 4–5 независимыми browser contexts:
  civilian win + replay, истинная ничья 2:2 + раунд 2, Mr. White крадёт
  игру; проверяется отсутствие чужих слов на reveal screen.
- **Проверки:** rooms integration **25 passed**; package **5 passed**;
  browser **3 passed** (финальный source-harness — 3 passed); JS **40/40**;
  full Python gate **1291 passed, 17 skipped, exit 0 (814 s)**;
  ruff/format clean; mypy clean (406). Code commit пакета — **`2c9d8f7`**.
- **Independent review:** code-reviewer ACCEPT (critical Mr. White input
  bug найден и исправлен; tie-сценарий исправлен); security-auditor ACCEPT
  без must-fix; delta-подтверждение — в отчёте
  `docs/foundation/UNDERCOVER_LIVE_LR2B_REPORT.md`.
- **CI exact commit:** code commit **`2c9d8f7`**; GitHub Actions run
  **#155** `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45801918631`
  — **completed success** (quality, frontend, e2e, image, django-next).
- **Модели:** Flash `deepseek-flash[1m]` — реализация/тесты; Pro
  `code-reviewer`/`security-auditor` (`deepseek-v4-pro`, text-only) —
  независимые проверки.
- **Остатки:** LR-3 load/crash/observability; host-loss E2E с реальным
  120-секундным окном; server-side create idempotency; продуктовая
  приёмка 5-мин forfeit и 120-с host claim. Live Room не выдаётся за
  production-ready.

## Live Room LR-0/LR-1/LR-2a (2026-11-26)

- Package commits **`c6daf09`** (backend), **`ecd4346`** (SDK 1.2
  transport), **`80fbcc2`** (bridge/nested-JSON hardening). Backend and
  transport are independently reviewed (code + security ACCEPT).
- Owner decision: **APPROVED — CONTINUOUS FULL PRODUCT DEVELOPMENT**
  (`docs/decisions/OWNER_DECISIONS.md` A.13). Live Room — главный следующий
  платформенный приоритет.
- `docs/decisions/ADR-LIVE-ROOM-001.md`: PostgreSQL server authority, HTTP
  polling, no Channels; SDK room protocol planned as additive 1.2.
- Backend `apps/rooms`: create/join/leave, lobby ready/start, private
  role/word delivery, sanitized snapshots, reveal/clues/secret vote/tie/
  Mr. White/win/restart, idempotent requestId + required expectedVersion,
  TTL 30 min/2 h/30 min idle, beat expiry + 24 h cleanup, host transfer and
  stale-host claim (120 s), account-deletion scrub, CSRF + throttles +
  `private, no-store`.
- Independent security/code review found and we fixed: mid-game leave
  deadlock (now forfeit/resolve), host single point (leave transfers; stale
  host can be claimed; 5-min stale members are auto-forfeited on read), idle
  TTL beat coverage, replay/expiry order, expired/abandoned role disclosure,
  repeat leave idempotency, error-path anonymous cookie, anonymisation second
  scan.
- **LR-2a transport:** schemas `ba:room`/`ba:room:data`, `sdk/1.2.0`
  `room.create/join/state/command/leave`, host bridge via CSRF/session API,
  tested camelCase mapping, separate room rate bucket, stable requestId,
  nested-JSON 400 guard. SDK 1.1 and Pass & Play remain unchanged.
- Tests: rooms **20 passed**; accounts **25 passed**; JS **40/40**; full gate
  **1281 passed, 15 skipped, exit 0 (617 s)**; ruff/format clean (501), mypy
  clean (406). Residual 5-min stale forfeit needs LR-2 product/UX sign-off.
- **Not implemented:** Live Room game UI, two-browser E2E, load/staging.
  **LR-2b was the next READY package (delivered in ARCADE-LIVE-ROOM-003)**;
  Live Room is not marketed as ready.

## Актуальная сводка автономного цикла (2026-11-25)

- HEAD `16af4f9` (game language fix) после `776d87c` (Who's Undercover?),
  `ef242eb`, `331a1a6`, `f17d239`, `3c997d6`, `dba59fb`, `9fc9096`,
  `16dba6d`, AI HQ `f303b01`/`86b21d6`/`b3f42ce`; этот docs-коммит
  обновляет реестры, затем `origin/main` синхронизируется push.
- Последний полный Python gate: **1261 passed, 15 skipped, exit 0** на
  reuse-DB без `--create-db` (12:13); ruff/format clean (488), mypy clean
  (394). JS suite **31/31 + 12/12 game core**, browser E2E **25/25**.
  Перед gate проверять отсутствие orphaned pytest/test_ba.
- ZIP Redis isolation: `ARCADE-REDIS-BROKER-ISOLATION-001` (`9fc9096`) —
  **COMPLETED / code-review ACCEPT**; отдельный `redis-zip`, zip-worker не
  видит default broker; publisher-only app с explicit connection; live
  dispatcher/extraction доставлены; стоимость — один Redis 96 МБ + volume.
- CI browser E2E: `ARCADE-CI-BROWSER-E2E-001` (`dba59fb` + `3c997d6` +
  `331a1a6`) — **COMPLETED / code-review ACCEPT**; GitHub job ставит
  openssl certs/Chromium, поднимает dev stack, сеет probe runtime и
  запускает `make e2e`, cleanup всегда; локально **22 passed** за 34.5 с;
  hosted run **NOT EXECUTED**. `probe-seed` публикует runtime от UID 10001.
  Критические сценарии `ARCADE-GAME-E2E-CRITICAL-001` (`f17d239` +
  `c1e3940` + `71a7274`) — **COMPLETED / code-review ACCEPT** (guest/auth
  submit, leaderboard, restart, exit/return).
- Browser publish gate: `ARCADE-BROWSER-AUTOTEST-RUNNER-001`
  (`a1388da` + `16dba6d`) — **COMPLETED / code-review ACCEPT после reject**;
  Chromium вынесен в secretless `browser-autotest` (autotestnet, без
  .env/БД/Redis/edge), единый deadline, prod требует `playwright=true`;
  live positive 3/3 и negative page error; prod-style image build OK.
  Staging browser gate выключен до browser-testable topology; prod nginx
  game hosts/TLS остаются owner deploy gate.
- Player UX: `ARCADE-PLAYER-HEADER-001` (`ef242eb`) — локализованное
  название игры в шапке, ограничение ширины и перенос на мобильном;
  product acceptance pending. Локализация ошибок старта и продуктовая
  restart-кнопка остаются.
- Who's Undercover? Pass & Play (`ARCADE-UNDERCOVER-PASSPLAY-001`, 1.0.1) —
  **COMPLETED / code-review ACCEPT**: 4–12 игроков, 10 колод en/ru,
  Undercover/Mr. White, privacy handoff, тайное голосование, все победы,
  replay, timer/sound/projector, 360 px; JS 12/12, E2E 3/3, full browser 25.
  ZIP импортирован/опубликован через pipeline; Live Room — P1 platform
  room contract, не выдаётся за готовое. Язык игры теперь фиксируется
  cookie на play page (`ARCADE-GAME-LANGUAGE-COOKIE-001`).
- AI HQ OS sandbox (`ARCADE-AI-HQ-OS-SANDBOX-001`, `f303b01`/`86b21d6`/
  `b3f42ce`) — **COMPLETED / security-auditor ACCEPT**; private user+mount
  namespace + Landlock, fail-closed 125; остатки abstract AF_UNIX/netns,
  gitdir ro и live unattended run.
- Внешний аудит 2026-11-25 разобран: `docs/audits/EXTERNAL_AUDIT_2026-11-25.md`.
  Приняты и исправлены P1 импортов, browser gate, empty eventLog и P2
  pagehide; дополнительно probe_seed guard, validation-gate
  schedule_publish, точная граница eventLog и общая константа. Draft
  isolation §4.1 и PB `is_public` — owner-gated.
- Локальная инфраструктура 2026-11-25: staging-стек остановлен
  (`make staging-down`) из-за исчерпания RAM/swap; volumes/данные не
  удалялись, для staging-проверок поднять `make staging-up`. Host после
  остановки: ~1.9 ГБ available.
- AI HQ: 26 прежних COMPLETED + AI-HQ-CI-001 (CI run NOT VERIFIED) +
  AI-HQ-A1 (security accept); 5 BLOCKED. Cost accounting — только фактический
  modelUsage, не stop-condition; см. `.autonomy/state.json`.
- P0 result integrity (`1fc0e97`): verification-profile results without
  `eventLog`/`seed` are quarantined and excluded from the leaderboard
  (`ARCADE-RESULT-VERIFICATION-001`); security-auditor accept, delta accept.
- P0/P1 throttling (`b953419` + `de08292` + `bbfdcaf`): session scopes
  разделены; results IP 1200/ч; complaints 5/сутки + 30/сутки IP; account
  counters в noeviction cache, атомарные login/2FA/reset, fail-closed
  auth+complaints, IPv6 /64, socket timeouts; registration device 3/сутки +
  IP 30/сутки; JSON-сериализатор throttle-кэша восстановил атомарный INCR
  на реальном Redis (`ARCADE-THROTTLE-001`, `ARCADE-AUTH-THROTTLE-001`,
  `ARCADE-REGISTRATION-LIMITS-001`). Остатки — account-lockout DoS policy,
  IP-failure burst race, CSRF device rotation, hard 30/day без challenge,
  authenticated sessions_ip exemption, heartbeat invalid-id buckets,
  DRF counters non-atomic.
- Refactor (`c7bc92e` + `40264c2`): `_rank` из submit/read-side вынесен в
  общий `entry_rank`; полный tie-break и сверка с `annotate_rank` покрыты
  тестом; поведение/query shape не изменились
  (`ARCADE-LEADERBOARD-RANK-UNIFY-001`). Остаток — `previous` без
  `is_public`-фильтра.
- P1 rank (`df8cad6` + `910f268`): для non-PB результата rank — место
  лучшей строки пользователя (не гипотетическое место прогона), `is_record`
  только для PB-#1; добавлены PB-not-first и lower-is-better тесты; review
  ACCEPT (`ARCADE-RANK-NONPB-001`). Остатки — объединение `_rank` и
  `is_public`-фильтр (`ARCADE-LEADERBOARD-RANK-UNIFY-001`).
- P1 result payload (`ea47229` + `0a0dbfb`): eventLog лимит 2 MiB считается
  в UTF-8 байтах; lone surrogate даёт структурированную 400-ошибку, не 500
  (`ARCADE-EVENTLOG-BYTES-001`); review ACCEPT, delta ACCEPT. Остатки —
  граница 2 MiB и дублирование константы.
- P1 player (`24d9979` + `a81ec48`): submit/restart — сабмиты одной сессии
  сериализованы, `newSession`/`exit` ждут chain перед закрытием, перезапуски
  сериализованы, каждая API-попытка с 10 s timeout; JS 31/31; code-reviewer
  ACCEPT (`ARCADE-SUBMIT-RESTART-001`). Остатки — hardening follow-up;
  browser E2E/staging NOT TESTED.
- P1 ratings (`006aaca` + `b24ff78` + `4c5dd02`): ночной пересчёт
  агрегатов оценок — union голосов/агрегатов, pk order, транзакция+advisory
  lock на игру, skip-if-unchanged, per-game failure isolation; daily beat
  2400/3000, команда `recalculate_ratings --dry-run --limit`; ревью ACCEPT
  (`ARCADE-RATINGS-NIGHTLY-001`). Остатки M1 offset, M3 6 queries, M4
  24-часовой catch-up; live beat/worker NOT TESTED.
- Test infra (`8e5f507` + `995f5d2`): fixture восстанавливает все i18n
  seed-миграции 0002-0012 после transaction-flush; discovery динамический,
  fail-loud; reuse-DB gate зелёный без `--create-db`
  (`ARCADE-TEST-DB-SEED-001`).
- P1 ZIP pipeline (`1687517` + `03aaf0f` + `34f237f`): reaper зависших
  RUNNING jobs (TTL 600 s, beat 5 мин, X_JOB_STALE), сериализация импорта
  одной игры (advisory lock technical_id, adoption, `V_ID_CONFLICT`,
  runtime rename race) и ref-aware TTL-очистка runtime-бандлов без ссылки
  `GameVersion` (сутки; worker получил rw `runtime_data`) —
  `ARCADE-ZIP-JOB-REAPER-001`, `ARCADE-ZIP-CONCURRENT-IMPORT-001`,
  `ARCADE-RUNTIME-ORPHAN-001`; §5.5 закрыт по runtime/import. Live worker
  recreation и удаление aged orphan проверены; live beat/staging NOT TESTED.
- P0/P1 ZIP security (`1c19af5` + `d90af22` + `1cbbec3`): изолированный
  `zip-worker` больше не получает полный `.env`; 13-ключевой non-secret
  allowlist, паритет брокера/лимитов через интерполяцию, staging без
  `env_file`, prod-оверлей запинен (`ARCADE-ZIP-WORKER-SECRETS-001`);
  security-auditor ACCEPT; live dev probe E2E PASS, staging/prod NOT
  TESTED. Остатки M1/M3–M5 в TASK_HISTORY.
- P1 accounts (`26d8075`): смена/удаление email инвалидирует
  password-reset/verify токены атомарно; confirm перепроверяет
  current/verified email и active (`ARCADE-EMAIL-RESET-INVALIDATION-001`).
  Остаток: submission-order race — `ARCADE-EMAIL-RESET-RACE-001`.
- P1 backup/DR (`cdb567a`): restore-check проверяет SHA-256 до/после
  restore, отклоняет пустой/повреждённый дамп, проверяет обязательные
  таблицы и `django_migrations`, пишет контрольные данные в metadata
  (`ARCADE-RESTORE-CHECK-001`); real dev restore PASS; staging/prod NOT
  TESTED.
- P1 API robustness (`ab62a7d`): malformed/negative `Content-Length` →
  400, oversized → 413, никогда 500 (`ARCADE-CONTENT-LENGTH-001`);
  code-reviewer accept после delta; dispatch-level тест добавлен.
- P1 CRM accounts (`88c2a64` + `766029e`): block/unblock явные
  идемпотентные, no-op без audit, toggle-маршруты удалены
  (`ARCADE-CRM-BLOCK-IDEMPOTENT-001`); оценки заблокированных немедленно
  исключаются из агрегатов и возвращаются при unblock, vote под User-lock
  перепроверяет `is_active` (`ARCADE-RATINGS-BLOCK-001`). Остаток:
  ночной recalc/backfill — `ARCADE-RATINGS-NIGHTLY-001`.
- P0/P1 publication safety (`ecfb419`): publish/rollback audit атомарен с
  переключением; rollback только на ранее опубликованную версию с
  validation/autotest/score gates; hidden/archived сохраняются
  (`ARCADE-ROLLBACK-SAFE-001`); security-auditor reject → delta accept.
- P0 A1/A2 закрыли прикладные host-exec каналы и доверие к worktree:
  exact sandbox commands, task-bound source-root, protected surfaces,
  immutable candidate до QA, чистый QA SHA, полный diff, strict verdicts,
  Git-derived commit file set. Остаток R-040 (OS-sandbox), model-trust QA/
  reviewer и продуктовый `apps/` в web-контейнере.
- Безопасная READY-очередь прежнего реестра исчерпана; owner-директива
  2026-11-24 задаёт новую P0/P1-очередь: §3.4 throttle scopes и account
  limits, §4.1 изоляция импорта черновика, §4.2 безопасный rollback,
  §4.3 разделение autotest, §5 CRM/backup/ZIP, §6 rank/Content-Length.
  Работать по этапам B→C→D, не смешивая с schema/public-contract
  изменениями без владельца.
- Открыто нужны решения владельца: scheduled-publish schema, retention
  indexes, Docker assets stage, R-054 expiresAt/alias, R-055 DRAFT schemas,
  live E2E, R-036 Phase 2; challenge/PoW после IP-порогов (owner O4) и
  политика `sessions_ip` для authenticated пользователей; signed device
  cookie + cookie policy и семантика «жёсткого блока 100» для регистрации
  (`ARCADE-OWNER-THROTTLE-DIVERGENCE-001`).
- BLOCKED: `ARCADE-ACCOUNTS-E2E-002`, `ARCADE-CRM-E2E-001`,
  `ARCADE-RETENTION-HARDENING-001`, `ARCADE-SCHEDULED-PUBLISH-001`,
  `ARCADE-RUNTIME-BUILD-SCHEMAS-001`.
- Возобновление: `.venv/bin/python -m autonomy.orchestrator status` →
  `propose` → отфильтровать задачи, требующие schema/contract/infra/E2E →
  `run --max-tasks 1`; после каждой задачи обновить реестры, PROJECT_STATUS
  и этот файл. Не запускать schema/contract/infra изменения без решения
  владельца. `ARCADE-RUNTIME-ORPHAN-001`,
  `ARCADE-ZIP-WORKER-SECRETS-001` и `ARCADE-RATINGS-NIGHTLY-001`
  завершены. Приоритет после аудита: (1) owner-решения по draft isolation
  §4.1 и PB `is_public`; (2) `ARCADE-CI-BROWSER-E2E-001` и staging на
  ресурсах с реальным RAM/swap; (3) §6.2 Neon restart/seed, §6.3 Archer RNG,
  §6.4/6.6 SDK serializer/score type (публичный контракт), §6.10 player
  error messages (i18n data-миграция); (4) мелкие follow-up
  `ARCADE-SUBMIT-RESTART-HARDENING-001`, eventLog boundary, ratings offset.
  Stage C §4.1/§4.3 — owner-gated.

**Текущий этап: ARCADE-P5 ARCHER — IMPLEMENTED / LIVE DEV E2E PASS /
PRO REVIEW ACCEPT; PRODUCT + STAGING + PRODUCTION NOT ACCEPTED.**
Archer v1.3.3 опубликован на dev (`/en/games/archer/`), 60-секундный
результат 156 сохранён (rank 3), leaderboard 321/214/156; update/rollback
проверены. Fresh gate **981 passed, 12 skipped**, Browser E2E **18 passed**.
Отчёты — `ARCHER_GAME_SPEC.md`, `ARCHER_PROGRESS.md`,
`ARCHER_ACCEPTANCE_REPORT.md`, `ARCHER_OWNER_ACTION_LIST.md`.
Исходный `index4(1).html` отсутствует в рабочей среде — порт не
подтверждён. Staging/production **NOT TESTED**.

**Текущий этап: P4 OPERATIONAL HARDENING + FIRST REAL GAME — IMPLEMENTED /
PRO REVIEW ACCEPT; PRODUCT ACCEPTANCE OWNER.** Neon Snake v1.0.0 собран,
импортирован через живой `zip-worker`, опубликован, запущен в iframe,
результат сохранён (rank 1), leaderboard 200; v1.1.0 update и rollback
проверены. Quota/retention — `0ba8bfe`/`16fb095`; A3/A4/A6 — документы
`docs/audits/R-041_SYNC_WAIT_ANALYSIS.md`,
`docs/audits/ZIP_WORKER_REVIEW_EVIDENCE.md`,
`docs/runbook/staging_verification.md`. Fresh gate **966 passed, 12 skipped**;
Browser E2E **18 passed**. Отчёты — `ARCADE_P4_ACCEPTANCE_REPORT.md`,
`ARCADE_P4_OWNER_ACTION_LIST.md`, журнал — `ARCADE_P4_PROGRESS.md`.
Staging live **NOT TESTED** (нет `.env.staging`); hard FS quota/load —
NOT TESTED. Продуктовая/юридическая приёмка игры — владелец.

**Сверка фактического состояния:** код Browser Arcade/App F опережает
исторические формулировки ниже. Внутренние контракты BA-SDK-1.1/
BA-ENV-1.1/BA-GAME-2.2 закрыты Architect в `ADR-APPF-001` (2026-11-22);
product acceptance и внешние юридические/платные/инфраструктурные действия
не закрыты. Актуальная карта и три категории работ —
`docs/foundation/BA_PRODUCT_ROADMAP_AUDIT.md`. STOP снят владельцем
2026-11-22; P0/P1/P2 выполнены. Новые внешние/платные/юридические действия
по-прежнему требуют владельца.

**Текущий пакет:** P2 CRM/pipeline закрыт:
`ARCADE-P2-PIPELINE-001` (`059b7fa`), `ARCADE-P2-CRM-GAMES-001`
(`f938315`), `ARCADE-P2-CRM-WIZARD-001` (`de1c975`),
`ARCADE-P2-CRM-ROLES-001` (`6dd54d7`), `ARCADE-P2-MODERATION-001`
(`03061c0`), `ARCADE-P2-CONTENT-ANALYTICS-001` (`11c9805`).
P0 — `ADR-APPF-001` (`7c56f93`); P1 — рейтинги/TOP-100 (`51a08d0`) и
SEO/CLDR/a11y (`a167a47`). Полный fresh gate: **917 passed, 12 skipped**.
Модели: Developer/QA — `deepseek-flash[1m]`; Architect/Reviewer —
`deepseek-v4-pro`; каждый пакет имеет evidence и независимый review.

**Product acceptance 2026-11-22:** E2E 18 passed; live ZIP→publish,
public runtime, App F session/result/leaderboard/storage, rating,
rollback, CRM pages, SEO/a11y проверены. P3 закрыт:
`ARCADE-P3-ZIP-WORKER-INTEGRATION-001` (`9017254`, Pro-reviewed) —
web не распаковывает ZIP, live worker job completed, source cleaned.
Fresh gate 930 passed, 12 skipped. Отчёт —
`docs/foundation/PRODUCT_ACCEPTANCE_REPORT.md`; действия владельца —
`docs/foundation/OWNER_ACTION_LIST.md`. Остаются external production
blockers: real game/rights, email, legal, domains/TLS, S3/hosting/DR,
production deploy; staging live `.env.staging` NOT TESTED.
R-036 Phase 1 (delivery observability, non-behavioral),
BA-APPF-002 / DB-001 (tombstone-анонимизация сессий при удалении),
BA-APPF-002 / DB-006 (immutable GameVersion),
BA-APPF-002 / DB-005+007 (name 60, mode↔subject),
BA-APPF-002 / DB-004 + residuals (Game identity/delete, mode immutable),
BA-APPF-002 / runtime A+B (SDK, host, player),
BA-QUALITY-002, BA-ZIP-HARDENING-001 (R-035),
BA-DEVCONTROL-001 (Telegram Dev Control) и BA-ZIP-WORKER-001
(изолированный extraction worker);
App F server slices: SESSION-002, RESULT-001, LEADERBOARD-001, STORAGE-001,
PLAYTIME-001, RATINGS-001, POPULARITY-001; ZIP: PREFLIGHT-001, EXTRACT-001,
WORKER-001
**Статус:** SESSION-001 **ACCEPTED**; App F-срезы — **IMPLEMENTED /
AWAITING OWNER ACCEPTANCE**. ZIP preflight/extract/worker — **TECHNICALLY
ACCEPTED** агентом (OD-TECH-001, 2026-11-20); продуктовая приёмка остаётся
за владельцем. BA-ZIP-WORKER-001: plan + implementation review
(code-reviewer/security-auditor, deepseek-v4-pro, text-only) — **ACCEPT**;
остатки R-033/R-035/R-036/R-037 (non-blocking). R-036 Phase 1 —
**IMPLEMENTED / TECHNICALLY ACCEPTED** (agent; delivery behavior unchanged);
Phase 2 — **AWAITING OWNER DECISION**. BA-APPF-002 / DB-001 session
tombstone — **TECHNICALLY ACCEPTED** (agent; owner chose tombstone);
review accept; migration 0011. DB-006 GameVersion immutability —
**TECHNICALLY ACCEPTED** (agent; code/security review ACCEPT).
DB-005/007 — **TECHNICALLY ACCEPTED** (agent; code/security review ACCEPT).
DB-004 + residuals — **TECHNICALLY ACCEPTED** (agent; code/security review ACCEPT) (Game identity/delete,
GamePlayCredit cleanup, mode immutable). Runtime A+B — **IMPLEMENTED /
TECHNICAL REVIEW** (SDK/host/player/play view; review incomplete).

**ARCADE-P0-CONTRACT-CLOSURE-001** — **TECHNICALLY ACCEPTED (Architect/
internal)**: `ADR-APPF-001` фиксирует BA-GAME A, внутреннюю приёмку
BA-SDK-1.1/BA-ENV-1.1 v1.1.0, 64 КиБ/strict unknown/`sessionId`, DB-001…008,
App F trust/EventLog/storage/leaderboard, retention, roles/2FA/step-up,
email adapter и production requirements. Это не product acceptance и не
закрытие этапов; внешние юридические/платные/инфраструктурные действия не
выполнялись (см. `OWNER_DECISIONS.md` D.1).

## Активная задача

App F последовательно: Result → Leaderboard → Storage → SDK/iframe →
EventLog. Реализованы: result API (`POST /sessions/{id}/result`,
GameResult, LeaderboardEntry, DB-001/002/003), публичный leaderboard
(`limit=10|100`, me/best), storage (`GET/PUT`, 64 КиБ, revision/If-Match,
TTL гостя, активная сессия + 60/min). Throttle — Приложение E
(subject 30/ч + IP 600/ч, heartbeat 3/мин, redis-throttle, реальный IP).

ZIP pipeline: **BA-ZIP-PREFLIGHT-001** — metadata-only `preflight_zip`;
**BA-ZIP-EXTRACT-001** — streaming safe extraction (11 tests);
**BA-ZIP-WORKER-001** — отдельный Compose-сервис `zip-worker`: сеть
`zipnet` только с `redis-broker`; prefork 1; `read_only`, cap_drop ALL,
no-new-privileges, pids/mem/cpus/tmpfs; `zip_uploads` ro / `zip_artifacts`
rw; O_NOFOLLOW|O_NONBLOCK + fstat + `/proc/self/fd`; per-job flock;
statvfs 150 МБ; ATTEMPTS/quarantine; CANCEL + `cancel_check`; JSON-аудит;
cleaner. 22 new tests; full 330 passed, 2 skipped. Отчёт —
`docs/foundation/BA-ZIP-WORKER-001_REPORT.md`.

**BA-DEVCONTROL-001** — отдельный stdlib-сервис `devcontrol/`
(@breaktime_arcade_dev_bot): owner-only long polling, команды/кнопки,
одна фоновая сессия через `claude --bg`/`agents --json`/`logs`/`stop`,
state/events/inbox в `~/.local/state/ba-devcontrol`, узкий permissions,
hooks Stop/PermissionRequest/SessionEnd. 31 tests; full 360/3 skipped;
live `--bg` probe + Stop hook прошли. **BA-DEVCONTROL-002**: sandbox
test runner (`devcontrol/sandbox/run_tests.py`) — test-only DB/Redis/
Mailpit, копия без `.env`/certs/creds, internal network, no docker.sock/
egress; реальный прогон `tests/unit/test_plural.py` — 7 passed, exit 0,
без остатков. Статус — **TECHNICALLY ACCEPTED** (agent, 2026-11-21);
live setup — токен владельца (setup_token.py) и opt-in
`--enable-autonomous`; автономный `/continue` выключен по умолчанию.
Code/security review — **ACCEPT**. Отчёт —
`docs/foundation/BA-DEVCONTROL-001_REPORT.md`, README —
`devcontrol/README.md`.

**R-036 Phase 1** — **TECHNICALLY ACCEPTED** (agent, 2026-11-21):
`apps/core/celery_observability.py` (received/failure/retry/worker
shutdown; только безопасные поля), R-036 docstrings, 5 contract tests.
Живая проверка worker: `celery.task.received` для
`crm.backup_status_alert`; full 402/3; code/security review **ACCEPT**.
Поведение доставки не изменялось. Phase 2 — **AWAITING OWNER DECISION**.
Отчёт — `docs/foundation/R-036_PHASE1_REPORT.md`.

**BA-APPF-002 / DB-001** — **TECHNICALLY ACCEPTED** (agent, 2026-11-21;
owner chose tombstone): все сессии пользователя при удалении получают
`subject_type=deleted` + случайный per-session UUID; created/active
закрываются и очищают ticket/binding; finished/expired состояния
сохраняются. Migration `gameplay.0011`; full 403/3; first review reject,
re-review accept. Отчёт —
`docs/foundation/BA-APPF-002_DB001_SESSION_CLEANUP_REPORT.md`.

**BA-APPF-002 / DB-006** — **TECHNICALLY ACCEPTED** (agent; code/security
review ACCEPT): model `save()` guard + PostgreSQL trigger защищают content/
hash/version; `created_by`/`manual_review_by` только unchanged/→NULL;
`ON DELETE SET NULL` проходит. Migrations `catalog.0006`/`0007`; 16 tests;
full 419/3. Отчёт —
`docs/foundation/BA-APPF-002_DB006_REPORT.md`.

**BA-APPF-002 / DB-005 + DB-007** — **TECHNICALLY ACCEPTED** (agent):
`GameTranslation.name` ограничен 60; `GameSession` CHECK user→user,
guest→anon, preview→user/anon, autotest→user, deleted tombstone allowed.
Migrations `catalog.0008`, `gameplay.0012`; 14 tests; full 433/3.
Отчёт — `docs/foundation/BA-APPF-002_DB005_DB007_REPORT.md`.

**BA-APPF-002 / DB-004 + residuals** — **TECHNICALLY ACCEPTED** (agent; code/security review ACCEPT):
Game identity immutable после публикации и DELETE forbidden; GamePlayCredit
удаляется при удалении аккаунта; GameSession.mode immutable. Migrations
`catalog.0009`/`0010`, `gameplay.0013`; 7 tests; full 441/3. Отчёт —
`docs/foundation/BA-APPF-002_DB004_RESIDUALS_REPORT.md`.

**BA-APPF-002 / runtime A+B** — **IMPLEMENTED / TECHNICAL REVIEW**:
`ba-sdk.js`, host protocol, player host, `game_play` server-side
create+activate, exact runtime origin/full hash, no-store, CSRF relay,
guest normalization + eventLog validation + heuristic verifier; 11 added tests; full 456/4; JS syntax clean; runtime E2E 2 passed; JS host tests 4 passed; CI frontend job.
Code/security review — **INCOMPLETE** (diff evidence, JSON-Schema, parentOrigin residual). Отчёт — `docs/foundation/BA-APPF-002_RUNTIME_SDK_REPORT.md`.

## Следующий шаг

1. Владелец: `python3 devcontrol/setup_token.py --verify` (или без
   `--verify`, чтобы сохранить токен при недоступной сети), затем
   `python3 devcontrol/bot.py` или `./devcontrol/install_service.sh`;
   live `/start`/`/status`. **Telegram API из WSL и Windows сейчас
   недоступен (TCP 443 timeout), локального прокси нет** — нужен VPN или
   HTTP-прокси, покрывающий WSL2; поддержан `TELEGRAM_PROXY` (R-038).
2. Владелец выбрал **A** (OD-DEVCONTROL-002): sandbox test runner
   реализован; после токена включить opt-in `--enable-autonomous`.
   Остаточный host-user риск не-тестовых действий (git/static/status)
   принимается opt-in; тесты — только в sandbox. R-038/R-039.
3. Продуктовая приёмка владельцем ZIP PREFLIGHT/EXTRACT/WORKER
   (техническая приёмка агентом уже выполнена, OD-TECH-001).
4. R-035 — **TECHNICALLY ACCEPTED** (agent): fsync файлов/staging/
   destination, method allowlist stored/deflate (central+local), read/write
   коды; code/security review accept; отчёт
   `docs/foundation/BA-ZIP-HARDENING-001_REPORT.md`.
5. BA-QUALITY-002 — **TECHNICALLY ACCEPTED** (agent); code/security review
   accept; full OR 10k ~150 мс — residual. R-036 Phase 1 — **TECHNICALLY
   ACCEPTED** (agent; code/security review **ACCEPT**):
   observability/docstrings/5 contract tests, live `celery.task.received`,
   full 402/3; поведение доставки не изменялось. Phase 2 (idempotency +
   точечный reject, visibility timeout, worker) — **AWAITING OWNER
   DECISION** (`docs/foundation/R-036_ACKS_LATE_ANALYSIS.md`,
   `docs/foundation/R-036_PHASE1_REPORT.md`).
6. R-037/R-038: retention `zip_uploads`; live Telegram/Dev Control.
7. DB-001/004/005/006/007 + runtime A+B реализованы; probe/E2E handshake
   passed. Следующий шаг — повторный code/security review с diff-evidence.
   Внутренние контракты закрыты `ADR-APPF-001`; product acceptance и
   внешние действия остаются.
   BA-DOC-README-001 требует разрешения на защищённые файлы. Phase 2 R-036
   не начинать до решения владельца.
8. manifest/catalog/locales — после внутреннего принятия BA-GAME A
   (ADR-APPF-001); EventLog/verifier — после схем сообщений и реализации
   verifier/replay.

## Блокеры продукта

**Внутренние контракты — закрыты Architect (ADR-APPF-001):**
- BA-SDK-1.1/BA-ENV-1.1 v1.1.0 — внутренне приняты; 64 КиБ/strict
  unknown/`sessionId`/EventLog/trust/storage/leaderboard закрыты.
- BA-GAME-2.2 canonical = A; B — историческое подмножество.
- Retention: сроки Приложения D обязательны; `[PROP]`-сроки — временные
  внутренние значения; юридическая проверка ПДн/бэкапов остаётся.
- Roles/2FA/step-up и email adapter решены технически.

**Внешние блокеры (не выполнялись):**
- Legal texts/versions Terms/Privacy, DSA/EN 301 549, GDPR/consent.
- Email/S3/CDN/Sentry/платные провайдеры, домены/TLS, hosting, deploy.
- Реальный игровой ZIP/лицензии; продуктовая приёмка App F.
- Container E2E: Playwright driver без `libatomic.so.1`; host E2E — 13 passed;
  локально нужны `LD_LIBRARY_PATH` (libasound) и Liberation Sans.

## Решения владельца, ожидающие

**Закрыто внутренне (Architect, ADR-APPF-001; не требует ответа для
внутренней разработки):** BA-SDK-1.1, BA-ENV-1.1, BA-GAME-2.2, DB-001…008,
retention, roles/2FA/step-up, email adapter, production requirements.

**Требует владельца/внешнего действия:**
- Юридические тексты/версии Terms/Privacy/cookies, DSA/EN 301 549, GDPR.
- Транзакционный email-провайдер (ЕС), SPF/DKIM/DMARC, bounce-webhooks.
- Домены/TLS, хостинг, S3/CDN, Sentry, monitoring, WAL/PITR, credentials,
  production deploy.
- Реальный игровой ZIP и лицензии; продуктовая приёмка App F.
- Узкий `TRUSTED_PROXY_IPS`; challenge PoW — реализация (временно 429).
- Приёмка APPF-SESSION-002, APPF-RESULT-001, ZIP PREFLIGHT/EXTRACT/WORKER.
- R-036 Phase 2: менять ли глобальный `acks_late`/`reject_on_worker_lost`
  после аудита идемпотентности; приемлемая задержка redelivery и отдельный
  backup/restore worker.

## Последние фактические проверки

```text
2026-11-22 ADR gate (sandbox) -> integration suite passed; test_contract_schemas
                              10 passed; ruff/format/mypy clean; full pytest
                              collection in sandbox blocked by pre-existing copy
                              allowlist (scripts/sdk/docs not copied), not by this
                              documentation change
pytest tests/unit/test_zip_worker.py + compose + extract + preflight -> 49 passed
pytest (full)              -> 456 passed, 4 skipped, 1 warning
coverage                   -> 90.88 %, no module < 70 %
ZIP tests                  -> 54 passed; 2000 files fsync 7.7s
benchmark 10k              -> GIN search_vector FTS 2.4 ms; full OR 150 ms;
                              trigram index not used; unaccent STABLE
pytest tests/unit/test_devcontrol.py -> 31 passed (1 host-only skip in web)
Telegram API from WSL/Windows: TCP 443 timeout; proxy/VPN required
ruff check apps config tests -> All checks passed
ruff format --check        -> 371 files already formatted
mypy                       -> Success: no issues found in 338 source files
R-036 live                 -> celery.task.received task=crm.backup_status_alert,
                              queue=celery, redelivered=false, retries=0
DB-001                     -> all user sessions tombstoned; open aborted,
                              ticket/binding cleared; finished/expired kept;
                              migration 0011 applied; submit_result -> E_OWNERSHIP
DB-006                     -> GameVersion trigger+save guard; audit FKs only
                              →NULL; user.delete SET_NULL; migrations 0006/0007
DB-005/007                 -> name max 60; mode/subject CHECK incl. deleted
                              tombstone; migrations 0008/0012
DB-004/residuals           -> Game identity/delete guard; GamePlayCredit
                              cleanup; mode immutable; migrations 0009/0010/0013
Runtime A+B/E2E             -> play view active session + exact runtime URL; probe handshake/storage E2E 2 passed;
                              SDK/host/player node --check; review incomplete
docker compose config --quiet -> OK
./verify_stack.sh          -> СТЕК ЗДОРОВ (zip-worker healthy)
E2E queue: web uploads -> enqueue_extraction -> zip-worker ->
  artifacts/<uuid>/COMPLETED.json; audit received(0) -> extract(1, limits)
  -> complete(1); regular worker receipt отсутствует
zip-worker network: redis-broker 0; db/cache/api.deepseek.com -> gaierror
zip-worker volumes: artifacts rw, uploads ro; uid/gid 10001; read_only=true;
  pids=64; mem=512m; cpus=1.0; cap_drop=ALL; no-new-privileges
queues: worker default/default + celery/celery; zip-worker zip/zip
host E2E (13 сценариев, после локальной настройки) -> 13 passed
```

### Локальная сверка 2026-11-23 (Claude)

- **Git:** `HEAD` = `origin/main`; актуальный hash — `git log -1`;
  незакоммиченных изменений нет; локальных неотправленных коммитов нет.
- **Pytest:** полный fresh-прогон завершился без падений — **981 passed**.
  Исторический P5-отчёт указывает 13 package-тестов, фактическая текущая
  коллекция — 14; отчёт не переписывался по ограничению задачи.
  Пропуски: 7 тестов `tests/integration/test_autonomy_worktree.py` и 1 тест
  `tests/unit/test_devcontrol.py::test_sandbox_copy_excludes_secrets` —
  в контейнере `web` отсутствует `git`; ещё 4 module-level skip в
  `tests/e2e/*` — `BA_E2E` не включён. Итого отчётные **12 skipped**;
  ранее наблюдавшиеся 8 — те же 8 git-skip, без 4 E2E-модулей.
- **Локальная инфраструктура:** PostgreSQL принимает соединения; Redis
  cache/broker/throttle — `PONG`; Celery worker — `pong` (1 node online);
  `zip-worker` и `zip-volume-init` в текущем стеке **не запущены**;
  `web` запущен и healthy.
- **Dev-БД:** `Game.objects.count() = 0`; **26 неприменённых миграций**;
  поэтому `/en/games/archer/`, `/play/`, `/leaderboard/` локально 404.
  Миграции не применялись; данные не восстанавливались.
- **Окружение:** `.env` и `certs/` присутствуют; required core env names
  (`DJANGO_SECRET_KEY`, `DATABASE_URL`, `POSTGRES_*`, `REDIS_*`,
  `CELERY_BROKER_URL`, `DJANGO_ALLOWED_HOSTS`, `SESSION_BINDING_KEY`,
  `BA_SDK_DEFAULT_VERSION`, `BA_GAMES_FRAME_SRC`, `ZIP_MAX_BYTES`) заданы;
  `S3_ENDPOINT`/`SENTRY_DSN` не заданы (dev). `.env.staging` присутствует,
  но staging не валидировался.
- **Archer personal best:** fallback `isRecord || isPersonalBest` в коде
  есть; серверный `is_personal_best`/`myBest` покрыт API-тестами. Остаётся
  UI-асинхронность `myBest` (при ошибке/не-record может остаться «—»);
  это cosmetic residual, не ошибка score/rank. SDK-контракт не менялся.
- **App F Runtime Review:** `APPF-RUNTIME-REVIEW-001` —
  **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**; исправлены stale-response
  guard, newSession close, idempotency key, host validation; 79 targeted
  tests, 7 JS tests, full suite — см. `docs/foundation/
  APPF-RUNTIME-REVIEW-001_REPORT.md`. Product acceptance — владелец.
- **Delta 2026-11-23:** stale-response и Idempotency-Key reuse тесты
  (`tests/js/player_race.test.mjs`), независимый review ACCEPT после
  исправления vacuous deferred-ответов; постоянный
  `tests/integration/test_migrations_check.py`. Отчёт —
  `docs/foundation/APPF-RUNTIME-REVIEW-001_DELTA_TESTS.md`.
- **План следующей задачи:** `docs/tasks/APPF-RUNTIME-REVIEW-001_PLAN.md`.

### AI Headquarters — проверка 2026-11-23

- **A, переход между задачами:** `Orchestrator.run` умеет bounded-цикл
  нескольких задач; VPS unit запускает `--max-tasks 1`. **PASS (код),
  NOT TESTED live.**
- **B, продолжение после сессии:** автоматического запуска следующей
  сессии нет; `devcontrol` `/continue` — ручной, hooks только фиксируют
  события. **FAIL.**
- **C, постоянная фоновая работа:** `.autonomy` отсутствует; user units
  `ba-autonomy-orchestrator`/`ba-devcontrol` не установлены; timers — 0;
  background-сессий нет. **FAIL.**
- **D, восстановление:** `StateStore.recover_running`, `RUN_LOCK`,
  worktree cleanup и retry limits есть; autonomy tests **94 passed,
  1 skipped**. **PASS (код), NOT TESTED live.**
- **E, Telegram:** `api.telegram.org:443` — connection timeout; process и
  state отсутствуют. **FAIL/NOT TESTED.**
- Минимальное исправление (timer для существующего orchestrator) оформлено
  в `docs/tasks/AUTONOMY-CONTINUATION-001_PLAN.md`; статус — **BLOCKED,
  требуется решение владельца**, параллельная система не создавалась.

### Token observability 2026-11-23

`BA-TOKEN-OBSERVABILITY-001` — **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**.
`autonomy/observability.py` пишет metadata-only `invocations.jsonl`:
task/attempt/agent/role/session/invocation, model/reported models,
Claude-reported input/output/cache/cost, optional `num_turns`; exact
`request_count`/provider cache/cost недоступны из CLI и остаются None.
8 tests; autonomy subset 100/1; full suite exit 0; execution behavior,
модели, бюджет и число агентов не менялись. Отчёт —
`docs/audits/BA_TOKEN_OBSERVABILITY_IMPLEMENTATION_REPORT.md`.

`BA-TOKEN-OBSERVABILITY-002` — **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**
(minor fixes applied). Schema v2: `invocation_started`/`invocation_finished`,
failed/timeout/cancelled/interrupted, reconciliation по owner pid / PID reuse
/ boot_id, unknown usage = null + `usage_known=false`; runner — единственный
писатель lifecycle, `_account` — success-only state/budget. Реальный control
run (5 сценариев, 5 started/5 finished); 30 observability tests; full suite
**1019 tests: 1011 passed, 8 skipped, exit 0**. Остаток: usage timeout/cancel/interrupted неизвестен, provider
invoice не коррелируется, SIGKILL child, нет ротации. Отчёт —
`docs/audits/BA_TOKEN_OBSERVABILITY_002_IMPLEMENTATION_REPORT.md`.

`BA-TOKEN-EFFICIENCY-OPTIMIZATION-001` — **IMPLEMENTED**. Architect brief
(168 145→5 011 chars, −97.0 %); реальная пара planning calls: input
132 148→59 430 (−55.0 %), cost 1.617→1.205 USD (−25.5 %), output +48.8 %,
num_turns 32→39; оба proposal валидны (4/3 задачи). Один запуск на фазу —
индикативно. Модели/маршрутизация/budget не менялись. Отчёт —
`docs/audits/BA_TOKEN_EFFICIENCY_OPTIMIZATION_REPORT.md`.

`ARCADE-RETENTION-001` — **COMPLETED / AI HQ REVIEWER ACCEPT** (`8e42426`):
daily retention tasks for sessions/credits/drafts/guest storage; 8 tests +
migration guard; targeted ruff/mypy clean; full suite **1028/1020/8**. QA tooling fixed after attempt 1
(host mypy, migration guard). Остатки: no purge indexes, ProtectedError
race retry, live beat NOT TESTED.

`ARCADE-CATALOG-SLUG-301-001` — **COMPLETED / AI HQ REVIEWER ACCEPT**
(`cf0936c`): slug-history registry + 301 для старых URL, 5 tests +
migration guard, full suite **1033/1025/8**. Остатки: cross-language
negative test, shared fallback constant, concurrent get_or_create race.

`ARCADE-CRM-SEO-DIAGNOSTICS-001` — **COMPLETED / AI HQ REVIEWER ACCEPT**
(`f5474d8`): CRM `/crm/seo/` screen with empty descriptions, duplicate
titles, missing alt, incomplete translations, per-language summary; 11 tests;
full suite **1044/1036/8**. Остаток: large-catalog performance/staging/prod
NOT TESTED.

`ARCADE-SDK-ABORT-PENDING-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`ebe7d30` + `b34a288`): exit/newSession immediately settle pending SDK
requests and clear timers, late responses ignored; JS 26/26; full suite
**1125/1117/8**. `ARCADE-RUNTIME-BUILD-SCHEMAS-001` — **BLOCKED** (Docker
assets stage lacks scripts/schemas/python3; drift guarded by parity test).

`ARCADE-RUNTIME-HASH-VERIFY-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`8f9f7ac`): per-file SHA-256 + canonical tree digest vs `runtime_hash`
до отдачи; 17 targeted tests; full suite **1125/1117/8**. R-050 закрыт;
real nginx/volume E2E NOT TESTED.

`ARCADE-ARTIFACTS-SINGLE-PASS-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`ee9e9c4`): ZIP один раз копируется в spool с SHA-256, отдаётся только
проверенный spool; 15 targeted tests; full suite **1123/1115/8**. R-050
закрыт в коде; runtime zip не hash-verified, E2E NOT TESTED.

`ARCADE-STORAGE-LOCK-ORDER-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`bcd99a7`): put_storage User lock + is_active до storage locks; 4 race
tests; full suite **1121/1113/8**; R-056 закрыт. Live load/staging NOT
TESTED.

`ARCADE-CRM-MODERATION-PAGINATION-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`07a287a` + `380cd11`): обе очереди по 50, full-set summary, filters и обе
page-позиции сохраняются; 13 targeted tests; full suite **1117/1109/8**.

`ARCADE-SESSION-LOCK-ORDER-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`92ef3b1` + `f871f06`): submit_result/heartbeat берут User lock до
GameSession; 3 concurrency tests; full suite **1116/1108/8**. R-051 закрыт;
R-056 put_storage остаётся; live load/staging NOT TESTED.

`ARCADE-RUNTIME-SCHEMA-SINGLE-SOURCE-001` — **COMPLETED / AI HQ REVIEW
ACCEPT** (`f9a75d4` + `d1c4e6f`): host registry генерируется из
`schemas/messages/*.json`, parity test + unsupported-keyword guard; JS
23/23; full suite **1113/1105/8**. R-053 закрыт, R-055 (schema tightening)
остаётся; build не генерирует автоматически.

`ARCADE-ARTIFACTS-STREAMING-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`8d22aee` + `167ece6`): SHA-256 original ZIP до отдачи, chunked streaming,
temp-file runtime zip; 13 targeted tests; full suite **1112/1104/8**.
Остаток R-050: double-read in-place swap, runtime zip не hash-verified, E2E
NOT TESTED.

`ARCADE-SESSION-API-CAMELCASE-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`16068f4` + reviewer-prompt `3a91997`): POST sessions → `{sessionId,ticket,
expires_at}`, player.js без dual-handling; JS 23/23; full suite
**1109/1101/8**. E2E NOT TESTED; R-054 (expires_at/alias) остаётся.

`ARCADE-SDK-MYBEST-001` — **COMPLETED / AI HQ REVIEW ACCEPT** (`20f379c`):
host bestOnly → `{entries,myRank}`, SDK myBest извлекает value/achievedAt;
JS 23/23; full suite **1109/1101/8**; R-052 закрыт. Остаток: nickname null
(schema-legal), browser E2E NOT TESTED.

`ARCADE-RUNTIME-JSONSCHEMA-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`855caa1` + tooling `3e037c4`): schema-driven host/SDK validation,
`E_MESSAGE_INVALID`, 19/19 JS tests; full suite **1109/1101/8**. Остатки:
R-052 `myBest` mismatch, R-053 schema mirroring; browser/staging NOT TESTED.

`ARCADE-ARTIFACTS-TOCTOU-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`75d0159`): O_NOFOLLOW + fstat/inode, dir_fd tree walk; 10 targeted tests;
full suite **1109/1101/8**. Остаток R-050: memory peak, runtime zip не
hash-verified, real nginx/volume E2E NOT TESTED.

`ARCADE-SESSION-RACE-001` — **COMPLETED / AI HQ REVIEW ACCEPT after malformed
review retry** (`2ac43e1`): create_session берёт User row lock и перепроверяет
is_active; anonymize_user — тот же lock. 2 concurrency tests; full suite
**1105/1097/8**. Остаток R-051 (pre-existing lock-order inversion); live
SDK/staging NOT TESTED.

`ARCADE-APPF-RACE-TESTS-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`7af18bb`, test-only): 8 тестов на конкурентный result/leaderboard, rating
limits, storage If-Match и Idempotency-Key; full suite **1103/1095/8**.
Остаток: service-level scope; live browser/staging NOT TESTED.

`ARCADE-CATALOG-GENRE-PAGINATION-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`0c4e64d`): genre page использует общий paginate/clamp/canonical/noindex,
сохраняет sort/filters; 5 targeted tests; full suite **1095/1087/8**.
Остаток: live HTTP/nginx/staging NOT TESTED.

`ARCADE-CRM-GAME-RECORDS-001` — **COMPLETED / AI HQ REVIEW ACCEPT after one
reject** (`db8a835` + `551e73e`): read-only records/epochs tab in CRM game
card, public ordering parity, pagination 25, role guard. Первый review
поймал пустую колонку даты (ISO в `|date`); retry исправил и добавил
HTML-проверку. 5 targeted tests; full suite **1090/1082/8**. Остаток:
live browser/staging NOT TESTED.

`ARCADE-ARTIFACTS-DOWNLOAD-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`f8c3a52` + `91c9c0f`): staff-only ZIP/runtime/report downloads, step-up для
ZIP/runtime, hash-derived paths, nosniff/no-store. 6 targeted tests; full
suite **1085/1077/8**. Остаток R-050: TOCTOU при write-доступе к artifact
root; runtime zip не hash-verified; real nginx/volume E2E NOT TESTED.

`ARCADE-R049-SESSION-REVOCATION-001` (`a9e7d2b`) +
`ARCADE-R049-TOMBSTONE-CREDENTIALS-001` (`08ab9c7`) — **COMPLETED / AI HQ
REVIEW ACCEPT**: block абортирует created/active SDK-сессии и сжигает
tickets; tombstone очищает password/TOTP/recovery. Full suite
**1079 tests: 1071 passed, 8 skipped, exit 0**. Остаток: узкая гонка
create_session с revoke; live SDK/staging NOT TESTED.

`ARCADE-CRM-RATINGS-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`c577416` + fixes): фильтры game/value/visibility, overall average и
per-value distribution; 25 targeted tests; full suite **1075/1067/8**.
Остаток: строки сверх 100 не пагинируются (disclosed); staging/prod
NOT TESTED.

`ARCADE-CRM-TAXONOMY-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`98b848c` + fixes): genre/tag CRUD, translations, delete guards, queue;
9 tests; full suite **1072/1064/8**. Остаток: rollback image orphan;
staging/prod NOT TESTED.
`ARCADE-CRM-USERS-001` — **COMPLETED / CODE REVIEW ACCEPT; SECURITY DELTA
RESOLVED** (`4095ed8` + fixes): CRM customer list/detail/search/block/delete/
export; step-up for export/delete, staff-target/tombstone guards, pagination.
R-049 residue (block SDK sessions, tombstone credentials) закрыт задачами
`a9e7d2b`/`08ab9c7`; live HTTP/CSRF not tested; full suite **1064/1056/8**.
`ARCADE-SLUG-HISTORY-HARDENING-001` — **COMPLETED / AI HQ REVIEWER ACCEPT**
(`bf33191`): race-safe history insert, shared fallback constant,
cross-language negative and concurrent tests; no schema change; full suite
**1046/1038/8**.

## Модели

- План/ревью: `architect`, `code-reviewer`, `security-auditor` /
  `deepseek-v4-pro`, text-only (0 tool calls).
- Реализация: основная сессия / `deepseek-flash[1m]`.
- 2026-11-29 card package: реализация `deepseek-flash[1m]`; независимые
  code review и security audit — `deepseek-v4-pro` (text-only входы).
- 2026-11-29 Live Room throttling + WSL units: реализация/тесты —
  `deepseek-flash[1m]`; code review и security audit — `deepseek-v4-pro`
  (text-only); установщик получил initial reject и delta ACCEPT после
  исправления mode-bit проверки.
- 2026-11-29 room throttle observability (`504cd8b`): orchestrator developer
  `deepseek-flash[1m]`, QA `deepseek-flash`; independent reviewer и
  security auditor — `deepseek-v4-pro` (text-only). Три bounded попытки:
  две correction-цикла по sandbox-проверкам (Retry-After tolerance и
  ruff format), затем QA pass + reviewer/security ACCEPT.
- 2026-11-29 fail-open counter (`92f212d`, timer-triggered): developer/QA
  `deepseek-flash`; independent reviewer `deepseek-v4-pro` (text-only);
  timer run retried once after a pytest test-harness defect, then QA pass и
  reviewer accept; security review запущен отдельно.
- Факт маршрутизации подтверждается `message.model` в транскриптах.

## Git

- `ba`: `main`; P5 acceptance — `42296fa`; последующие docs/plan-коммиты —
  `git log -1`. ZIP preflight — `fa8a1a7`, extract — `4c44009`,
  worker — `8cc4747`, hardening — `d36e4c6`; рабочее дерево чистое.
  Origin — приватный `git@github.com:ElkinVA/breaktime-arcade.git`.
- `ai-dev`: `main`, HEAD `d09a3f1`, tag `ai-dev-autonomy-003`.
- Backup: `~/backups/20261120-pre-autonomy/`.

## Активные риски

- v4-pro tool-use ненадёжен (`leading-only`); text-only паттерн обязателен.
- Bash-guard — эвристика, не sandbox.
- Fail-open throttle при отказе redis-throttle; рестарт сбрасывает счётчики.
- NAT: 600/ч на IP — компромисс; challenge не реализован.
- Retention JSONB/результатов не утверждён; R-030 residual.
- R-033: нет жёсткой ФС-квоты; общий broker (вариант A).
- R-035: fsync родительского каталога/audit, method allowlist — deferred.
- R-036: Phase 1 observability выполнена/принята; глобальный `acks_late` —
  платформенный риск, Phase 2 awaiting owner; residual — нет throttling
  fd-2-канала.
- R-037: retention `zip_uploads` вне scope.
- R-038: Dev Control live Telegram не проверен; auto-mode может потребовать
  одобрения permissions; mid-turn injection нет (inbox на границе задачи).
- App F в целом заблокирован SDK/ENV/BA-GAME и retention.

## Ссылки

`PROJECT_STATUS.md`, `BACKLOG.md`, `CONTEXT_RECOVERY.md`, `TASK_HISTORY.md`,
`docs/decisions/ADR-APPF-001.md`, `OWNER_DECISIONS.md`,
`AUDIT_REGISTER.md`, `RISK_REGISTER.md`,
`docs/tasks/BA-ZIP-WORKER-001_PLAN.md`,
`docs/foundation/BA-ZIP-WORKER-001_REPORT.md`,
`docs/foundation/BA-DEVCONTROL-001_REPORT.md`, `devcontrol/README.md`,
`docs/foundation/BA-QUALITY-002_REPORT.md`,
`docs/foundation/R-036_ACKS_LATE_ANALYSIS.md`,
`docs/foundation/R-036_PHASE1_REPORT.md`,
`docs/foundation/BA-APPF-002_DB001_SESSION_CLEANUP_REPORT.md`,
`docs/foundation/BA-APPF-002_DB006_REPORT.md`,
`docs/foundation/BA-ZIP-HARDENING-001_REPORT.md`,
`docs/foundation/BA-ZIP-PREFLIGHT-001_REPORT.md`,
`docs/foundation/BA-ZIP-EXTRACT-001_REPORT.md`,
`docs/tasks/APPF-SESSION-002_PLAN.md`,
`docs/tasks/APPF-RESULT-001_PLAN.md`,
`docs/foundation/APPF-SESSION-002_REPORT.md`,
`docs/foundation/APPF-RESULT-001_REPORT.md`,
`docs/runbook/FULL_DEPLOYMENT_FROM_ZERO.md`,
`docs/decisions/APPF-OWNER-DECISION-PACKAGE.md`.

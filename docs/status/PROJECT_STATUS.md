# PROJECT_STATUS — Breaktime Arcade

**Дата актуализации:** 2026-12-12 (PR13 backup review fix; owner-approved SEO
index policy, owner-private
hidden PB visibility; earlier: legal closeout, owner input register and factual
cookie inventory, minimum
legal draft pages, owner launch decisions, snapshot taxonomy delete protection,
production runtime gate integration, production stack integration fixes,
failed release recovery, production runtime foundation, published-game draft
isolation; not Production Ready).

## 0.0zzzzzzzz. PR13 backup review fix — BA-OFFSITE-BACKUP-PR13-REVIEW-FIX-001

- **Status: IMPLEMENTED — EXACT-SHA CI PENDING; PR #13 Draft/Open; OWNER
  ACCEPTANCE PENDING; NOT PRODUCTION READY** (2026-12-12).
- AWS decimal 5 GB (5 000 000 000 bytes) single-PUT ceiling with
  startup/preflight validation; service `ba_restore_check` DB forbidden for
  ordinary restore; S3 StreamingBody closed on all success/failure paths;
  restore runbooks corrected; build-only settings profile for collectstatic;
  CI installs PostgreSQL 18 client + GnuPG.
- Evidence before final CI: backup-focused **121 passed**, MinIO **3 passed**,
  production runtime **93 passed / 10 skipped**, full suite **1917 passed /
  39 skipped / 0 failed / exit 0**, coverage **87.89%**, Ruff/format/mypy/
  check/makemigrations clean. Prior CI run `48978375371` failed image/e2e/quality; logs required auth, reproducible local causes fixed. Independent code/security review of the review-fix diff: **accept** (no blockers/majors; minors fixed).

## 0.0zzzzzzz. Off-site backup rework — BA-OFFSITE-BACKUP-REWORK-001

- **Status: IMPLEMENTED — TECHNICAL VERIFICATION COMPLETE; SECOND-ROUND
  INDEPENDENT REVIEW ACCEPT (CODE + SECURITY); OWNER ACCEPTANCE PENDING; NOT PRODUCTION
  READY** (2026-12-12). Branch `security/BA-OFFSITE-BACKUP-REWORK-001` from
  `635a355d977d633b1973a3ff8bdd6bf3609f178b`; PR #12 remains Draft/Open/
  Unmerged; code commit `e05a11d5027aa3d0569e990ffd7936c91aa2c1bc`; no production deployment.
- BAENC v1/GPG AES-256/MDC, passphrase custody, S3 conditional create,
  checksum/read-back verification, single-PUT cap, atomic local finalize,
  layered read-only readiness, stale `RUNNING` cleanup, retention minimum and
  active-restore protection, full remote restore into a new DB, fail-closed
  production settings/preflight, and runbook/env updates are implemented.
- Restore no longer requires remote freshness; readiness uses a separate
  `BACKUP_RESTORE_MAX_AGE_HOURS` (2160h) and `BACKUP_RESTORE_STALE_HOURS`
  (24h), so a daily backup does not invalidate quarterly restore evidence.
- Evidence: backup **121 passed**, MinIO S3 **3 passed**, production runtime
  **93 passed / 10 skipped**, full suite **1917 passed / 39 skipped /
  0 failed / exit 0**, Ruff/format/mypy/check/makemigrations clean, Compose
  and shell syntax valid; staging 11 healthy, backups unchanged.
- Residual: owner provider/bucket/credentials, object lock/lifecycle and
  production restore drill; no multipart (>5 GB (5 000 000 000 bytes) fails closed); no GitHub CI
  or Draft PR yet. Python 3.14 PEP 758 makes `except A, B:` valid; the first
  candidate audit's syntax-error claim was false.

## 0.0zzzzzz. Production gates readiness — BA-PRODUCTION-GATES-READINESS-001

- **Status: PARTIALLY COMPLETED — TECHNICAL GATES HARDENED; DRAFT PR/CI
  PENDING; NOT PRODUCTION READY** (2026-12-12). Branch
  `security/BA-PRODUCTION-GATES-READINESS-001` from
  `8f1d7aa6e197ca59b79e31056087bcb32e02069f`; code commit `b08b3f56bf85f4de245c16063d34fbfe77f244d6`.
- Browser publish evidence is validated against the exact current runtime
  hash, browser provenance and required checks, with a 7-day freshness bound;
  CRM and update/reuse paths reject missing evidence. Rollback keeps the
  historical static-evidence exception only for already published versions.
- Runtime gate host binding, empty-domain fail-closed, deterministic
  full-domain resolution, repeated slash/NUL rejection and Nginx
  internal/header checks are covered by tests.
- Dockerfile now uses `npm ci` with `package-lock.json`; production preflight
  enforces browser flags, `BROWSER_AUTOTEST_INSECURE_TLS=false` and positive
  report max age.
- Evidence: **230 collected / 220 passed / 10 skipped / 0 failed** targeted;
  Ruff/format/mypy/check/makemigrations clean; staging backup restore into a
  temp DB verified; staging 11 healthy and 3 published; runtime gate measured
  at 771 gate calls for 771 requests. CI and Draft PR remain pending.
- Residual blockers: production browser topology/e2e not run; off-site backup
  implementation absent at target SHA (candidate branch
  `origin/infra/ARCADE-BACKUP-OFFSITE-001-main` outside this branch); owner
  DNS/TLS/SMTP/legal/SSH inputs; Draft PR auth; protected env-template lines
  not committed.

## 0.0zzzzz. Owner-approved SEO index policy — implemented 2026-12-05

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
- Sitemap index/maps are limited to the existing ready-locale registry (active
  EN plus active languages with `ui_ready_at`); non-ready locales are not
  advertised. Empty genres, non-published games and untranslated/empty
  ContentPages are excluded. No translations or readiness statuses changed.
- No migration was added. Data model limits are documented: games in a ready
  locale without a localized game translation use the existing English
  fallback/coverage badge; leaderboard-page indexing remains an owner-policy
  decision.
- Evidence: focused SEO/index/sitemap **58 passed**; broader catalog/genre/
  content/portal/home **191 passed**; account/core/legal **64 passed**; full
  fresh-DB **1777 collected/1755 passed/22 skipped/0 failed/errors** (CI
  `47506017229`); browser E2E passed; Ruff/format/mypy/
  makemigrations clean. Code and security reviews **ACCEPT**.

## 0.0zzzz. Owner-private hidden PB visibility — implemented 2026-12-05

- **Status: IMPLEMENTED — OWNER-PRIVATE HIDDEN RESULT; CODE/SECURITY REVIEWS
  ACCEPT; GITHUB ACTIONS GREEN; OWNER ACCEPTANCE PENDING; NOT PRODUCTION
  READY.** Branch `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11
  Draft/open on base `infra/ARCADE-PRODUCTION-RUNTIME-001`; start
  `ed083abad013969f7e0c70c49de17d64a83b5915`; implementation
  `7e61f6dfc8ae37d2eaa473e867a30a4c54d50734`.
- OD-PB-001 remains the product decision: public PB/leaderboard only
  `is_public=True`; hidden `LeaderboardEntry`/`GameResult` is shown only to
  its owner in the authenticated profile with explicit EN/RU “Hidden result”
  markers and no public rank. Public APIs and rank calculations keep their
  existing `is_public=True` filters.
- Public and hidden rows can coexist: the public PB remains the ranked
  `best_value`; the hidden value/date is shown separately as
  `hidden_best_value`/`hidden_achieved_at`. Current-epoch and published-game
  filters apply; stale/unpublished, quarantined and test hidden rows are not
  exposed. Playtime remains independent of visibility. The profile response
  is `Cache-Control: private, no-store`.
- Data-only migration `i18n.0022` seeds the EN/RU marker; no schema change.
  This does not add a production hide/privacy writer; hidden rows remain
  dormant until such a flow exists.
- Evidence: targeted profile **14 passed**; leaderboard/results **43 passed**;
  full fresh-DB **1768 collected / 1747 passed / 21 skipped / 0 failed/errors**
  in CI quality job `47496357268`; browser E2E passed in the same run;
  Ruff/format/mypy clean. CI run `47496357268` on implementation SHA
  `7e61f6d` completed all five jobs successfully. Independent code and
  security reviews **ACCEPT** (delta reviews **ACCEPT**). No legal approval,
  merge, deployment, Production Ready claim or owner acceptance.

## 0.0zzz. Legal closeout and owner input register — implemented 2026-12-04

- **Status: IMPLEMENTED — COOKIE INVENTORY CORRECTED; OWNER/LEGAL INPUTS STILL
  NOT PROVIDED; LOCAL AND GITHUB ACTIONS VERIFICATION GREEN; NOT PRODUCTION
  READY.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11 Draft/open on base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; start
  `601662e9f9711f20ba50cf719a620a9a6b99ccf7` (final legal package head);
  implementation `191bc6b75514526f04f94a2feb3d77ef21c20ee1`; docs `b13e39b`;
  final docs-only `a592229`; metadata reconciliation `136ee17` with CI
  `47383578633`; final metadata baseline `46b766e` with CI `47386124716`.
- Factual cookie inventory: `django_language` is **not** set by the legal pages
  or URL language switcher. It is set only by `game_play()` in
  `apps/catalog/views.py` as a session cookie (`max_age=None`), Path=/, Secure
  on HTTPS, SameSite=Lax, for the unprefixed game session API. Browser E2E now
  verifies the actual cookie context and `Set-Cookie` behavior; the Privacy
  Notice row was corrected. No new language endpoint/cookie setter was added.
- `docs/decisions/LEGAL_AND_INFRA_OWNER_INPUTS.md` created: all controller,
  legal-text, version, provider, game-right, R-095 retention and
  infrastructure fields are explicitly `NOT PROVIDED`; no invented values.
- R-094 remains **OPEN** (owner/legal approval and placeholders); R-095 remains
  **OPEN** (acceptance-record retention after anonymisation). The production
  gate checks draft markers and a strict label shape, but a syntactically valid
  label is not proof of legal approval.
- Historical evidence preserved separately: previous legal package start
  `cce1c52`, implementation `15fd322`, docs `7385d19`; previous full suites
  1675/21, 1687/21 and 1739/21; old CI runs remain historical points.
- Evidence: targeted legal/retention **69 passed**; legal browser E2E
  **7 passed** including actual cookie/Set-Cookie assertions; full fresh-DB
  **1739 passed, 21 skipped, 0 failed/errors, exit 0** (1760 collected).
  CI runs `47375676794` on `b13e39b`, `47378902530` on `a592229`,
  `47383578633` on `136ee17` and `47386124716` on `46b766e` each completed
  all five jobs successfully. The sequence after `b13e39b` — `a592229`,
  `136ee17`, `46b766e` and the record-finalization changes — is docs-only.
  The full suite belongs to the tested tree ending at `b13e39b`; it was not
  re-run after that tree, and 1739/21/0 is not a new result for the later
  docs-only commits. No legal approval, merge or deploy.

## 0.0zz. Minimum legal pages — implemented drafts 2026-12-04

- **Status: IMPLEMENTED — DRAFT TEXTS AND OWNER/LEGAL APPROVAL PENDING;
  LOCAL AND GITHUB ACTIONS VERIFICATION GREEN; NOT PRODUCTION READY.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11 Draft/open on base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; start
  `cce1c5263d962dfc9187d984374d98277edfa822`; implementation
  `15fd3224742aca2d96aa482768e81bb3bac03b35`; docs `7385d19`; final legal
  package head `601662e`.
- Public EN drafts: `/en/legal/terms/` (combined Terms & Game Rules) and
  `/en/legal/privacy/` (Privacy Notice with cookies section). Legacy
  `/legal/terms/` and `/legal/privacy/` return 302 to a ready locale; RU/DE/
  NL/FR/ES are not advertised as legal-ready and redirect to EN. Canonical/
  hreflang list ready locales only; draft legal pages are absent from sitemaps.
- Visible “Draft — pending owner/legal approval” banner while versions are
  draft. Registration and footer links are locale-aware; both consent
  checkboxes are mandatory; the exact displayed `TERMS_VERSION`/
  `PRIVACY_VERSION` values are stored with `accepted_at`; marketing remains
  separate and optional. Historical acceptance rows are not rewritten.
- Production fail-closed gate: `manage.py check` returns `core.E001`/`E002`,
  and WSGI/ASGI startup raises `ImproperlyConfigured` while versions are
  draft/unapproved. Staging disables enforcement for draft preview with
  `BA_NOINDEX`.
- Privacy inventory covers account/login, password hash, optional email,
  profile/theme/language, sessions/results/leaderboards, ratings/moderation,
  security events, recovery/deletion tokens, acceptance records, IP-derived
  hashes, rate-limit counters and encrypted backups. Cookie table lists
  `sessionid`, `csrftoken`, `django_language`, `ba_theme`, `ba_anon`;
  `django_language` is set only by the game play view as a session cookie
  (see the closeout section). No advertising/tracking cookies were added.
- Owner/legal inputs remain blank/gated: controller identity/address/contact/
  representative, jurisdiction, effective date, version labels,
  liability/legal bases/transfer safeguards, processors, game rights,
  moderation/acceptance retention and RU completeness. No legal approval or
  Production Ready claim is made.
- Retention policy fixed at exactly 7 days from `terminal_at`; settings/env
  values (missing, zero, invalid, shorter, longer) are ignored; `GameImportDraft`
  is unchanged.
- Evidence: targeted legal/retention **69 passed**; legal browser E2E
  **5 passed**; production runtime gate E2E **1 passed**; full fresh-DB
  **1739 passed, 21 skipped, 0 failed/errors, exit 0** (1760 collected);
  Ruff/format clean; mypy 425 files; JS 47/47; Django check clean; production
  `check --deploy` and WSGI/ASGI startup fail closed on drafts. Code and
  security reviews **ACCEPT** after fixes. Final legal package head
  `601662e` has CI run `47353801409` (all five jobs success); earlier runs
  `47348528816` and `47351144425` are separate historical points. Final
  docs-only addendum is recorded in the package report and PR #11.

## 0.0zy. Owner decisions and candidate retention — implemented 2026-12-04

- **Status: IMPLEMENTED — LOCAL TECHNICAL VERIFICATION COMPLETE AND GITHUB
  ACTIONS GREEN; INDEPENDENT CODE/SECURITY REVIEWS ACCEPT (delta); OWNER
  ACCEPTANCE PENDING; not Production Ready.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11 Draft/open;
  start head `c9f1b6fc627f73b0977be8146fd63501f5fd7af5`; implementation SHA
  `645217cdb4420552b01ea921dc79c828a7c5a850`; docs SHA
  `d57a2d2ccbd0e4cbf44c864308800569e0e7ef0d`; final package head
  `cce1c5263d962dfc9187d984374d98277edfa822` (start of
  `ARCADE-LEGAL-MINIMUM-PAGES-001`).
- Owner decisions A.17/F recorded: four-game launch target, EN fallback and
  manual language switch, current Live Room rates/5-min forfeit/120-s claim,
  Part B post-launch deferral, public-only PB/hidden owner-private rule, SEO
  index/noindex policy, minimum legal documents, daily encrypted off-site
  backup targets (30 days, RPO/RTO <=24 h), and infrastructure values still
  unselected. Decision records do not mean production readiness.
- Candidate retention is now 7 days from `terminal_at` for
  `cancelled`/`expired`/`failed`; `expires_at` does not shorten it; missing
  terminal timestamps are not deleted early; `blocked`/open candidates are
  untouched. Migration `pipeline.0005_candidate_terminal_at` gives legacy
  terminal rows a conservative migration-time timestamp.
- Published/current/rollback versions and publication audit remain protected;
  private runtime/assets are deleted after commit; `GameImportDraft` remains a
  separate 7-day retention.
- Targeted retention/snapshot/pipeline regression: **95 passed**; full
  fresh-DB **1687 passed, 21 skipped, 0 failed/errors, exit 0**; production
  module 86; Ruff 580; mypy 422. Code/security delta reviews ACCEPT. CI run
  `47325517533` on the docs tree `d57a2d2` and final CI run `47327529310` on
  `cce1c52` each completed all five jobs successfully. The 1687/21/0 figure
  belongs to the tested local tree; the final PR head is `cce1c52`. Full
  evidence is in the package report and PR #11.
- Next bounded package: `ARCADE-LEGAL-MINIMUM-PAGES-001` (implemented drafts;
  owner/legal approval still gates production); external
  production/staging/backup/email/monitoring gates remain open.

## 0.0zx. Snapshot taxonomy delete protection — implemented 2026-12-04

- **Status: IMPLEMENTED — LOCAL TECHNICAL VERIFICATION COMPLETE AND GITHUB
  ACTIONS GREEN; INDEPENDENT REVIEW AND OWNER ACCEPTANCE PENDING; not
  Production Ready.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11 Draft/open;
  start head `67217f70878f56fae6957fb1415537957593e773`; implementation SHA
  `849fdea74e19bb40796be18aed069c6f8987890d`.
- Root cause: snapshot FKs to `Genre`/`Tag`/`Language` used `CASCADE`; CRM
  deletion checked only active links, so the ORM collector removed historical
  or candidate snapshot rows. Database constraints were `NO ACTION` but did
  not affect the ORM behavior.
- Fix: three snapshot FKs now `PROTECT`; `delete_genre()`/`delete_tag()` check
  snapshot references and catch `ProtectedError`; audit occurs only inside
  the transaction. Migration `catalog.0018` is state-only and reversible.
- A–E scenarios (historical tag/genre, candidate, language, retention) pass;
  existing taxonomy/publishing/rollback/immutability suites pass; full
  fresh-DB **1675 passed, 21 skipped, 0 failed/errors, exit 0**; production
  module 86 passed; Ruff 580; mypy 422. GitHub Actions run `47273489907` on
  `74fed39` all five jobs successful; final CI/SHA are in the integration
  report and PR #11.
- R-091 mitigated in code/tests; production deployment and independent
  review remain outstanding.

## 0.0zw. Production runtime gate integration — verified 2026-12-03

- **Status: TECHNICAL INTEGRATION VERIFIED — INDEPENDENT REVIEW PENDING;
  NOT PRODUCTION READY.** Branch
  `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11 Draft/open, base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`. PR #6/#9/#10 unchanged.
- Real path Nginx 1.29.8 → auth_request → Gunicorn 27.0.1 → Django 5.2.19
  (`settings.prod`) → PostgreSQL 18, with Redis; current 200, old/candidate/
  hidden/wrong-host/unknown denied, traversal denied, spoofed headers denied,
  private/internal paths 404.
- Earlier apparent hang was missing Redis cache (`LanguagePrefixMiddleware`),
  not Gunicorn. Default cache has 1 s connect/read timeouts; exact
  `/internal/runtime-gate` bypasses language middleware. Gate proxy sends
  `X-Forwarded-Proto: https`; PostgreSQL unavailability fails closed.
- Automated `tests/e2e/test_production_runtime_gate_e2e.py` covers the matrix
  with status/body checks, Redis pause/stop, PostgreSQL stop, redaction and
  request IDs; connected to the existing e2e job via `make e2e`.
- R-083 partially closed; error_log residual and staging/production deployment
  remain. Evidence: production module 86 passed; full fresh-DB **1670 passed,
  21 skipped, 0 failed/errors, exit 0**; automated E2E **1 passed, exit 0**;
  Ruff 579 files; mypy 422; JS 47/47. Implementation SHA
  `bb926b1df03f33f71f8015ea6772f428358d82a1`; final CI/SHA are in the
  integration report and PR #11. Actions run `47264025980` on `2bbabc3`:
  all five jobs successful.

## 0.0zr. Production runtime foundation — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001` on
  `infra/ARCADE-PRODUCTION-RUNTIME-001`, base
  `662e5134e0adfa189cf0b261b6521e4b0783a437`; no merge, no real deployment.
- Added a production compose overlay with isolated project/volumes,
  `.env.production` override, immutable `sha-<git SHA>` app image, digest
  pins, nginx-only public ports, proxy/autotestnet isolation and one
  migration/static release path; production Nginx template + allowlist
  renderer with TLS/unknown-Host/portal-games separation; production env
  contract; protected release state; release and application-only rollback
  scripts/runbook.
- Verification: targeted production tests **25 passed** on host (real
  `docker compose config`, `nginx -t`, live Host/TLS routing and live Nginx
  re-resolution after web recreation), **21 passed + 4 Docker-dependent
  skips** in the web container; existing compose tests **13 passed**, JS
  **47/47**; full fresh-DB **1533 tests: 1508 passed, 25 skipped, 0
  failed/errors, exit 0**; ruff **pass**, mypy **414
  files success**, Django check **no issues**, makemigrations **no changes**;
  reviews **code ACCEPT + security ACCEPT (2nd pass; N1 fixed)**.
- GitHub CI/Draft PR **not created/verified**: SSH push auth exists, but
  `gh`/GitHub API token are absent, so a Draft PR cannot be created and CI
  (only `main` push or pull_request) cannot be triggered/verified. No real
  production deployment, domains, certificates, SMTP, S3 or server were
  available.
- PR #4 files were not modified; backup/restore remains separate. Rollback is
  application-only and never removes volumes, touches DB/schema/data or calls
  `pg_restore`/`migrate --fake`.
- Owner inputs: real portal/games domains, TLS certificates/paths, server
  IP/ingress, trusted proxy CIDRs/XFF policy, production secrets, SMTP, S3/CDN
  if required. Only direct public nginx XFF is supported.

## 0.0zs. Failed release recovery — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-RUNTIME-FOUNDATION-002` on
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; PR #6 remains Draft; no merge.
- Added protected `pending-release` state with candidate tag/SHA,
  last-known-good tag, timestamp and phase. It is written after
  build/infra/check and before migrations; failed releases never enter
  successful history. New releases refuse unresolved pending. Pending rollback
  targets last-known-good (not `history[1]`), clears pending only after health,
  and leaves successful history unchanged. Success commits history first, then
  marks pending committed and clears it; interrupted commits are reconciled.
  No automatic DB/schema/application rollback is performed.
- Verification: targeted production tests **42 passed** host (real compose/
  nginx/routing/re-resolution), **38 passed + 4 Docker-dependent skips** in the
  web container, JS **47/47**; full fresh-DB **1550 tests: 1525 passed, 25 skipped, 0 failed/errors, exit 0**;
  ruff **pass**, mypy **414 files success**, Django check **no issues**,
  makemigrations **no changes**; reviews **code ACCEPT + security ACCEPT
  (no blockers/majors; M1/M2 addressed)**.
- GitHub: branch pushed; PR #6 remains Draft and its head is updated; the
  Actions `pull_request` run is triggered. `gh`/write-capable token are absent,
  so the PR description/draft state cannot be edited via API; exact CI status
  is in the task report.
- No real production deployment, domains, certificates, SMTP, S3 or owner
  infrastructure values are available. Rollback remains application-only and
  does not touch DB/schema/data/volumes.

## 0.0zv. Production stack integration fix 003 — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-003` on PR #6 branch; PR #6
  remains Draft/open, no merge or deployment.
- Reproduced with real Compose 5.7.1: normal `compose --profile beat up -d
  --wait ... --scale beat=1` created `backup-secret-init-1`; the one-shot
  exited 0 but `up --wait` returned 1. Fixed by putting
  `backup-secret-init` in profile `backup-secret-init` and enabling that
  profile only in `prepare_backup_secret()`. Normal startup no longer creates
  the init container; controlled after-fix `up --wait` returned 0 and the
  secret was 0600 UID/GID 10001 in the app container.
- Verification: 84 production + 13 ZIP tests, actual compose service-selection
  regression, before/after runtime evidence; full merged fresh-DB **1636
  tests: 1616 passed, 20 skipped, 0 failed/errors, exit 0**. Independent
  reviews: **code ACCEPT; security ACCEPT**.
- Owner inputs unchanged; no production deployment.

## 0.0zu. Production stack integration fix 002 — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-002` on PR #6 branch; PR #6
  remains Draft/open, no merge or deployment.
- File passphrase mode now uses `BACKUP_PASSPHRASE_HOST_FILE` (absolute host
  source) and `BACKUP_PASSPHRASE_FILE=/run/backup-secret/backup_passphrase`
  (container path). A root-only `backup-secret-init` copies the Compose secret
  to a named volume as 0600 owned by app UID 10001; only `web`, `worker`,
  `beat`, `backup`, `restore-check` mount it read-only. `zip-worker`,
  `browser-autotest`, `nginx` get neither the secret nor the volume. Inline
  mode remains supported and the empty secret placeholder keeps config valid.
- Rollback now performs a read-only profile-aware Compose `ps` and fails
  closed on running/restarting/paused `backup`/`restore-check` before
  collectstatic, image inspect, init, recreation, pending or history changes;
  it never stops the job or starts profiles. Normal rollback still selects
  the previous immutable successful tag.
- Verification: 83 production + 13 ZIP tests; merged drill-004 production +
  ZIP 83 + 13; backup/restore subset 92; real merged container file-mode
  `manage.py check` passed; full merged fresh-DB **1631 tests: 1613 passed, 18
  skipped, 0 failed/errors, exit 0**. Independent reviews: **code ACCEPT after
  B1/B2 remediation; security ACCEPT;** exact SHAs/CI are in the final task
  report.
- Owner inputs remain unchanged and BLOCKED: real backup target/passphrase/
  credentials/restore drill, domains/TLS/server/SMTP/S3/CDN.

## 0.0zt. Production stack integration fix — implemented 2026-12-02

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**
  `ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-001` on PR #6 branch; PR #6
  remains Draft/open, no merge.
- Release/rollback/profile preflight now enforce the full PR #4 encrypted
  off-site backup contract; `.env.production.example` contains target,
  passphrase/file, forced flags, key ID and optional S3 credentials. Rollback
  fail-closes before collectstatic/recreate/state changes when
  backup/restore-check is running/restarting/paused, never stops the job and
  never starts profile services. `profile.sh` pins future profile jobs to the
  current immutable successful tag. `release.sh --bootstrap` is the explicit
  one-time first-deployment path while `/readyz` is still backup-degraded;
  normal releases still require `/readyz`.
- Verification: targeted production **62 passed** host and **58 passed + 4
  Docker-dependent skips** in the web container, ZIP compose **13 passed**;
  merged PR4 tree backup tests **92 passed**; full merged fresh-DB
  **1633 tests: 1608 passed, 25 skipped, 0 failed/errors, exit 0**; Ruff/mypy/Django/makemigrations clean; independent
  reviews **code ACCEPT + security ACCEPT** (no blockers/majors; bootstrap
  deadlock fixed).
- Refs/CI: PR #4 read-only `1d304ac`; PR #6 head updates later; CI exact SHA
  reported in final task report. Owner backup target/passphrase/credentials/
  restore drill and domains/TLS/server/SMTP/S3 remain BLOCKED.

## 0.0zu. Published-game draft isolation review fixes — 2026-12-03

- **Status: IMPLEMENTED — INDEPENDENT CODE/SECURITY REVIEW ACCEPTED
  (technical); OWNER ACCEPTANCE PENDING; NOT PRODUCTION READY.**
  `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001`
  continues Part A on branch `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`,
  existing Draft PR #10, base `957dd92608b2c0214ea91d4dae4ef4ce56191bea`,
  original HEAD `6ce830dca76df38f3556157e09a6b1c0684552e3`; review-fix commits
  `9b302e70e638cafd4b3a02a91383ac6d3bf54ef6` and
  `f89e64cdd122092cd1b513f59c1ef9736180f311`; docs closeout follows.
- Effective hash integrity: canonical SHA-256 covers all snapshot entities
  (catalog, translations, genres, tags, assets with metadata/declared SHA),
  effective tags/assets, live override flags/decisions and active additional
  genres. Asset bytes are verified against the frozen SHA/size before
  materialization; missing/invalid hash or SHA fails closed; hash comparison
  happens under row locks.
- Public runtime: candidate runtime is never served before commit. Nginx
  `auth_request` calls an internal Django gate that requires the exact current
  `runtime_hash` of a published game; the old current runtime remains
  available and on disk for rollback. Runtime cleanup protects only current,
  published-candidate and audited versions, not every `GameVersion`.
- Additional genres are snapshotted, materialized on publish/rollback and used
  by catalog filters. PostgreSQL triggers reject `UPDATE` on all snapshot
  tables, including `QuerySet.update()`; only initial `catalog_hash` fill is
  allowed.
- Candidate retention: **superseded by owner approval 2026-12-04** (top
  section; OD-CANDIDATE-RETENTION-001). Historical record: no normative term;
  cleanup was disabled by default and only a configured purge was
  terminal-only, audited, idempotent and current/published/audited-safe. Quota
  includes candidate roots.
- Capability tokens are redacted from nginx, Gunicorn and Django access logs;
  request IDs remain. Production nginx template must add the gate/log format
  in its own change.
- Independent review: code-reviewer **accept** (delta accept);
  security-auditor initial **reject** (nginx-normalization gate bypass,
  portal-host capability logs) → **delta accept** after fixes; its new minor
  (mixed-case paths) was fixed and tested. Technical review only; owner
  acceptance remains separate.
- Evidence: targeted **184 passed, exit 0**; full fresh-DB **1591 passed,
  11 skipped, exit 0** (1602 collected); ruff check/format,
  mypy 422, Django check, `makemigrations --check`, JS 47/47 and dev/e2e
  `nginx -t` passed locally; populated-DB upgrade rehearsal
  `UPGRADE_REHEARSAL_OK`; GitHub CI run **47103471099** on `f89e64c` — all
  five jobs **success**. A docs-only closeout commit follows; its CI is
  recorded in the final handoff.
- R-085/R-086 remain open/partial; no owner acceptance or Production Ready
  claim. Part B is not implemented. Report:
  `docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001_REPORT.md`.

## 0.0zt. Published-game draft isolation — implemented 2026-12-03

- **Status: IMPLEMENTED — INDEPENDENT CODE/SECURITY REVIEW ACCEPTED
  (technical); OWNER ACCEPTANCE PENDING; NOT PRODUCTION READY.** `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`
  (Part A) on branch `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`, exact
  base `957dd92608b2c0214ea91d4dae4ef4ce56191bea` (design branch/PR #9).
  Owner approved `PROP-LIFECYCLE-001…012` on 2026-12-03.
- Version-scoped immutable snapshots (`GameVersionCatalog`,
  `GameVersionTranslation`, `GameVersionGenre`, `GameVersionTag`,
  `GameVersionAsset`) plus materialized active projection; `Game.current_version`
  remains the only authoritative pointer.
- Published/hidden/archived updates and new-game imports produce a private
  `GameVersionCandidate`; active card, translations, assets, genres, tags,
  scores, ratings, leaderboards, slug and SEO stay unchanged until explicit
  publication. Hidden/archived publication preserves status unless the owner
  sends the explicit `publish_publicly=1` action.
- Candidate runtime and assets live outside public roots; browser autotest and
  CRM preview use a cookie-free `preview.<GAMES_DOMAIN>` origin with short-lived
  signed tickets. The portal host is rejected for runtime serving; public
  candidate URL without a token is denied.
- Direct draft/review imports also create an immutable snapshot, and the
  legacy backfill treats the newest draft/review version as the trustworthy
  active projection; later publication/rollback therefore materializes data
  instead of leaving a snapshot-less pointer.
- Existing `publish_version()` / `rollback_version()` gates remain
  authoritative: validation, browser evidence, mandatory first-version manual
  review, epoch decision, candidate readiness, conflicts and live override hash.
  `force` cannot bypass these gates.
- Legacy backfill creates a full snapshot only for the current version; all
  other versions are `legacy_snapshot=true`, and legacy publication/rollback
  fail closed. Active data and append-only publication audit are unchanged.
- Part B is **not implemented**: no `GameScheduledPublication`, Beat scheduled
  publish, claim/lease/reaper/retry, schedule cancel UI or automatic
  `Game.publish_at` migration. `Game.publish_at` remains deprecated legacy.
- Report and exact test evidence:
  `docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001_REPORT.md`.
  Affected selection 90 passed; full fresh-DB **1568 passed, 11 skipped,
  exit 0** (1579 collected); ruff/format, mypy 421, migrations/check, JS and
  dev nginx `-t` passed. GitHub CI/browser E2E/staging/production not run.
  Earlier design and reviews remain in
  `docs/foundation/ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001_REPORT.md`.

## 0.0za. CRM publish integration — completed 2026-11-29

- **Status: COMPLETED (technical); not owner-accepted.**
  `ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001`.
- Real-view test: ZIP upload → analysis/card/check → real step-up → wizard
  publish v1 → public detail/play → game-card publish v2 → public
  detail/play → rollback v1 → public detail/play; post-publish upload rejected
  with `V_PUBLISHED_UPDATE_BLOCKED`; malformed ZIP rejected with
  `V_ARCHIVE_BAD`. No permission/CSRF/throttle bypass and no canonical
  `LIVE_ROOM_GAMES` mutation.
- Evidence: targeted module **13/13**; full fresh-DB gate **1487 passed, 21
  skipped, 1 warning, exit 0, 1228.19 s**; ruff/format 560 files, mypy 414,
  JS 47/47, makemigrations no changes. Reviewer/security **ACCEPT** (minor
  wording/public-client findings fixed). No browser E2E claim; inline ZIP
  fixture is test-only.
- Report: `docs/foundation/ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001_REPORT.md`.
  Next READY: `ARCADE-BACKUP-OFFSITE-001`.

## 0.0z. Website completion priority — strategic correction 2026-11-29

- **Owner priority changed:** finish Breaktime Arcade as the complete,
  launch-ready website first; AI Headquarters expansion is deferred. AI HQ is
  retained only as the bounded development/QA substrate for website work.
- Full audit and ordered plan:
  [`WEBSITE_COMPLETION_MASTER_PLAN.md`](WEBSITE_COMPLETION_MASTER_PLAN.md).
  Verdict: substantial dev/demo product; **not launch-complete**.
- **Historical 2026-11-29 website audit (superseded 2026-12-04):** P0 blockers
  legal/static content and consent were not implemented
  (`/en/legal/terms/` = 404; `apps/content` legal/urls/views empty);
  `compose.prod.yml` and `infra/nginx/prod.conf.j2` were 0 bytes at that
  snapshot; production backup/DR and monitoring were absent; real transactional
  email provider missing; published-game update blocked and scheduled publish
  unfinished; launch catalogue/rights and final current-HEAD/staging QA open.
  Current status: Part A/production runtime template are implemented on Draft
  PR #11; scheduled publish is owner-approved post-launch; legal/backup/email/
  monitoring/staging gates remain as described in the current master plan.
- Immediate site-critical defects found live: `web` was 502 because
  `apps/gameplay/api/throttling.py` was mode 600 (fixed by restoring 644 and
  restarting web; `/en/` and `/healthz` now 200); `worker` was false-unhealthy
  because the healthcheck's `celery inspect ping -t 5` deadline was too short
  (healthcheck now `-t 10`, 25 s timeout; healthy). `make up` starts Beat
  (base `beat` plus dev-lite `manual` profiles merge); all three 5-minute
  tasks were observed, `rooms-expire` completed 40 expired/54 cleaned, the
  backup task succeeded and `/readyz` is ready. Report:
  `docs/foundation/ARCADE-LIVE-BEAT-VERIFY-001_REPORT.md`.
- Source-permission regression test added; missing/stale backup now fails
  readiness when backup checking is enabled. Public static content route
  `/<lang>/pages/<slug>/` and language-specific sitemap entries implemented
  with tests. Legal draft pages and the production fail-closed version gate
  are now implemented in `ARCADE-LEGAL-MINIMUM-PAGES-001`; owner/legal
  approval of texts and real deployment remain P0.
- Current-HEAD full fresh-DB gate: **1487 passed, 21 skipped, 1 warning,
  exit 0, 1228.19 s**. The reuse-db gate still has two false card failures
  from missing `i18n.0021` seed data; that is a P2 test-infrastructure
  reliability item, not a product failure.
- Queue: **55 COMPLETED / 19 BLOCKED / 1 RUNNING**. The next category-A task
  `ARCADE-BACKUP-OFFSITE-001` started timer-triggered at 21:45:28 MSK; the
  prior non-website eventLog, accounts-E2E and rating-E2E tasks were deferred,
  not deleted. No AI HQ expansion, automatic unrelated READY consumption, or
  rate changes.

## 0.0y. Real logging handler failure — implemented 2026-11-29

- **IMPLEMENTED (technical candidate); trusted checks/QA/review/security
  pending; not owner-accepted; R-075 OPEN; no production/staging or external
  alert claim.** `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001` (tests/docs only,
  dependency `f0589512`).
- Adds real-sink tests in
  `tests/unit/test_throttle_failopen_counter.py`: a real `logging.Handler`
  whose `emit` raises and a real `logging.Formatter` that raises (driven by a
  handler that does not swallow the failure). With `RedisError` forced, no
  exception escapes `allow_request`; fail-open returns `True`, fail-closed
  returns `False`, the exact `(scope, exception class, fail_closed)` counter
  increments by one, and the bounded event carries only
  `event`/`scope`/`error`/`fail_closed`/message with no raw
  IP/user/session/guest/exception text.
- A control proves the real sink failure escapes ordinary logging dispatch
  (guard tests are not vacuous); a restoration test proves handlers, level,
  `propagate`, `disabled` and global `logging.disable` are restored in
  `finally`. Existing mocked-logger tests are unchanged. No production code,
  rate, settings, permission, CSRF, CSP, fail-open, schema or alert change.
  Report:
  `docs/foundation/ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001_REPORT.md`.

## 0.0x. Command-subject HTTP 429 coverage — implemented 2026-11-29

- **IMPLEMENTED (technical candidate); trusted checks/QA/review/security
  pending; not owner-accepted; R-074 OPEN; no production/staging claim.**
  `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001` (tests/docs only,
  dependency `fe50b6c`).
- New
  `test_live_rooms.py::test_room_command_subject_primary_http_429_and_retry_after`
  drives a real room member through the real `RoomCommandView`: after a real
  allowed command creates the subject key, the `rooms_command` bucket is filled
  to the settings cap (120/min) and the next command returns HTTP 429,
  `E_RATE_LIMIT` and a `Retry-After` header.
- Telemetry is asserted to carry only `scope=rooms_command`,
  `layer=subject`, `window` and `suppressed` — no `retry_after`, raw IP, user,
  session or guest identity. A different client IP still gets 429 (subject is
  primary); the exact subject-denial counter is 2, proving the second denial
  was counted and suppressed by the bounded log window. Cache cleaned in
  `finally`.
- `RoomLeaveView` shares the same `rooms_command` subject bucket and the same
  `rooms_command_ip` IP bucket; leave's IP-layer 429 was already covered.
  No rate, settings, permission, CSRF, CSP, fail-open, schema or alert change.
  Report:
  `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001_REPORT.md`.

## 0.0w. Command load and logger guard — completed 2026-11-29

- **COMPLETED (technical)** `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001`
  (`fe50b6c`, timer-triggered): deterministic event-driven replay of the real
  command subject/IP classes for one full 12-player room behind one IP.
  Measured `round_phase_events` 61/61/0/0, `ip_boundary_events`
  1200/1200/0/0 and `subject_cap_envelope` 1440 offered/1200 allowed/0
  subject 429/240 IP 429: the `rooms_command_ip` 1200/min bucket binds before
  the 12 × 120/min subject caps above 100 commands/min/player average.
  Recommendation only (minimum 1440/min, prefer 1800/min); rates unchanged.
  Trusted sandbox full pytest/ruff/mypy/makemigrations/JS exit 0; QA PASS;
  independent reviewer ACCEPT with no findings; independent security audit
  ACCEPT with four minor/informational findings. Not owner-accepted; R-074
  remains open. Actual HTTP 429/`Retry-After` is covered by existing
  integration tests; command-subject HTTP and multi-room command replay are
  separate READY tasks. Report:
  `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001_REPORT.md`.
- **COMPLETED (technical)** `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001`
  (`f0589512`, timer-triggered): `contextlib.suppress(Exception)` guards the
  rate-limited `logger.error` so a broken handler/formatter cannot escape
  `allow_request`; exact counter and fail-open/fail-closed decisions are
  unchanged, logging stays outside the lock. Two new tests with a raising
  logger prove both policies, exact deltas and bounded identity-free fields.
  Trusted sandbox full pytest/ruff/mypy/makemigrations/JS exit 0; QA PASS;
  independent reviewer ACCEPT (one minor); independent security audit
  ACCEPT (two minor and one informational). Not owner-accepted; R-075 remains
  open.
- Queue: **3 READY / 15 BLOCKED / 50 COMPLETED**. New READY tasks are
  `ARCADE-ROOM-THROTTLE-COMMAND-MULTI-ROOM-001`,
  `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001` and
  `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001`; all are tests/docs-only and
  require no rate, permission, product-policy or production-infrastructure
  change. R-074/R-075 stay open; no production/CGNAT measurement or external
  alert is claimed.
- The WSL timer actually triggered the 15:00 and 15:30 slots (the latter
  started 15:29:13 within `AccuracySec=1min`); the 15:00 run completed the
  command-load task at 15:23:46 and the 15:29 run completed the logger guard
  at 15:47:33. The timer was paused at 15:48:29 for this closeout, the
  closeout commit `b127409` was pushed to the feature branch, and the timer
  was re-enabled at 15:57:13 with `ActiveState=active`, `SubState=waiting`
  and `NextElapse=16:00:00 MSK`; it was paused again at 15:57:24 only to
  record this evidence and then re-enabled.

## 0.0v. Bounded room-throttle denial logs — 2026-11-29

- **Status: COMPLETED (technical, `1faf31c`, timer-triggered); QA PASS;
  reviewer ACCEPT (3 minor); security audit ACCEPT (3 minor); not
  owner-accepted; limits unchanged.**
  `ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001`.
- Room subject/IP denials increment an exact process-local
  `(scope, layer)` counter; at most one bounded `room.throttle.rejected` event
  is emitted per 60-second window with `scope`, `layer`, `window` and
  `suppressed` only. `retry_after` is no longer in the event; 429 responses
  keep the `Retry-After` header.
- Raw IP/user/guest/session identity is omitted (not hashed); telemetry is
  best-effort and cannot change allow/deny or fail-open decisions.
- Full pytest, ruff/format (539 files), mypy (414 files), makemigrations and
  JS 47/47 exit 0; no external alert claimed;
  `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` remains BLOCKED.
- Report: `docs/foundation/ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001_REPORT.md`.
  R-074/R-075 remain open; no target-environment sample.

## 0.0u. READY queue for R-074/R-075 — 2026-11-29

- Owner directive created two READY tasks and two BLOCKED tasks; after the
  timer-triggered cycles: **3 READY, 15 BLOCKED, 50 COMPLETED**.
- **COMPLETED (technical)** `ARCADE-ROOM-THROTTLE-OBSERVABILITY-001`: trusted
  sandbox full pytest exit 0, ruff/format exit 0, mypy exit 0 (414 files),
  makemigrations no changes, JS 47/47; QA **pass**; independent reviewer
  **accept** with two minor findings; independent security review **ACCEPT**
  with no findings. Candidate/merge commit `504cd8b`. Not owner-accepted, not
  Production Ready; R-074 remains open.
- **COMPLETED (technical)** `ARCADE-THROTTLE-FAILOPEN-COUNTER-001`:
  process-local counter + existing rate-limited event; full pytest/ruff/mypy/
  makemigrations/JS exit 0; QA **pass**; reviewer **accept** (3 minor);
  independent security review **ACCEPT** (2 minor). Commit `92f212d`; not
  owner-accepted.
- **COMPLETED (technical)** `ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001`
  (`1faf31c`, timer-triggered): one bounded event per `(scope, layer)` 60s
  window with `scope`/`layer`/`window`/`suppressed`; exact process-local
  counter; full pytest/ruff/mypy/makemigrations/JS exit 0; QA pass; reviewer
  accept (3 minor); security audit ACCEPT (3 minor). Not owner-accepted.
- **COMPLETED (technical)** `ARCADE-THROTTLE-FAILOPEN-HARDENING-001`
  (`b3b1e75`, timer-triggered): 60s log limiter under counter lock; OSError +
  32-thread tests; whitelist convention documented; QA pass; reviewer accept;
  security audit **ACCEPT** (3 minor, including a logger-handler guard
  follow-up). Not owner-accepted.
- **COMPLETED (technical)** `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001`
  (`fe50b6c`, timer-triggered): deterministic event-driven command replay
  against the real command subject/IP buckets, rates read from settings.
  Measured 61/61/0/0 (`round_phase_events`), 1200/1200/0/0
  (`ip_boundary_events`) and 1440 offered/1200 allowed/0 subject 429/240 IP
  429 (`subject_cap_envelope`): the 1200/min IP bucket binds before the 12 ×
  120/min subject caps above 100 commands/min/player average. Recommendation
  only (minimum 1440/min, prefer 1800/min); no rate change. Trusted checks
  exit 0; QA PASS; reviewer ACCEPT no findings; security ACCEPT (4
  minor/informational); not owner-accepted; R-074 open. Report
  `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001_REPORT.md`.
- **COMPLETED (technical)** `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001`
  (`f0589512`, timer-triggered): guard the fail-open event logger itself; QA
  PASS; reviewer ACCEPT (1 minor); security audit ACCEPT (2 minor, 1
  informational); R-075 open.
- **READY** tests/docs-only safety tasks:
  `ARCADE-ROOM-THROTTLE-COMMAND-MULTI-ROOM-001`,
  `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001` and
  `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001`; no rate, product-policy,
  permission, secret or production-infrastructure change.
- **BLOCKED** `ARCADE-PRODUCTION-PROXY-TRUST-001`: production topology,
  trusted proxies, XFF policy, config generation and staging-like target are
  absent; do not copy dev/staging.
- **BLOCKED** `ARCADE-THROTTLE-FAILOPEN-MONITORING-001`: Sentry is optional,
  `SENTRY_DSN` is empty in examples/scripts and alert routing/owner/SLO are
  undefined; alert acceptance cannot be verified.
- Task creation is not completion; all other READY/BLOCKED statuses still
  require an actual orchestrator run and evidence.

## 0.0t. WSL autonomy units — diagnosis 2026-11-29

- **Status: COMPLETED/ACTIVE — timer enabled/active with OnCalendar and real
  timer-triggered runs; service inactive/waiting for the next calendar slot.**
- The timer triggered service runs at **13:20:24**, **13:39:58** and
  **14:33:30** MSK; the latter completed
  `ARCADE-THROTTLE-FAILOPEN-COUNTER-001` and subsequent hardening cycles.
  The original monotonic-only timer had `SubState=elapsed`/`NextElapse=infinity`;
  the canonical timer now includes `OnCalendar=*-*-* *:00,30:00`.
- Missing timer root cause: at diagnosis `~/.config/systemd/user` contained
  only the service symlink; `is-enabled` returned `No such file or directory`.
  Journal shows a manually started timer ran every 30 min (06:07–10:08) and was
  stopped at 10:17; because it was never persistently linked/enabled, it was
  absent after that stop. Added `autonomy/vps/wsl/install.sh` (idempotent,
  links both units, refuses unrelated files, checks unit/dir ownership and
  group/other-writable bits, daemon-reload, no enable/start) and ran it. Timer
  now `LoadState=loaded`, `UnitFileState=linked`, `ActiveState=inactive`;
  `is-enabled` prints `linked` (exit 1, not enabled), `list-timers` lists none.
  WSL package unit tests: **13 passed**; ruff clean. Security audit: ACCEPT
  with minors M2–M4; M2 mode-bit checks (`find -perm /022`) implemented, M3
  env 0600 documented, M4 monotonic-timer caveat documented. Independent code
  review initially rejected the invalid `-o`/`-g` permission test; after the
  fix — delta **ACCEPT**.
- Service `failed` cause: `autonomy.orchestrator._assert_main_clean` requires a
  clean `main`; the repo is on `feature/ARCADE-HOME-DISCOVERY-001`, so the unit
  exits 2. ExecStart (`.venv/bin/python`, orchestrator import), `claude`
  2.1.332 on the unit PATH, `~/.config/ba/deepseek.env` (0600) and
  `systemd-analyze --user verify` were checked; the unit itself is valid.
  Service was reset from `failed` to `inactive` (`Result=success`,
  `ExecMainStatus=0` after reset; no successful run).
- The earlier timer runs were failures, not evidence of a working heartbeat.
  `reset-failed`/`linked`/`Result=success` are not proof. Autonomy remains
  unconfirmed until a real timer-triggered service run appears in the journal.

## 0.0s. Live Room secondary throttling — 2026-11-29

- **Status: TECHNICALLY ACCEPTED FOR DEVELOPMENT (owner 2026-11-29) / NOT
  PRODUCTION READY / FINAL OWNER ACCEPTANCE OPEN; R-074/R-075 open.**
  `ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001`, base `fc2397d`.
- `read`, `command` and `leave` now have IP-secondary buckets
  (`rooms_read_ip` 1800/min, `rooms_command_ip` 1200/min) in addition to the
  unchanged subject-primary buckets; `leave` shares the command IP bucket.
  Create/join keep the existing `rooms_ip` 300/hour.
- Non-boolean `ready` payloads now return `E_INVALID_PAYLOAD` instead of being
  coerced to a truthy value.
- New targeted tests **5 passed**; live-room integration set **62 passed**;
  ruff/format/mypy/makemigrations clean; full fresh-DB gate **1462 tests:
  1441 passed, 21 skipped, 0 failed/errors, exit 0, 1656.27 s**; isolated
  live-room browser E2E **4 passed, exit 0, 340.01 s**; code review and
  security audit **ACCEPT**.
- Additional R-074/R-075 verification (2026-11-29): the cartridge polls every
  1200 ms (50 reads/min/player, 600/min per 12-player room); `rooms_read_ip`
  1800/min supports exactly **3** full rooms per IP, while 4+ rooms need
  2400/min and would get false 429s. The 1799/1800 boundary test passes.
  Fail-open read+command are confirmed when the throttle cache raises
  `RedisError`; dev/e2e/staging IP trust is confirmed, but
  `infra/nginx/prod.conf.j2` is a 0-byte placeholder and no fail-open alert
  exists. Both risks remain open; report
  `docs/foundation/ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001_R074_R075_VERIFICATION.md`.
- Residuals: bets are an owner product decision; GET `read_room` presence/sweep
  and per-phase timeout remain; R-074/R-075 remain open, not production-ready.

## 0.0r. Card experience and LR-3 option B — 2026-11-29

- **Status: ACCEPTED (owner product acceptance 2026-11-29); technical
  evidence: independent code review and security audit ACCEPT.**
  `ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001` on
  `feature/ARCADE-HOME-DISCOVERY-001`. Recovery checkpoint `3dbca57` from
  `f067f44`; final code HEAD `37df8d7`; no reset/clean/rebase/force, no PR
  #1/main/review-branch change, timer off.
- Delivered: 16:9 cover with storage-checked placeholder and localized alt;
  direct Play CTA only for a published `current_version`; 120-character card
  description with two-line clamp and full detail text; §2.8 duration labels
  `≤5 / >5–15 / >15–30 / >30` (data-only `i18n.0021`); genres immediately after
  the home hero; EN/RU; 6 real-browser screenshots at 360/768/1280; catalog
  popularity wording no longer exposes “credits”.
- LR-3 option B: new `compose.e2e.yml`, `infra/nginx/e2e.conf` and
  `scripts/e2e_isolated.sh` create a disposable `ba-e2e` project (separate DB,
  Redis, volumes; loopback 8543/8001/8026), seed both current-source games via
  the real ZIP import/publish pipeline, and run the browser suite; the
  unchanged 120-second host-loss test passes. `ba-e2e` volumes/containers are
  removed only with `make e2e-isolated-down`.
- Verification: targeted catalog/home/genre/ratings integration **103 passed**
  plus clamp 120/121 and non-string-alt cases; card browser module **15/15 in
  189 s**; full isolated browser E2E **59 passed, exit 0, 959.51 s**; fresh-DB Python gate
  **1454 passed, 21 skipped, exit 0, 990.25 s**; ruff/format/mypy/makemigrations clean; isolated public
  surface after the run is exactly the two canonical games.
- Residuals: cover `storage.exists()` per card (R-071); `i18n.0021` overwrite
  caveat (R-072); isolated E2E is dev-only, no staging/production claim; dev
  `worker`/`readyz` residuals unchanged.
- Documents: `docs/foundation/ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001_REPORT.md`,
  screenshots `docs/review/ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001/`.

## 0.0q. Public platform acceptance stage — 2026-11-28/29

- **Status: technical package complete; independent QA verdict pending; owner
  decisions pending.** `ARCADE-PUBLIC-PLATFORM-ACCEPTANCE-STAGE-001` on
  `feature/ARCADE-HOME-DISCOVERY-001`, starting HEAD `cabd588`, final code HEAD
  `705d262`.
- Dev catalog hygiene: 15 `e2ecrm*` rows (3 published), test-only `probe`,
  archived test versions and 16 test runtime directories cleaned; published
  catalog is exactly the two real games. The final E2E exposed a leaked public
  `e2ecrm` genre and three empty runtime parents from the CRM fixture; cleaned,
  and the fixture now removes the genre/runtime and fails loudly (`705d262`).
  Genres `['casual']`; every language sitemap has 5 URLs.
- E2E fixture reliability: checked compose helper fails fast; throttle reset
  is visible; `seed_live_room` supports partial state and repeated cleanup;
  probe and CRM fixtures own their lifecycle; regression tests added; targeted
  CRM 4/4, probe 6/6, catalog 11/11.
- SEO audit: live HTTP/DOM/JSON-LD/robots/sitemap PASS with owner-policy
  observations (filtered/search indexing, play-shell noindex, auth pages,
  empty-genre sitemap); report
  `docs/foundation/ARCADE-SEO-TECH-ACCEPTANCE-001_REPORT.md`. Sitemap policy
  was not changed.
- Visual audit: card cover/Play CTA P0 gaps and hierarchy/duration questions;
  report `docs/foundation/ARCADE-PUBLIC-CATALOG-VISUAL-ACCEPTANCE_REPORT.md`.
- LR-3 owner package recommends isolated fresh runtime (B) over test allowlist
  (A); no policy exception implemented.
- Residuals: tag params capped, duplicate reset fixed, supported_languages
  plan and `_ui_string` query counts measured; no schema/index change.
- Final verification at `705d262`: gate 1 **1424 passed, 20 skipped, 1 warning,
  1375.06 s, exit 0**; gate 2 **1424 passed, 20 skipped, 1 warning, 1461.34 s,
  exit 0**; full browser E2E **43 passed, 1 failed (LR-3) in 923.96 s — not an
  overall PASS**; lint/mypy/Django check clean; stack core healthy with
  pre-existing `worker` unhealthy; code reviewer ACCEPT at `705d262`; security
  ACCEPT WITH RESERVATIONS (dev-only); independent QA **PASS WITH RESERVATIONS**
  (50/50 targeted unit+integration, 11/11 targeted browser E2E, clean public
  surface after tests). Product acceptance owner-level.

## 0.0p. Catalog reliability and discovery stage — 2026-11-28

- **Status: technical closeout in progress; product acceptance pending.**
  `ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001` on
  `feature/ARCADE-HOME-DISCOVERY-001`, base `d074b4e`.
- Commits `58b6ca4`, `9deb6b4`, `e06307c`, `1d4ac64`, `8849dee`, `03e709d`;
  docs closeout follows. No PR, no merge to `main`, no PR #1 change, no
  production/staging deploy.
- Reliability root cause: WSL host clock steps backward; bounded 5-second
  step-up skew tolerance plus a frozen clock in the 301-second session
  activation tests. Two full fresh-DB gates at `d074b4e`: **1409 passed,
  19 skipped, exit 0**.
- Catalog: game-language filter on effective supported languages, combined
  search/genre/language/tags/mobile/duration/sort, URL/HTMX/pagination state,
  explicit too-short/no-search/filter-empty states, filter-respecting popular
  suggestions, query-preserving canonical and hreflang/x-default, localized
  EN/RU public strings, 360px header wrapping, local language-path hardening.
- Full integration suite after query-count/CRM filter test fixes: exit 0 with
  expected skips. Independent code reviewer: **ACCEPT WITH RESERVATIONS**
  (genre hreflang/query reservation fixed in `03e709d`); independent security
  auditor: **ACCEPT** (control-character reservation fixed in `8849dee`).
  Two consecutive final fresh-DB gates: gate 1 **1418 passed, 20 skipped,
  1 warning, 1021.97 s, exit 0**; gate 2 **1418 passed, 20 skipped, 1 warning,
  867.18 s, exit 0**. Independent QA: **PASS WITH RESERVATIONS** (168/168
  targeted integration, 11/11 targeted browser, cleanup verified).
- Full browser E2E (final HEAD): **43 passed, 1 failed in 724.90 s** (`LR-3` host-loss `#claim-host`
  timeout). The published `whos_undercover_live` dev runtime predates the
  UI; republishing current source under the canonical id is blocked by
  `V_PUBLISHED_UPDATE_BLOCKED`, and a unique disposable id is rejected by the
  static `LIVE_ROOM_GAMES` allowlist. Not masked, not skipped, no 44/44 claim.
- Eight real-browser screenshots are under
  `docs/review/ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001/`.

## 0.0o. Genre discovery milestone — 2026-11-28

- **Status: Partial** — code/test closeout done; full fresh-DB gate is not
  green and remains a test-stability residual.
- `ARCADE-GENRE-DISCOVERY-STAGE-001` on
  `feature/ARCADE-HOME-DISCOVERY-001`, based on baseline `fb2b45f`:
  home localized genres block, home SEO, genre-page description/count/sort/
  breadcrumb/image/SEO, cross-language slug 301 and data-only i18n migration.
- Implementation commits `9f30113`, `3e39a5f`, `4f461e8`, `901cdc7`;
  acceptance closeout code commit `b2309a7`.
- Acceptance closeout adds the full EN/RU browser journey home → genre →
  card → detail → play/runtime with deterministic disposable fixtures,
  query-preserving cross-language 301/canonical regressions and ambiguous
  same-slug resolution with same-genre language-switcher paths.
- Genre browser E2E `BA_E2E=1`: **2 passed (en, ru)**; generated runtime loaded
  through nginx and its JavaScript executed; fixture cleanup verified.
- Full local browser suite: **37 passed, 1 failed** — pre-existing LR-3
  host-loss test `#claim-host` timeout (R-060 stale local runtime); all other
  scenarios passed.
- Two full fresh-DB runs each ended **1405 passed, 19 skipped, 1 failed** with
  a different test outside this diff (CRM rating restore; GameSession
  activation expiry). Both pass in isolation; the full gate is **not green**.
- Independent reviewer **ACCEPT**; independent QA **PASS WITH RESERVATIONS**
  (six-file targeted 97 passed; both full-gate failures pass in isolation;
  new E2E 2/2 with nginx runtime proof and clean fixture teardown).
- Dev-lite source-permission failure (`PermissionError`/502) was repaired
  locally with `chmod -R a+rX` + web restart; no content/secret change.
- No feature PR or remote CI is claimed. Product acceptance pending.

## 0.0m. Product completion mode / Platform Integration Baseline — 2026-11-28

- Owner paused autonomous task selection and moved development to large
  product blocks. `ba-autonomy-orchestrator.timer` is stopped; the last
  active cycle (`ARCADE-CATALOG-GAME-TAXONOMY-001`) completed naturally at
  09:01 MSK; service inactive; timer remains stopped.
- Actual local `main` is `b035720`, **9 commits ahead** of `origin/main`
  (`b59cc12`): eight forensic-audit commits plus
  `ARCADE-CATALOG-GAME-TAXONOMY-001`. No reset/clean/history rewrite.
- ChatGPT follow-up fixes are implemented on the review branch:
  `fc00333`/`5bc8a81` heartbeat preflight, `b6cb1d1` post-commit password
  reset delivery, `ba36d8e`/`636259f` CRM E2E cleanup/ZIP checks, and
  `3716d52` CI-scope Makefile lint.
- Final fresh-database local regression at `636259f`: **1395 passed, 18
  skipped, 1 warning, 800.89 s, exit 0**, coverage **88.29%**. Independent
  code review ACCEPT after the game-delete invariant fix; independent QA
  PASS for the code/delta and targeted tests.
- Review branch HEAD `e7b1b0e`; PR #1 is Draft/open/unmerged. CI #174
  (`46126028661`) completed **success**: GitHub Python **1406 passed,
  8 skipped**, coverage **88.32%**, Browser E2E **36 passed in 321.37 s**;
  `quality`, `frontend`, `e2e`, `image` and `django-next` green.
- Local vs GitHub counts: the dev-lite `web` container lacks `git`, so ten
  tests skip locally (nine autonomy-worktree tests plus one devcontrol test)
  while GitHub runs them. The local full run predates test-only `21beb4b`;
  comparable local is 1396/18 vs CI 1406/8. This is an environment
  difference, not a failure.
- A documentation closeout commit follows the code/test HEAD; no CI result
  is claimed for that docs commit. Local `main` remains unmerged; no
  product acceptance is claimed.

## 0.0l. Autonomous timer activated — 2026-11-27

`ba-autonomy-orchestrator.timer` — **ENABLED / ACTIVE / WAITING**.
- Schedule: `OnBootSec=5min`, `OnUnitActiveSec=30min`, `AccuracySec=1min`,
  `Persistent=true`; next activation **18:22:56 MSK**.
- Service: `Type=oneshot`, `ExecStart=... run --max-tasks 1`; `RUN_LOCK`
  (`flock`) prevents overlapping cycles; `recover_running` and bounded
  architect proposal handle READY=0 without a busy loop; QA/Reviewer remain
  mandatory.
- Control cycle: `ARCADE-RESTORE-CHECK-SERIALIZE-001` completed
  (`e84c90e`, QA/Reviewer accept). First timer-triggered cycle:
  `ARCADE-RATINGS-RECALC-QUERIES-001` completed (`6719929`, QA/Reviewer
  accept).
- `ARCADE-SEO-TECH-ACCEPTANCE-001` candidate blocked on existing
  `test_unknown_language_prefix_is_404` regression (custom 404 includes
  `lang-menu`); exact failure retained. Queue: **BLOCKED 5, COMPLETED 33,
  READY 1**; next READY `ARCADE-PLAYER-RESTART-CONTROL-001`.
- Logs: `journalctl --user -u ba-autonomy-orchestrator.service`;
  `.autonomy/events.jsonl`, `.autonomy/reports/last_run_report.json`.

## 0.0k. CRM browser E2E — 2026-11-27

`ARCADE-CRM-E2E-001` — **COMPLETED / QA PASS / REVIEWER ACCEPT**;
product acceptance owner.
- Host Playwright `tests/e2e/test_crm_e2e.py`: staff login + TOTP 2FA,
  dashboard, games list/card/versions, step-up, complaint resolve and
  audit log; disposable dev fixtures.
- Host CRM E2E **2/2**; lint **516 formatted**; mypy **412**; standard
  suite **1366 passed / 17 skipped**.
- Autonomy cycle produced the candidate but failed only on `ruff format`;
  formatted file validated manually and accepted as `0eca6a0`. Reviewer's
  initial PEP 758 false-positive reject was corrected; final verdict
  ACCEPT, QA PASS.
- Full local `make e2e` remains 31/1 due unrelated LR-3 stale published
  runtime (`V_VERSION_DUP`/`V_PUBLISHED_UPDATE_BLOCKED`); no skip/mask.
- Evidence: `.autonomy/evidence/crm-e2e-001-evidence-2026-11-27.json`,
  `qa-independent-crm-e2e-001-2026-11-27.json`,
  `reviewer-independent-crm-e2e-001-2026-11-27.json`,
  `crm-e2e-001-integration-evidence-2026-11-27.json`; report
  `docs/foundation/ARCADE-CRM-E2E-001_REPORT.md`.

## 0.0j. Accounts browser E2E — 2026-11-27

`ARCADE-ACCOUNTS-E2E-002` — **COMPLETED / QA PASS / REVIEWER ACCEPT**;
product acceptance owner.
- New host Playwright scenarios: export download, password change,
  deletion request/cancel, staff 2FA enrollment/verify/disable.
- Commit `5442127`; test-only changes (`test_accounts_e2e.py`,
  `test_game_runtime_e2e.py`); no app/product code, migrations or lockfile
  changes.
- Accounts E2E **5/5**; baseline shell/account **13/13**; standard suite
  **1366 passed, 17 skipped, exit 0**; lint/mypy clean.
- Full local `make e2e`: **31 passed, 1 failed**; the later LR-3
  host-loss scenario fails because the published `whos_undercover_live`
  dev runtime lacks `#claim-host` and reseed is blocked by
  `V_VERSION_DUP`/`V_PUBLISHED_UPDATE_BLOCKED`. Not skipped/masked;
  Accounts acceptance is not blocked.
- Evidence: `.autonomy/evidence/accounts-e2e-002-evidence-2026-11-27.json`,
  `qa-independent-accounts-e2e-002-2026-11-27.json`,
  `reviewer-independent-accounts-e2e-002-2026-11-27.json`,
  `accounts-e2e-002-integration-evidence-2026-11-27.json`; report
  `docs/foundation/ARCADE-ACCOUNTS-E2E-002_REPORT.md`.

## 0.0i. Player start-error i18n — 2026-11-27

`ARCADE-PLAYER-ERROR-I18N-001` — **COMPLETED / QA PASS / REVIEWER
ACCEPT**; product acceptance owner.
- Play page injects `{% ba_t 'gameplay.start_error' %}` through
  `data-start-error`; `player.js::showPlayerError` uses the injected value
  as fallback and contains no hardcoded Russian. Migration `0013` seeds
  published en/ru rows; de/nl/fr/es resolve via the English fallback and
  the coverage badge remains truthful.
- Product candidate `e0c6230` (tree `874631d`); operational evidence fix
  `8d55edc`; integration merge `377fa6f`. Both commits remain separate;
  no history rewrite.
- Integrated trusted checks on `377fa6f`: pytest exit 0;
  `makemigrations-check` exit 0, `No changes detected`; ruff 515
  formatted; mypy 412; js 47/47; `FAILED=[]`. Candidate remained
  unchanged before/after QA.
- Independent QA **PASS**; Reviewer **ACCEPT** with three non-blocking
  minors (cache lag, reverse migration, coverage percentage). Previous
  QA failure remains in task history (`qa_failures=1`, `last_error`).
- Evidence: `.autonomy/evidence/qa-independent-player-i18n-2026-11-27.json`,
  `.autonomy/evidence/reviewer-independent-player-i18n-2026-11-27.json`,
  `.autonomy/evidence/player-i18n-integration-evidence-2026-11-27.json`.

## 0.0h. Email reset race + trusted sandbox — 2026-11-27

`ARCADE-EMAIL-RESET-RACE-001` — **COMPLETED / CODE REVIEW ACCEPT /
SECURITY REVIEW ACCEPT / SANDBOX FULL SUITE GREEN**; product acceptance
owner.
- `_update_email` (add/change/remove) and POST `password_reset_confirm`
  lock the same `User` row before reading `EmailAddress` or consuming
  reset tokens; both submission orders are linearizable. Notice email is
  sent after commit; no schema/migration change.
- Commits `401df05` + `11ea832`; race tests **4/4**; full sandbox
  **1359 passed, 11 skipped, exit 0** (1370 collected); ruff **515
  formatted**, mypy **412**; `make lint/types` clean on main.
- `AUTONOMY-SANDBOX-CHECKS-001` (`71177d2`): sandbox omitted
  `ruff.toml`/`mypy.ini` and ran `ruff check .`, causing 430 default-config
  errors (then 4 `.claude/hooks` errors outside `make lint`); configs now
  copied and ruff mirrors `make lint`. Independent review ACCEPT.
- Первый повторный bounded-run дошёл до кандидата, но упал только на
  тестовой настройке `force_login`/`update_last_login`; тест исправлен,
  кандидат принят технически.
- `ARCADE-RATINGS-OFFSET-001` — **COMPLETED / CLEAN BOUNDED-RUN /
  QA+REVIEWER ACCEPT** (`cef14b5`): `recalculate_ratings --offset`,
  детерминированные pk-страницы, тесты offset/limit и invalid offset;
  orchestrator `status=completed`, service `Result=success`, queue
  COMPLETED 28. Это подтверждает end-to-end loop после починки sandbox.
- `ARCADE-SUBMIT-RESTART-CLEANUP-001` — **BLOCKED /
  PROTECTED_PATH_SCOPE**: требуется изменение `sdk/1.1.0/ba-sdk.js`,
  `sdk/` защищён и требует owner approval; обход не выполнялся.
- Gate verification completed: `autonomy pause` → `run --max-tasks 1`
  returned `paused`/`OWNER_ACTION_REQUIRED` with no claim; queue unchanged;
  gate cleared. Final main suite **1363 passed, 17 skipped, exit 0**
  (666.30 s); ruff 515 formatted, mypy 412. Main pushed to origin
  (`dcc6070`); CI not verified (`gh` unavailable).
- 30-minute timer remains **OFF**: the `systemctl --user enable --now`
  call was blocked by the auto-mode permission harness; owner action is
  required. Command:
  `systemctl --user enable --now ba-autonomy-orchestrator.timer`.
- Отчёты: `docs/foundation/ARCADE-EMAIL-RESET-RACE-001_REPORT.md`,
  `docs/foundation/AUTONOMY_SANDBOX_CHECKS_FIX.md`.

## 0.0g. Product vision mapping — 2026-11-26

Новые owner-требования сопоставлены с текущей архитектурой в
`docs/foundation/OWNER_PRODUCT_VISION_MAPPING_2026-11-26.md`. Текущий
план не переориентирован: гостевой запуск, каталог, профиль/рекорды,
per-game ratings, i18n, ZIP/SDK/Host Bridge и базовая SEO-инфраструктура
уже есть. Future-only avatar/site rating/collections/social/ads/SEO
analytics/AI factory внесены в BACKLOG как deferred; минимальный
SEO-acceptance — `ARCADE-SEO-TECH-ACCEPTANCE-001` (audit only, не начат).
Mass/low-quality SEO pages и AI game factory сейчас не создаются.

## 0.0f. Owner checkpoint & notifications — 2026-11-26

`AUTONOMY-CHECKPOINT-001` — **IMPLEMENTED / CODE+SECURITY REVIEW ACCEPT /
FULL GATE GREEN / CI #163 SUCCESS**; timer OFF.
- `OWNER_ACTION_REQUIRED` gate separate from STOP; `pause/checkpoint/
  resume/status`; no model call/task-state change while gated (recheck
  before claim/each model/merge); malformed gate fail-closed.
- Status enum `RUNNING/WAITING_FOR_NEXT_RUN/PAUSED_FOR_OWNER/
  MILESTONE_COMPLETED/BLOCKED/STOPPED_ERROR` + additive `STOPPED`;
  RUNNING only by flock+PID; systemd/timer/next-run/log paths.
- Windows toast best-effort for pause/milestone/critical; persistent
  sanitized 0600 report; existing Telegram paused/milestone event.
- Focused **28 passed**; autonomy/control suite pass; full gate
  **1355 passed, 17 skipped, exit 0** (840.31 s); ruff/mypy clean
  (412); real pause/status/resume and toast; CI **#163 success**.
- Остатки: `enqueue`/`recover` owner exceptions; toast OS suppression;
  WSL shutdown; mid-flight gate boundary; timer remains off.
- Отчёт: `docs/foundation/AUTONOMY_CHECKPOINT_POLICY_REPORT.md`.

## 0.0e. Autonomy heartbeat — 2026-11-26

`AUTONOMY-CONTINUATION-001` — **PARTIAL / AUTH VERIFIED / TIMER OFF**.
- WSL user units linked; 30 min, Pro architect/reviewer + Flash
  developer/QA, existing limits.
- Current credential file is accepted by systemd; service process has
  `ANTHROPIC_AUTH_TOKEN` and `ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic`.
- Bounded run used architect `deepseek-v4-pro` and developer
  `deepseek-flash[1m]`; after trusted sandbox config repair the task
  `ARCADE-EMAIL-RESET-RACE-001` was completed technically (manual test
  setup fix, full suite and independent reviews). A clean end-to-end
  orchestrator success is still required before enabling the timer.
- Timer **not enabled**; no next run. Historical journal leak came from
  the old `export` line; secret is not in Git; local journal only.
- WSL must be running; Windows/WSL autostart not configured.

## 0.0d. Player submit/restart hardening — 2026-11-26

`ARCADE-SUBMIT-RESTART-HARDENING-001` (`80eabad`) — **COMPLETED /
CODE-REVIEW ACCEPT + DELTA ACCEPT / CI #159 SUCCESS**.
- exit отменяет queued `newSession` и закрывает replacement, созданный в
  гонке; `HostBridge.markExited()` делает `exited` терминальным, а
  `sendResult`/`sendSession` не могут переоткрыть состояние.
- boundary submit получает `E_SESSION_FINISHED` вместо silent drop;
  redundant `setSession` удалён.
- JS **45/45**, `check:js` clean, player/SDK contracts **15 passed**;
  exact-commit CI **#159** (`80eabad`) — **success** (quality, frontend,
  e2e, image, django-next), включая full Python gate.
- Остатки: duplicate close в двух interleavings (idempotent 204);
  exit-during-create тестом не покрыт; `E_SESSION_FINISHED` часто
  гасится SDK `cancelPending`; 30-s heartbeat после exit (pre-existing).
  Browser E2E/staging NOT TESTED; продуктовая приёмка владельца.

## 0.0c. Live Room LR-3 — reliability, idempotency, load (2026-11-26)

- **Idempotency:** `RoomCreateRequest` (migration `0002`) с клиентским
  UUID, strict subject+payload binding, TTL 7 дней, атомарной записью
  вместе с Room/host member; replay только для того же subject+payload;
  другой subject/payload → 409; удалённая/истёкшая запись → 410/409.
  SDK 1.2 `room.create({requestId})`, host bridge и `live.js` передают
  ключ; create intent сохраняется через SDK storage.
- **Races:** 12 PostgreSQL-сценариев на независимых соединениях
  (join/ready/start/vote/tie/host claim/sweep/expiry/cleanup). Исправлен
  race `read_room` vs cleanup (теперь `E_ROOM_NOT_FOUND`, не 500).
- **Load:** `apps/rooms/management/commands/room_loadtest.py`; baseline
  и предложенные бюджеты —
  `docs/foundation/LIVE_ROOM_LR3_LOAD_BASELINE.md`. На 12 игроках/1
  комнате, 30 s: read p95 179.8 ms, p99 507.4 ms, 0 ошибок, lock
  waiters max 2; оптимизация read path не внедрялась по измерениям.
- **Recovery:** повторный expire/cleanup, failed command без partial
  state, DB-connection restart; реальный `make restart` web/worker
  сохранил активную комнату; две Celery expiry task выполнены через
  worker. Evidence: `docs/foundation/LIVE_ROOM_LR3_RECOVERY.md`.
- **Host-loss:** глобальная `#claim-host` кнопка; committed Playwright
  с 4 независимыми контекстами, реальным 125-секундным ожиданием,
  отклонением преждевременного и конкурентного claim, возвратом старого
  host без полномочий. Локально **NOT VERIFIED**: published dev runtime
  старше source, in-container topology без nginx, ad-hoc current-source
  прогон упёрся в 30/30 `sessions` throttle. Exact-commit CI **#157**
  (fresh DB + `make undercover-live-seed`) e2e job **success**,
  host-loss выполнен.
- **Observability:** structured events для create/join/command/read.slow/
  idempotency/stale/host/forfeit/expiry/cleanup; safe whitelist, no
  names/roles/words/votes/cookies/tokens/keys; negative caplog tests.
- **Reviews/QA:** code-reviewer ACCEPT (must-fix race assertion fixed;
  delta ACCEPT), security-auditor ACCEPT (M1 IP-secondary residual),
  QA PASS WITH RESERVATIONS: 32 targeted + 26 existing/guard executed,
  load point 1×8×10 s reproduced (69 reads, p95 128.8 ms, 0 errors).
- **Проверки:** idempotency 13, races 12, observability 4, recovery 3,
  existing Live Room 25, loadtest guard 1; JS 40/40; ruff/mypy clean;
  full gate **1324 passed, 17 skipped, exit 0** (640.78 s) на свежей
  test DB; exact-commit CI **#157** (`e3c9d21`) — **success**.
  **Status:** IMPLEMENTED / REVIEW ACCEPT / QA WITH RESERVATIONS /
  CI #157 SUCCESS; product acceptance owner; Live Room не
  production-ready.

## 0.0a. Live Room LR-2b — картридж и browser E2E (2026-11-26)

- **Картридж:** `games-src/whos_undercover_live` 1.0.0, manifest SDK
  `^1.2`; create/join по коду, lobby readiness/start, приватный reveal,
  clues, secret vote, tie, Mr. White guess, final reveal/replay,
  reconnect, stale retry с тем же requestId (до трёх коллизий), en/ru +
  fallback-бейдж. Добавлена `make undercover-live-seed`; CI e2e job
  сеет картридж через настоящий ZIP pipeline в свежей БД.
- **Server:** create-time `E_BALANCE` (мирных должно быть больше
  infiltrators), `E_UNDERCOVER` 1..3, `E_PLAYERS` 4..12; start/restart
  повторно проверяют фактическое число игроков. Snapshot остаётся
  viewer-scoped; чужие роли/слова не попадают в браузер.
- **E2E:** 3 Playwright-сценария с 4–5 независимыми contexts:
  civilian win + replay, истинная ничья 2:2 + раунд 2, Mr. White steal;
  проверка отсутствия чужих слов на reveal screen.
- **Проверки:** integration **25 passed**; package **5 passed**; browser
  **3 passed** (+ финальный current-source harness **3 passed**); JS
  **40/40**; full Python gate **1291 passed, 17 skipped, exit 0 (814 s)**;
  ruff/format clean; mypy 406. Code commit пакета — **`2c9d8f7`**.
- **Review:** code-reviewer final delta **ACCEPT**; security-auditor final
  delta **ACCEPT**, must-fix нет (два minor приняты остаточными).
  Продуктовая приёмка владельца обязательна. CI exact commit:
  **`2c9d8f7`**, hosted run **#155**
  `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45801918631`
  — **completed success** (quality/frontend/e2e/image/django-next).
- **Не готово:** LR-3 load/crash/observability, host-loss E2E с реальным
  120-секундным окном, server-side create idempotency; 5-минутный
  forfeit и 120-секундный claim требуют product/UX sign-off. Live Room
  не маркетируется как готовый.

## 0.0b. CI restore — autonomy tests (2026-11-26)

- Commit **`f89ece6`**: `interpreter_read_roots()` adds only
  `sys.prefix`/`sys.base_prefix`/interpreter parent to Landlock read
  roots (excludes `/` and host HOME); `Orchestrator` accepts an injected
  `checks_runner` for disposable-repo lifecycle tests while production
  keeps `_run_orchestrator_checks`; regression test asserts failed trusted
  checks block QA and clean worktrees.
- GitHub Actions run **#154** на `f89ece6` — **success**: quality,
  frontend, e2e, image, django-next:
  `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45786462804`.
- Independent code/security review: ACCEPT (Landlock grants only
  interpreter roots; no new host-secret/docker access; injection is
  production-internal and cannot skip trusted checks from untrusted repos).

## 0.0. Live Room LR-0/LR-1/LR-2a — backend and transport (2026-11-26)

- **ADR:** `docs/decisions/ADR-LIVE-ROOM-001.md` — PostgreSQL as system of
  record, HTTP polling, no Channels/ASGI; additive SDK 1.2 planned.
- **Backend:** `apps/rooms` models/migration `0001_initial`; create/join/
  leave; lobby ready/start; server-side role/word assignment; per-viewer
  sanitized snapshots; reveal/clues/secret vote/tie/Mr. White/win/restart;
  `requestId` idempotency + required `expectedVersion`; TTL lobby 30 min /
  active 2 h / idle 30 min; beat expiry + 24 h retention cleanup; host
  transfer on leave and stale-host claim; account-deletion scrub; CSRF,
  subject+IP throttles, `private, no-store`.
- **Security corrections after independent review:** mid-game leave now
  forfeits the player and resolves the phase instead of stalling; a player
  that stops polling for 5 min is forfeited on the next read and a stale host
  is replaced; explicit host leave transfers host; idle TTL is enforced by
  beat; replay checks expiry first; expired/abandoned rooms reveal roles/
  words only when `finished`; repeat leave is idempotent; create/join error
  paths keep the anonymous identity cookie; anonymisation re-scans
  concurrently created memberships.
- **LR-2a transport (commit `ecd4346` + `80fbcc2`):** additive SDK 1.2
  `ba:room` / `ba:room:data` schemas, `sdk/1.2.0` `room.create/join/state/
  command/leave`, host bridge room calls through CSRF/session API, tested
  `room_api` mapping, nested-JSON 400 guard, separate room rate bucket,
  stable command requestId. SDK 1.1 and Pass & Play unchanged; independent
  code + security review **ACCEPT** with fixes applied.
- **Tests:** `tests/integration/test_live_rooms.py` — 20 passed (includes
  private roles, reveal/clues/vote, tie, Mr. White correct/wrong, restart,
  reconnect, leave/forfeit, stale-player/stale-host sweep, host transfer/
  claim, cleanup, TTL, unsupported game, payload/UTF-8 limits, deck parity,
  account scrub). Account tests 25 passed; JS **40/40**. Full gate:
  **1281 passed, 15 skipped, exit 0 (617 s)**; ruff/format clean (501),
  mypy clean (406).
- **Status:** backend LR-0/LR-1 and transport LR-2a
  `IMPLEMENTED / INDEPENDENT REVIEW ACCEPT`; not product accepted.
  **LR-2b delivered in 0.0a; LR-3 (load/crash/observability) remains.**
  No per-phase timeout; a player that stops polling for >5 min is forfeited
  and returns as a spectator (LR-2 product/UX sign-off); no load/staging
  test; Live Room is not marketed as ready.

## 0.1. P4 — фактическое состояние

- **A1/A2 quota/retention:** `0ba8bfe`, strict follow-up `16fb095`;
  system-wide app-layer quota/free-space fail-closed, active-aware cleanup;
  Pro review accept. Hard FS quota **NOT TESTED**.
- **A3 R-041:** sync import kept after analysis; async not justified.
- **A4 R-042:** staging runbook/read-only checks prepared; live staging
  **BLOCKED/NOT TESTED** (`.env.staging` absent).
- **A5 resilience:** concurrent quota, free-space, duplicate, broker
  failure, cleanup rerun, published-runtime preservation tests; no stress.
- **A6:** available ZIP Worker review evidence saved; original P3 JSON was
  not persisted.
- **B Neon Snake:** package `d1ebc41`, media/catalog fixes `5f8bd2b`; live
  CRM→zip-worker→publish→iframe→SDK result/leaderboard; v1.1.0 update and
  rollback to v1.0.0; bad ZIP rejected.
- **Checks:** fresh gate **966 passed, 12 skipped**, Browser E2E **18
  passed**, sandbox package/import/catalog/pipeline green.
- **External:** real game product/legal rights, staging, email, domains/TLS,
  S3/hosting/DR, production deploy — owner action list P4.

## 0. P0/P1/P2 — фактическое состояние

- **P0** `ARCADE-P0-CONTRACT-CLOSURE-001` → `7c56f93`: ADR-APPF-001,
  BA-GAME A, BA-SDK/ENV, 64 КиБ/strict unknown/`sessionId`, DB-001…008,
  App F trust/EventLog/storage/leaderboard, retention, roles/2FA/step-up,
  email adapter, production requirements. Внутренняя техническая приёмка;
  юридические/платные/инфраструктурные действия не выполнялись.
- **P1** `51a08d0` rating UI + TOP-100 leaderboard; `a167a47` JSON-LD,
  CLDR plurals и accessibility. Product acceptance owner.
- **P2** `059b7fa` ZIP intake/import/runtime/publish; `f938315` CRM games;
  `de1c975` CRM wizard/reports/step-up; `6dd54d7` roles/audit;
  `03061c0` rating moderation/complaints; `11c9805` translations/content/
  local analytics. Technical acceptance with independent Pro review.
- Full fresh gate: **917 passed, 12 skipped**.
- Models: Developer/QA `deepseek-flash[1m]`; Architect/Reviewer
  `deepseek-v4-pro`; evidence in `.autonomy/evidence/`.
- Остаются: продуктовая приёмка владельца, App F runtime product review,
  legal/email/domains/TLS/S3/hosting/real game/deploy; STOP снят.
- **Product acceptance 2026-11-22:** E2E 18 passed; live ZIP→publish,
  public runtime, App F session/result/leaderboard/storage, rating/rollback,
  CRM pages, SEO/a11y; fresh gate **930 passed, 12 skipped**. P3
  `ARCADE-P3-ZIP-WORKER-INTEGRATION-001` (`9017254`, Pro-reviewed):
  worker-only extraction, live `ZipExtractionJob completed`, source cleanup,
  runtime volume/init. Отчёт `docs/foundation/PRODUCT_ACCEPTANCE_REPORT.md`.
  Остаются external: real game/rights, email, legal, domains/TLS,
  S3/hosting/DR, production deploy; staging live NOT TESTED.

**Дата предыдущей актуализации:** 2026-11-22 (ADR-APPF-001: внутренняя
приёмка контрактов; внешние действия не выполнялись).
Документ — краткая панель текущего состояния. Нормативные требования
определяются только утверждёнными ТЗ и решениями владельца; отчёты агентов,
аудиты и реестры не заменяют приёмку.

## 0.2. P5 — Archer (2026-11-23)

- **Game:** `games-src/archer` v1.3.3; 60 s ballistic archery, four target
  types, combo ×5, fixed timestep, six locales/catalogs, generated assets,
  official SDK byte-identical.
- **Live dev:** CRM upload 0 blockers → isolated `zip-worker` → publish;
  public detail/play/iframe; full 60 s result **156** rank 3, result
  `200 saved`; leaderboard 321/214/156; update/rollback/republish tested.
- **Tests:** Node 11, Archer package 14, import 1, full fresh **981/12**,
  E2E 18; Neon regression package 13/import 1 and live pages 200.
- **Review:** independent Pro **ACCEPT**, major end-event fixed/delta
  closed.
- **Not tested:** original prototype (file absent), staging/production,
  non-Chromium devices, real network-fault injection.

## 0.3. Локальная сверка 2026-11-23 (Claude)

- Git: `HEAD` = `origin/main`; актуальный hash — `git log -1`; рабочее
  дерево чистое, неотправленных локальных коммитов нет.
- Полный fresh pytest: **981 passed**; 8 skip из-за отсутствия `git` в
  контейнере `web` (7 `test_autonomy_worktree.py` + 1 `test_devcontrol.py`)
  и 4 module-level E2E skip при выключенном `BA_E2E` — всего отчётные
  **12 skipped**. Исторический P5-отчёт указывает 13 package-тестов;
  фактическая текущая коллекция — 14 (отчёт не переписывался).
- PostgreSQL healthy; Redis cache/broker/throttle `PONG`; Celery worker
  `pong`; `zip-worker`/`zip-volume-init` не запущены.
- Dev-БД: **0 игр**, **26 неприменённых миграций**; Archer-страницы локально
  404. Миграции и восстановление не выполнялись.
- `.env`/`certs/` присутствуют; required core env names заданы;
  `.env.staging` присутствует, но staging не валидировался.
- Archer personal best: fallback для record есть; async `myBest` остаётся
  cosmetic residual. SDK-контракт не менялся.
- План ревью: `docs/tasks/APPF-RUNTIME-REVIEW-001_PLAN.md`.

## 0.4. AI Headquarters — проверка 2026-11-23

- **A:** bounded-цикл задач в `autonomy/orchestrator.py`; VPS unit
  `--max-tasks 1` → **PASS код / NOT TESTED live**.
- **B:** нет автозапуска следующей сессии; `/continue` в devcontrol —
  ручной → **FAIL**.
- **C:** нет `.autonomy`, установленных user units/timers и background
  sessions → **FAIL**.
- **D:** `recover_running`, `RUN_LOCK`, worktree cleanup/retry limits;
  autonomy tests **94 passed, 1 skipped** → **PASS код / NOT TESTED live**.
- **E:** `api.telegram.org:443` timeout; bot process/state отсутствуют →
  **FAIL/NOT TESTED**.
- Минимальный timer для существующего orchestrator:
  `docs/tasks/AUTONOMY-CONTINUATION-001_PLAN.md`; owner approved
  2026-11-26, units linked, timer disabled pending model credentials.

## 0.5. App F Runtime Review — 2026-11-23

`APPF-RUNTIME-REVIEW-001` — **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**
(code-reviewer + security-auditor, deepseek-v4-pro, text-only; delta
ACCEPT). Исправлены: host validation (`safe integer`, duration, eventLog
null/array, limit 10/100), stale-response guard в player, best-effort close
старой сессии перед newSession, per-session Idempotency-Key, отказ от
retry для activate/close. Проверки: targeted 79 passed, `npm test:js`
7 passed, `npm run check:js` clean; полный suite — см. фактические
результаты. Остатки: race/stale и idempotency-key тесты добавлены (`tests/js/player_race.test.mjs`,
independent review ACCEPT); серверная cross-check strictness — NOT TESTED; R-036 Phase 2 не менялся;
R-043/R-044/R-045 — residual; live E2E/staging/prod — NOT TESTED.
Отчёт — `docs/foundation/APPF-RUNTIME-REVIEW-001_REPORT.md`.

## 0.6. Token observability — 2026-11-23

`BA-TOKEN-OBSERVABILITY-001` — **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**.
Добавлен metadata-only учёт role invocations: task/attempt/agent/role/
session/invocation, model/reported models, Claude-reported input/output/
cache/cost, optional `num_turns`; `request_count` остаётся `None`, если CLI
не отдаёт точное значение. Запись — `.autonomy/invocations.jsonl`, без
prompt/response/секретов. Execution behavior, модели, бюджет и число
агентов не менялись. 8 observability tests, autonomy subset 100/1 skipped,
full suite exit 0; ruff/mypy clean. Provider request/cache/cost invoice пока
не коррелируется с task_id — residual. Отчёт —
`docs/audits/BA_TOKEN_OBSERVABILITY_IMPLEMENTATION_REPORT.md`.

## 0.7. Token observability lifecycle — 2026-11-23

`BA-TOKEN-OBSERVABILITY-002` — **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**
(minor fixes applied). Schema v2 в `.autonomy/invocations.jsonl`: start/finish
events, failed/timeout/cancelled/interrupted, reconciliation по owner pid /
PID reuse / boot_id, legacy-записи читаются как authoritative terminal.
Runner — единственный писатель lifecycle; `_account` сохраняет success-only
state/budget. API-error usage сохраняется, если CLI его вернул; unknown
usage — `null` + `usage_known=false`. Реальный control run: success
(usage 5962/105, cost 0.0324), timeout, SIGINT, invalid model, SIGKILL+
reconcile — 5 started/5 finished, двойного учёта нет. 30 observability
tests; full suite **1019 tests: 1011 passed, 8 skipped, exit 0**;
ruff/format/mypy clean.
Residual: usage при timeout/cancel/interrupted неизвестен; provider
request_count/cache/invoice не коррелируются; SIGKILL может оставить child;
ротации журнала нет. Отчёт — `docs/audits/BA_TOKEN_OBSERVABILITY_002_IMPLEMENTATION_REPORT.md`.

## 0.8. Token efficiency optimization — 2026-11-23

Практический срез по аудиту BA-TOKEN-EFFICIENCY-AUDIT-001:

- Architect brief: обязательный bundle 168 145 → 5 011 chars (−97.0 %);
  architect читает brief + точечные разделы, а не четыре полных реестра.
- Реальная пара planning calls: input_tokens 132 148 → 59 430 (−55.0 %),
  cost 1.617336 → 1.205210 USD (−25.5 %), cache read −33.0 %, output +48.8 %
  и num_turns 32→39; оба proposal валидны после штатного `_parse_json`
  (4 и 3 задачи). Один запуск на фазу — индикативно, не статистика.
- Prompt-level context discipline для developer/QA/reviewer; runbook
  `ai_session_policy.md` для интерактивных/`--bg` сессий.
- Модели, маршрутизация, число агентов, budget/stop-политика не менялись.
  Отчёт — `docs/audits/BA_TOKEN_EFFICIENCY_OPTIMIZATION_REPORT.md`.

## 0.9. App F retention cleanup — 2026-11-23

`ARCADE-RETENTION-001` — **COMPLETED / AI HQ REVIEWER ACCEPT** (`8e42426`).
Суточные Celery beat tasks: GameSession `finished/expired/aborted` старше
30 дней с `result__isnull=True` (результаты PROTECT сохраняются);
GamePlayCredit старше 90 дней; GameImportDraft старше 7 дней; гостевое
GameStorage с `expires_at < now`. Deletes идемпотентны для R-036
at-least-once, возвращают per-type counts. 8 integration tests + migration
guard; targeted ruff/mypy clean; full suite **1028 tests: 1020 passed,
8 skipped, exit 0**. QA attempt 1 корректно упал на NOT TESTED
mypy/makemigrations; после добавления host mypy и постоянного
`test_migrations_check.py` attempt 2 прошёл. Остатки: нет индексов на
`updated_at`/`last_credited_at`; concurrent result insert может дать
ProtectedError и retry (данные не теряются); live beat NOT TESTED.

## 0.10. Slug 301 redirects — 2026-11-23

`ARCADE-CATALOG-SLUG-301-001` — **COMPLETED / AI HQ REVIEWER ACCEPT**
(`cf0936c`). Добавлен `GameSlugHistory` (миграция `catalog.0011`) и запись
старого slug при изменении `Game.slug`/`GameTranslation.slug`; старый URL
отдаёт постоянный 301 на текущий canonical URL, неизвестный/неопубликованный
slug — 404. 5 новых integration tests + migration guard; ruff/mypy clean;
полный suite **1033 tests: 1025 passed, 8 skipped, exit 0**. Остатки:
нет отдельного negative-теста cross-language old slug; `FALLBACK_LANGUAGE_CODE`
дублируется с SEO/sitemap; concurrent `get_or_create` race не тестировался.

## 0.11. CRM SEO diagnostics — 2026-11-23

`ARCADE-CRM-SEO-DIAGNOSTICS-001` — **COMPLETED / AI HQ REVIEWER ACCEPT**
(`f5474d8`). Новый read-only экран `/crm/seo/` (§2.19): пустые локализованные
описания, дубли page title по языкам, ассеты без alt, неполное покрытие
переводов; per-language summary и ссылки на игры; доступ через `GAMES_VIEW`.
11 integration tests, role-gating/redirect; ruff/mypy clean; полный suite
**1044 tests: 1036 passed, 8 skipped, exit 0**. Остаток: экран строит
диагностику по всем published games в памяти — performance на очень больших
каталогах не тестировался; staging/prod NOT TESTED.

## 0.12. Slug-history hardening — 2026-11-23

`ARCADE-SLUG-HISTORY-HARDENING-001` — **COMPLETED / AI HQ REVIEWER ACCEPT**
(`bf33191`). `record_game_slug`/`record_translation_slug` переживают
concurrent insert (IntegrityError → re-fetch); `FALLBACK_LANGUAGE_CODE`
вынесен в `apps/catalog/constants.py` и используется slug/SEO; добавлены
cross-language negative test и concurrent-insert test (mock пути).
4 файла, без schema/contracts; targeted 7 slug tests + migration guard;
ruff/mypy clean; full suite **1046 tests: 1038 passed, 8 skipped, exit 0**.
Остаток: concurrent test
детерминированно мокает `get_or_create`, реальная DB-гонка не проверялась.

## 0.13. CRM customer accounts — 2026-11-23

`ARCADE-CRM-USERS-001` — **COMPLETED / AI HQ CODE REVIEW ACCEPT; SECURITY REVIEW CONDITIONAL → DELTA RESOLVED** (`4095ed8` + security fixes). Экран `/crm/users/`: поиск login/nickname/email (min 2, citext), фильтры verified/blocked, detail без password/TOTP/recovery, block/unblock с аудитом, delete через `anonymize_user` с 7-дневным окном и подтверждением, export через ту же `export_account_data`.
Security hardening: customer-маршруты не адресуют staff/owner/tombstone; export требует step-up (§2.16.1), delete — step-up + confirm; tombstone не реактивируется; leaderboard только текущая эпоха; пагинация 50; nosniff; CSRF-negative test. Security delta verdict — **resolved**. Targeted 19 tests; full suite **1064 tests:
1056 passed, 8 skipped, exit 0**. Остатки R-049 (block SDK-сессии, tombstone credentials) закрыты follow-up задачами `a9e7d2b`/`08ab9c7` — см. §0.16; live CSRF/HTTP not tested; узкая гонка create_session остаётся.

## 0.14. CRM taxonomy — 2026-11-23

`ARCADE-CRM-TAXONOMY-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`98b848c` + minor fixes). `/crm/genres/` и `/crm/tags/` list/create/edit/delete
под `CONTENT_MANAGE`; genre code/sort_order/image + per-language translations;
tag code/needs_translation + translations; delete блокируется при
`GameGenre`/`GameTag`/primary genre; requires-translation queue; audit.
Migration `crm.0006` — choices-only AlterField для новых audit actions (без
изменения структуры/данных БД). Исправлены minor review: queue filter
case-insensitive, очистка заменённого/удалённого genre image после commit,
slug validation. 9 targeted tests; ruff/mypy clean; full suite **1072 tests:
1064 passed, 8 skipped, exit 0**. Остаток: image cleanup при rollback новой
загрузки не гарантирован; live staging/prod NOT TESTED.

## 0.15. CRM ratings moderation — 2026-11-23

`ARCADE-CRM-RATINGS-001` — **COMPLETED / AI HQ REVIEW ACCEPT** (`c577416` +
minor fixes). `/crm/moderation/` ratings: фильтры game/value 1–5/visibility,
сводка overall average и per-value distribution одним aggregate-запросом;
hide/restore с reason и audit не менялись. Исправлены minors: добавлено
пояснение, что сводка считается по всем отфильтрованным оценкам, а таблица
показывает последние 100; убрано silent truncation game-фильтра.
25 targeted tests; ruff/mypy clean; full suite **1075 tests: 1067 passed,
8 skipped, exit 0**. Остаток: строки сверх 100 в таблице не пагинируются
(disclosed); staging/prod NOT TESTED.

## 0.16. R-049 follow-ups — 2026-11-23

`ARCADE-R049-SESSION-REVOCATION-001` (`a9e7d2b`) и
`ARCADE-R049-TOMBSTONE-CREDENTIALS-001` (`08ab9c7`) — **COMPLETED / AI HQ
REVIEW ACCEPT**. Блокировка клиента в одной транзакции переводит его
`created`/`active` GameSession в `aborted`, обнуляет ticket hash/expiry и
binding nonce; activate/heartbeat/submit после этого возвращают
`E_SESSION_EXPIRED`, unblock ничего не переиздаёт. Tombstone-анонимизация
удаляет RecoveryCode/OwnerRecoveryCode, ставит unusable password и очищает
TOTP secret/confirmed/counter. QA pass; targeted tests 17 + 18 + DB-001/CRM
delete; migration guard clean; full suite **1079 tests: 1071 passed,
8 skipped, exit 0**. Остаток R-049: узкая гонка `create_session`
(advisory-lock) с revoke-сканом не сериализована; inverse ordering оставляет
завершённый результат намеренно; live SDK/staging NOT TESTED.

## 0.17. CRM artifact downloads — 2026-11-23

`ARCADE-ARTIFACTS-DOWNLOAD-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`f8c3a52` + docstring fix `91c9c0f`). Staff-only CRM endpoints скачивают
original ZIP побайтово, runtime tree как zip и per-version validation/
autotest/import reports в JSON/Markdown. Пути выводятся только из
`package_hash`/`runtime_hash` через `artifacts.py`, проверяются containment и
symlink; ZIP/runtime требуют step-up, все ответы — attachment с фиксированным
именем, `nosniff`, `private, no-store`; missing/unknown → 404. 6 targeted
tests; full suite **1085 tests: 1077 passed, 8 skipped, exit 0**. Остаток
R-050: TOCTOU при write-доступе к artifact root, runtime zip bytes не
гарантированно стабильны, real nginx/volume E2E NOT TESTED.

## 0.18. CRM game records tab — 2026-11-23

`ARCADE-CRM-GAME-RECORDS-001` — **COMPLETED / AI HQ REVIEW ACCEPT after one
reject** (`db8a835` + docstring fix `551e73e`). В карточке игры CRM появилась
read-only секция текущей таблицы рекордов и архивных эпох: rank/nickname/
value/achieved_at/trust_level, пагинация 25, селектор эпох, empty state.
Порядок и rank переиспользуют публичный `leaderboard_ordering`/`annotate_rank`;
показываются только `is_public=True`, записи не меняются. Первый review
отклонил попытку: ISO-строка передавалась в `|date`, колонка даты была пустой,
а тест проверял только context. Retry перевёл `RecordRow.achieved_at` в
datetime и добавил проверку HTML. 5 targeted tests; full suite **1090 tests:
1082 passed, 8 skipped, exit 0**. Остаток: live browser/staging NOT TESTED.

## 0.19. Catalog genre pagination — 2026-11-23

`ARCADE-CATALOG-GENRE-PAGINATION-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`0c4e64d`). Публичная страница жанра использует общий
`apps/catalog/services/pagination.py`: page bounds/clamping, сохранение
active sort/filters в ссылках, компонент пагинации, canonical и
`noindex,follow` на глубоких страницах; single-page жанр не показывает
pagination chrome. 5 targeted tests + catalog regression; full suite
**1095 tests: 1087 passed, 8 skipped, exit 0**. Остаток: live
HTTP/nginx/staging NOT TESTED; неиспользуемый context-key `games` оставлен
для обратной совместимости (informational).

## 0.20. App F race/idempotency tests — 2026-11-23

`ARCADE-APPF-RACE-TESTS-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`7af18bb`, test-only). Добавлены 8 тестов: параллельные `submit_result`
(ровно один лучший `LeaderboardEntry`, без дублей/потерь), конкурентные
рейтинговые голоса с лимитами ≤1/24h и ≤5/30d + UNIQUE(game,user), storage
со stale If-Match/ETag и конкурентной записью JSONB, повтор
Idempotency-Key. Targeted 8/8; миграций нет; full suite **1103 tests:
1095 passed, 8 skipped, exit 0**. Остаток: тесты service-level, HTTP/CSRF/
throttle/ETag round-trip остаётся на существующих integration-тестах;
live browser/staging NOT TESTED.

## 0.21. Session create race — 2026-11-23

`ARCADE-SESSION-RACE-001` — **COMPLETED / AI HQ REVIEW ACCEPT after one
malformed review retry** (`2ac43e1`). `create_session` внутри транзакции
берёт `select_for_update` на User и перепроверяет `is_active`; `anonymize_user`
берёт тот же User row lock перед revoke-сканом. Сессия не может появиться
для блокируемого/анонимизируемого аккаунта; R-049 в коде закрыт. Два
concurrency-теста (block и anonymise) + 19 CRM users tests; full suite
**1105 tests: 1097 passed, 8 skipped, exit 0**. Остаток: live SDK/staging
NOT TESTED; pre-existing lock-order inversion вынесен в R-051.

## 0.22. Artifact download TOCTOU — 2026-11-23

`ARCADE-ARTIFACTS-TOCTOU-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`75d0159`). Original ZIP и runtime-дерево открываются один раз:
`O_NOFOLLOW`, `fstat`/inode сверяются с разрешённым путём, дочерние entries
открываются через `dir_fd`; symlink/path-swap → `ArtifactUnavailable`.
4 новых TOCTOU-теста + 6 прежних; full suite **1109 tests: 1101 passed,
8 skipped, exit 0**. Остаток R-050: runtime-файлы читаются в память целиком,
runtime zip не hash-verified, real nginx/volume E2E NOT TESTED.

## 0.23. Runtime JSON-schema validation — 2026-11-23

`ARCADE-RUNTIME-JSONSCHEMA-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`855caa1`; tooling fix `3e037c4`). `host_protocol.js` и `ba-sdk.js` валидируют
envelopes/payloads явными per-message schema-таблицами (JSON-Schema-subset)
вместо ad-hoc проверок; нарушения дают структурированный `E_MESSAGE_INVALID`;
vendored SDK-копии синхронизированы. Trusted-envelope spoofing по-прежнему
молча отбрасывается (security-justified). 19/19 JS tests на main (включая
negative/oversized/source/origin/replay); Python contract/package tests
зелёные; full suite **1109 tests: 1101 passed, 8 skipped, exit 0**.
Остатки: R-052 pre-existing `myBest` wire-shape mismatch (follow-up), R-053
ручное зеркалирование схем, browser/staging E2E NOT TESTED.

## 0.24. SDK myBest contract fix — 2026-11-23

`ARCADE-SDK-MYBEST-001` — **COMPLETED / AI HQ REVIEW ACCEPT** (`20f379c`).
Host `bestOnly` теперь отвечает `{entries, myRank}` по
`ba_leaderboard_data`; SDK `myBest` извлекает `{value, achievedAt}` из
единственной entry, `null` при отсутствии; value=0 обрабатывается корректно.
JS **23/23**; full Python suite **1109 tests: 1101 passed, 8 skipped,
exit 0**. Остаток: nickname в bestOnly entry = null (schema-legal); browser
E2E NOT TESTED.

## 0.25. Session API camelCase — 2026-11-23

`ARCADE-SESSION-API-CAMELCASE-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`16068f4`; reviewer-prompt fix `3a91997`). `POST /api/v1/sessions` отдаёт
`{sessionId, ticket, expires_at}` по C-001/SESSION_ID_PROTOCOL; player.js
читает только `sessionId`, dual-handling и snake_case mock-и удалены; SDK уже
использовал camelCase. JS **23/23**, targeted sessions 41/41, full suite
**1109 tests: 1101 passed, 8 skipped, exit 0**. Probe/Playwright E2E NOT
TESTED (нет live dev stack в sandbox); `expires_at` намеренно оставлен
snake_case до отдельного решения (§7), alias не выдаётся — R-054.

## 0.26. Artifact streaming — 2026-11-23

`ARCADE-ARTIFACTS-STREAMING-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`8d22aee` + fixes `167ece6`). Original ZIP проверяется по SHA-256 до
отправки тела и стримится bounded-chunk через проверенный descriptor;
runtime zip пишется в temp-file и отдаётся FileResponse, без `io.BytesIO`.
Corrupted package → `ArtifactUnavailable`/404 без частичного тела; symlink/
path-swap защиты сохранены; spool закрывается при любом исключении.
13 targeted tests; full suite **1112 tests: 1104 passed, 8 skipped,
exit 0**. Остаток R-050: ZIP читается дважды (in-place swap между hash и
stream не детектируется), runtime zip не hash-verified, real nginx/volume
E2E NOT TESTED.

## 0.27. Single-source host schemas — 2026-11-23

`ARCADE-RUNTIME-SCHEMA-SINGLE-SOURCE-001` — **COMPLETED / AI HQ REVIEW
ACCEPT** (`f9a75d4` + generator guard `d1c4e6f`). Host registry
`static/src/js/host_schemas.generated.js` генерируется из
`schemas/messages/*.json` (flatten `$ref`/`allOf`), parity test падает при
drift; generator отвергает неподдерживаемые JSON-Schema keywords вместо
тихого drop. Wire-поведение для SDK/host сохранено; DRAFT-схемы уточнены
(лимиты/maxLength) — R-055. JS 23/23; full suite **1113 tests: 1105 passed,
8 skipped, exit 0**. Остаток: `npm run build` не вызывает генерацию (drift
ловится тестом); browser/staging E2E NOT TESTED.

## 0.28. App F lock order — 2026-11-23/24

`ARCADE-SESSION-LOCK-ORDER-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`92ef3b1` + comment fix `f871f06`). `submit_result` и `heartbeat` берут
User row lock до GameSession, как `create_session`/`anonymize_user`;
`submit_result` дополнительно проверяет `is_active` под локом. Три
concurrency-теста (submit vs anonymize/block, heartbeat); targeted 22/22 и
race suite 8/8; full suite **1116 tests: 1108 passed, 8 skipped, exit 0**.
R-051 закрыт. Остаток: R-056 `put_storage` вне scope; live load/staging
E2E NOT TESTED.

## 0.29. CRM moderation pagination — 2026-11-24

`ARCADE-CRM-MODERATION-PAGINATION-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`07a287a` + fix `380cd11`). Очереди оценок и жалоб пагинируются по 50;
rating-сводка считается по всему filtered set, не по странице; фильтры
game/value/status и обе page-позиции сохраняются при переходе между
страницами любой очереди. 13 targeted tests (120 votes + 120 complaints,
page 2, summary=120); full suite **1117 tests: 1109 passed, 8 skipped,
exit 0**. Остаток: browser/staging NOT TESTED.

## 0.30. Storage lock order — 2026-11-24

`ARCADE-STORAGE-LOCK-ORDER-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`bcd99a7`). `put_storage` для user subject берёт User row lock до storage
advisory/row и перепроверяет `is_active`; guest-ветка не изменена. Запись не
может появиться после anonymize/block, FK deadlock cycle устранён. Четыре
parametrized race-теста с anonymize/block; targeted 26/26; full suite
**1121 tests: 1113 passed, 8 skipped, exit 0**. R-056 закрыт. Остаток:
live load/staging E2E NOT TESTED.

## 0.31. Artifact single-pass hash — 2026-11-24

`ARCADE-ARTIFACTS-SINGLE-PASS-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`ee9e9c4`). Original ZIP читается из проверенного `O_NOFOLLOW` handle один
раз: копируется в temp spool с одновременным SHA-256, сравнивается с
`package_hash`, и отдаётся только проверенный spool; mismatch → 404 без
единого байта тела. Double-read/in-place-swap окно устранено. 15 targeted
tests (byte-exact, mutation, chunked, symlink/swap); full suite **1123
tests: 1115 passed, 8 skipped, exit 0**. R-050 закрыт в коде; остаток:
runtime zip не hash-verified, real nginx/volume E2E NOT TESTED.

## 0.32. Runtime hash verification — 2026-11-24

`ARCADE-RUNTIME-HASH-VERIFY-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`8f9f7ac`). CRM runtime download собирает zip через verified-descriptor walk,
накапливает per-file SHA-256 по arcname и сравнивает канонический tree digest
(`name\0hex\n`, `runtime_hash_for`) с `version.runtime_hash` до отдачи;
mismatch → `ArtifactUnavailable`/404 без тела. 17 targeted artifact tests
(valid/mismatch); full suite **1125 tests: 1117 passed, 8 skipped, exit 0**.
R-050 закрыт в коде; остаток: real nginx/volume E2E и нагрузка больших
runtime NOT TESTED.

## 0.33. SDK pending-request abort — 2026-11-24

`ARCADE-SDK-ABORT-PENDING-001` — **COMPLETED / AI HQ REVIEW ACCEPT**
(`ebe7d30` + test cleanup `b34a288`). При `exit()`/`ba:newSession` SDK
немедленно settle-ит все pending-запросы (`E_TIMEOUT`/cancelled), удаляет их
таймеры и игнорирует late responses; `newSession`-запрос не отменяет сам
себя. Три JS-теста; JS **26/26**; full Python suite **1125 tests: 1117
passed, 8 skipped, exit 0**. Остаток: browser/staging E2E NOT TESTED.

`ARCADE-RUNTIME-BUILD-SCHEMAS-001` — **BLOCKED**: wiring schema generation в
`npm run build` ломает Docker assets stage (`scripts/`/`schemas/` не
копируются, node:22-slim без python3). Drift уже ловится parity-тестом и
`check:schemas`; изменение Dockerfile вне согласованного scope.

## 0.34. AI HQ P0 foundation — 2026-11-24

**AI-HQ-CI-001** (`a0aa34b`) — **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT;
GitHub CI run NOT VERIFIED** (нет `gh`/токена в среде). Добавлены
`redis-throttle` service и `REDIS_THROTTLE_URL` в CI, ruff/mypy расширены на
`autonomy/` и `scripts/`, исправлен `self_check` в FakeRunner, обновлён
sandbox-copy тест, добавлен отдельный диагностический coverage step с
`COVERAGE_FILE=.coverage.autonomy`. Локально: 38 affected tests, mypy 381
файл clean, coverage autonomy/devcontrol 73 %.

**AI-HQ-A1** (`1f46062`) — **COMPLETED / SECURITY-AUDITOR ACCEPT** после
трёх раундов. Developer/QA больше не могут запускать host
pytest/mypy/ruff/npm: разрешены только пять точных команд trusted
main-checkout раннера (`--source-root . --tool pytest|pytest
migrations_check|ruff|mypy|js --timeout 1800`), без wildcard и shell-чейнинга.
Раннер принимает только реальный linked worktree под `.autonomy/worktrees`,
требует `BA_TASK_WORKTREE`, проверяет `.git`-файл/gitdir, копирует без
`.env/certs/creds`; JS запускается в node-only read-only контейнере, Python —
в прежнем secret-free контейнере. `_changed_files` выводит коммитимый набор
из Git, а не из отчёта разработчика; `PROTECTED_PARTS` закрывает
autonomy/devcontrol/scripts/agents/skills/workflows/infra/sdk/schemas/
Dockerfile/Makefile/package/pre-commit/compose; reviewer лишён Bash.
Full suite **1130 tests: 1122 passed, 8 skipped, exit 0**. Остатки: R-040
OS-sandbox, полный suite вместо targeted на каждый запуск, продуктовый
`apps/` исполняется в web-контейнере с секретами (осознанная модель),
динамическая семантика exact-match CLI не проверена.

## 0.35. AI HQ A2 — immutable candidate QA — 2026-11-24

**AI-HQ-A2** (`45a69f1`) — **COMPLETED / SECURITY-AUDITOR ACCEPT**.
Developer changes коммитятся в candidate до QA; QA запускается в отдельном
чистом worktree на точном candidate SHA, не может редактировать код; reviewer
получает полный diff без 40k-усечения; QA/reviewer JSON строгий (malformed →
reject, не merge); коммитимый набор выводится из Git, а не из отчёта
developer; merge только после QA pass и reviewer accept; при любом сбое оба
worktree удаляются, main не меняется. 23 affected tests; strict-verdict и
malformed-review tests; full suite **1132 tests: 1124 passed, 8 skipped,
exit 0**. Остатки: QA/reviewer всё ещё доверенные модели (M1), очень большой
diff может исчерпать argv/context (fail-closed), R-040.

## 0.36. Game session lifecycle — 2026-11-24

**B1a** `ARCADE-SESSION-LIFECYCLE-001` (`7da168a`) — **COMPLETED /
CODE-REVIEW ACCEPT**: stale ACTIVE sessions (idle >30 мин или
`max_session_seconds`) лениво истекают при create/activate до проверки cap;
двухфазный захват session locks исключает deadlock с play-credit; beat task
каждые 5 минут идемпотентно истекает и начисляет popularity credit; при
истечении/close кредит не дублируется. 46 session tests, включая
create-sweep vs beat-task race.

**B1b** `ARCADE-SESSION-PLAY-001` (`35ae98f`) — **COMPLETED / CODE-REVIEW
ACCEPT**: `GET /play/` больше не создаёт/активирует сессию и не ставит
`ba_anon`; страница — shell с CSRF/runtime base. Player.js создаёт и
активирует сессию через существующий POST API, только затем создаёт
HostBridge и ставит iframe `src` с `&s=<sessionId>`; ticket остаётся в памяти
родителя; ошибка create видна в `player-status`. Play-тесты 3/3; e2e ожидание
async `src` исправлено, реальный Playwright E2E **NOT TESTED**.

**B1c** `ARCADE-SESSION-HEARTBEAT-SUBMIT-001` (`f7a3779`) — **COMPLETED /
CODE-REVIEW ACCEPT**: перед submit отправляется финальный heartbeat; 410
всплывает сразу, транзиентный сбой не блокирует попытку result, Idempotency-
Key не изменён.

**B1d** `ARCADE-SESSION-PAGEHIDE-001` (`cb92702`) — pagehide отправляет best-effort close
через same-origin `fetch(..., keepalive:true)` с `X-CSRFToken`; sendBeacon
оставлен только fallback без fetch, потому что form-encoded CSRF не проходит
DRF-аутентификацию close API. Close идемпотентен. JS **31/31**; полный Python
suite **1137 tests: 1129 passed, 8 skipped, exit 0**. Остатки: live beat/Redis
и реальный браузерный E2E NOT TESTED; pagehide не гарантирован при kill
браузера.

## 0.63. Who's Undercover? Pass & Play — 2026-11-26

`ARCADE-UNDERCOVER-PASSPLAY-001` — **COMPLETED / CODE-REVIEW ACCEPT**.
Новая игра `games-src/whos_undercover` (версия 1.0.1): 4–12 игроков, 1–3
Undercover, опциональный Mr. White, 10 колод en/ru, приватное раскрытие
ролей, подсказки с таймером, тайное голосование, ничьи, все победы, replay,
звук, projector view, мобильный 360 px. JS core **12/12**, browser E2E
**3/3** (полный E2E 25/25), ZIP импортирован и опубликован через реальный
pipeline; `seed_dev_game` + `make undercover-seed` + CI job. Независимый
code-review ACCEPT; minors закрыты. Live Room осознанно вне MVP: нужен
новый room-контракт платформы. Полный Python suite **1261 passed, 15
skipped, exit 0** (12:13).

`ARCADE-GAME-LANGUAGE-COOKIE-001` — play view теперь фиксирует
`django_language` на странице игры, поэтому unprefixed session API отдаёт
игровой контекст с языком сайта; ru E2E проверяет русские UI и роли.

## 0.62. Player header UX and final regression — 2026-11-25

`ARCADE-PLAYER-HEADER-001` (`ef242eb`) — шапка плеера показывает
локализованное название игры вместо `technical_id`, ограничивает ширину и
переносится на мобильном. Проверки: `test_game_play` 3 passed, JS 31/31,
полный suite **1259 passed, 14 skipped, exit 0** (8:08), browser E2E
**22 passed** (44.6 с), ruff/format clean (485), mypy clean (393),
production-style image build PASS (Playwright 1.65.1, Chromium, pytest
отсутствует). Итоговая оценка готовности — `docs/status/FIRST_WORKING_VERSION.md`.
Остаток: локализация ошибок старта и продуктовая restart-кнопка, UX-полировка.

## 0.61. CI browser E2E and probe seed — 2026-11-25

`ARCADE-CI-BROWSER-E2E-001` (`dba59fb` + `3c997d6` + `331a1a6`) —
**COMPLETED / CODE-REVIEW ACCEPT**. В `.github/workflows/ci.yml` добавлен
обязательный job `e2e`: Ubuntu 24.04, Python 3.14/uv, openssl self-signed
сертификаты, установка Chromium через Playwright, `make env/build/up`,
ожидание стека (`WAIT_SECS=180`, теперь fail-closed), `make probe-seed`,
`make e2e`, cleanup `make down` всегда. `verify_stack.sh` ждёт
`redis-throttle`/`redis-zip` и падает при неготовности. `probe-seed`
публикует runtime от UID 10001 (root без DAC_OVERRIDE не может писать в
app-owned volume). Локально: E2E **22 passed** за 34.5 с, `verify_stack.sh`
здоров, YAML/shell syntax OK. GitHub-hosted run **NOT EXECUTED**; полный
Python suite не менялся (1259/14). Остаток: первый CI run и required-check.

`ARCADE-GAME-E2E-CRITICAL-001` (`f17d239` + `c1e3940` + `71a7274`) —
**COMPLETED / CODE-REVIEW ACCEPT**:
добавлены сценарии guest submit (`E_GUEST_FORBIDDEN`, leaderboard отвечает),
authenticated PB/leaderboard/return, restart (probe Restart button) и exit;
это покрывает старт/submit/save/leaderboard/restart/exit/return.

## 0.60. Isolated ZIP Redis broker — 2026-11-25

`ARCADE-REDIS-BROKER-ISOLATION-001` (`9fc9096`) — **COMPLETED / CODE-REVIEW
ACCEPT**. ZIP-очередь перенесена на отдельный `redis-zip`: default
`redis-broker` убран из `zipnet`,
`zip-worker` видит только `redis-zip`, его broker жёстко
`redis://redis-zip:6379/0`. Издатели используют publisher-only Celery app с
явным Kombu `Connection` (Celery отдаёт env `CELERY_BROKER_URL` приоритет над
`broker=`), beat планирует dispatcher очистки в default-очереди, dispatcher
публикует cleanup в zip broker. Live: zip-worker не резолвит
redis-broker/db/redis-cache; dispatcher→cleanup и `enqueue_extraction`→
`extract_zip_task` доставлены в zip-worker; targeted 66; ruff/format clean
(485), mypy clean (393); полный suite **1259 passed, 14 skipped, exit 0**.
Стоимость и варианты — `docs/tasks/REDIS-ZIP-ISOLATION-001.md`.
Остатки: нет auth внутри zipnet (граница — сеть), staging/prod live NOT TESTED.

## 0.59. Browser autotest runner — 2026-11-25

`ARCADE-BROWSER-AUTOTEST-RUNNER-001` (`a1388da` + `16dba6d`) —
**COMPLETED / CODE-REVIEW ACCEPT** (initial reject → fixes → delta accept).
Импортёр после `store_runtime` вызывает отдельный контейнер `browser-autotest`:
без `.env`/секретов, только `autotestnet`
(nginx + web), без сетей БД/Redis/edge, read-only, caps dropped. Сервис
валидирует payload, запускает Chromium headless shell под единым дедлайном и
возвращает проверки `portal_page`, `sdk_handshake`, `page_errors`; отчёт
мержится со static-отчётом, production требует `playwright=true` (rollback
освобождён). `ignore_https_errors` явный (prod false, dev true); pageerror
собирается только после загрузки портала. Live: positive 3/3 за 4.9 с,
negative — timeout handshake + page error `boom`; env сервиса без секретов,
`db`/`redis-broker` не резолвятся, nginx доступен; client→service PASS.
Staging browser gate выключен до browser-testable topology. Полный suite:
**1256 passed, 14 skipped, exit 0** (повторный прогон; первый дал тот же
известный moderation step-up flake, который прошёл 5/5 отдельно и 45/45
файлом); ruff/format clean (484), mypy clean (392), JS 31/31.
Остатки: prod nginx game hosts/TLS — deploy gate; CI browser E2E; `entry_path`
hardcoded; live importer→service отдельно не прогонялся.

## 0.58. AI HQ OS sandbox — 2026-11-25

`ARCADE-AI-HQ-OS-SANDBOX-001` (`f303b01` + `86b21d6` + `b3f42ce`) —
**COMPLETED / SECURITY-AUDITOR ACCEPT**: каждый реальный model-child
запускается в private user+mount namespace с пустыми `/run` и `/dev/shm`
(host Docker/SSH/unix-сокеты недоступны) и Landlock-правилами: read/execute
системных runtime-путей и Node/Claude, read/write только task worktree и
приватного HOME/TMPDIR; host HOME, main checkout, `.env`, SSH keys и чужие
`/proc` закрыты; при ошибке setup — exit 125. Parent orchestrator сам
запускает фиксированные sandbox-проверки на committed candidate и жёстко
блокирует retry при non-zero; `.git` worktree проверяется перед git-операциями.
Developer/QA больше не имеют Bash. Live: реальный `claude -p` под sandbox
rc 0, `.env` → PermissionError, Docker socket → FileNotFoundError.
Автономность/control-plane: 37 passed, 1 skip (web-container без user ns);
ruff/format/mypy clean (390). Остатки: abstract AF_UNIX/netns, gitdir
worktree ro, cross-task gitdir, live unattended run NOT TESTED.

## 0.57. External audit response — 2026-11-25

Внешний аудит (снимок `47e5f75`) дал P1/P2-находки; код-фиксы приняты
независимыми review:

- `ARCADE-IMPORT-PUBLISHED-BLOCK-001` (`1763554` + `cc9923b`): импорт
  больше не мутирует опубликованную/скрытую/архивную карточку до publish —
  blocker `V_PUBLISHED_UPDATE_BLOCKED`, проверка всего
  `Game.PUBLISHED_STATUSES`, повторная проверка под row lock (TOCTOU);
  duplicate re-upload остаётся идемпотентным. Draft isolation (§4.1) —
  owner-gated `ARCADE-IMPORT-DRAFT-ISOLATION-001`.
- `ARCADE-AUTOTEST-BROWSER-GATE-001` (`50f9135` + `d8c5d9f`): production
  требует `playwright=true`; rollback ранее опубликованных static-only
  версий освобождён для incident recovery; CRM step 4 использует общий gate.
  Реального browser runner пока нет — production publish намеренно
  заблокирован до `ARCADE-BROWSER-AUTOTEST-RUNNER-001`.
- `ARCADE-EVENTLOG-EMPTY-001` (`154de78`): пустой `events=[]` при
  verification profile → quarantine, не heuristic_validated и не
  leaderboard.
- `ARCADE-PAGEHIDE-SUBMIT-RACE-001` (`64d7149`): pagehide не закрывает
  сессию при in-flight submit; server-side terminal op — остаток.

Дополнительно закрыты audit-minors (`8756e8c`, `541280a`, `4bd039c`,
`e136af8`): `probe_seed` вне dev/pytest отклоняется; `schedule_publish`
проверяет validation blockers и покрыт тестом autotest-ветки; eventLog
имеет точный boundary-тест на 2 MiB и общую константу. Финальный полный
suite: **1250 tests: 1237 passed, 13 skipped, exit 0**; pipeline 40,
pipeline+wizard 50, result 30, JS 31; ruff/format/mypy clean (388).
Owner-gated остатки: draft isolation §4.1, PB `is_public` semantics; staging
по-прежнему остановлен, browser E2E не входит в CI. AI HQ OS sandbox,
browser runner и Redis broker isolation закрыты в 0.58–0.60.

## 0.56. Shared leaderboard rank — 2026-11-25

`ARCADE-LEADERBOARD-RANK-UNIFY-001` (`c7bc92e` + `40264c2`) — **COMPLETED /
CODE-REVIEW ACCEPT**: идентичные `_rank` из submit-пути и read-side queries
заменены общей `entry_rank` в `apps/gameplay/services/ranking.py`; формула
§2.11 п.3 (direction, `achieved_at ASC`, `user_id ASC`) теперь в одном
месте, bulk `rank_annotation` оставлен отдельным для profile/CRM. Поведение
и query shape не изменились, циклических импортов нет. Проверки: 50
rank/leaderboard/profile/CRM-record tests, 8 leaderboard tests на дельте
(полный tie-break + сверка с `annotate_rank`), полный suite **1236 tests:
1223 passed, 13 skipped, exit 0**; ruff/format clean (478), mypy clean
(388). Модели: реализация — `deepseek-flash[1m]`, review —
`code-reviewer` (`deepseek-v4-pro`, text-only), ACCEPT + delta ACCEPT.
Остаток: `previous` в submit-пути не фильтруется по `is_public`
(модерационного скрытия строк ещё нет); browser E2E/staging NOT TESTED.

## 0.55. Rank for non-personal-best results — 2026-11-25

`ARCADE-RANK-NONPB-001` (`df8cad6` + `910f268`) — **COMPLETED /
CODE-REVIEW ACCEPT**: при non-PB сабмите больше не возвращается
гипотетическая позиция более слабого прогона (она учитывала собственный
лучший результат пользователя как «лучше»). Rank теперь описывает
единственную строку пользователя в leaderboard: при non-PB — позицию
существующего лучшего результата, при PB — позицию нового. `is_record`
истинно только для нового личного рекорда, который также #1, поэтому NEW
HIGH SCORE не появляется за более слабый прогон. Семантика совпадает с
read-side `me.rank`/`myBest`. Проверки: 29 result tests (добавлены
PB-not-first и lower-is-better non-PB), 19 leaderboard/profile/race tests;
полный suite **1236 tests: 1223 passed, 13 skipped, exit 0**; ruff/format/
mypy clean (387). Модели: реализация — `deepseek-flash[1m]`, review —
`code-reviewer` (`deepseek-v4-pro`, text-only), ACCEPT + delta ACCEPT.
Остатки: нет tie-с-best теста, `_rank` дублируется в results/queries,
`previous` не фильтруется по `is_public` — follow-up
`ARCADE-LEADERBOARD-RANK-UNIFY-001`; browser E2E/staging NOT TESTED.

## 0.54. eventLog UTF-8 byte limit — 2026-11-25

`ARCADE-EVENTLOG-BYTES-001` (`ea47229` + `0a0dbfb`) — **COMPLETED /
CODE-REVIEW ACCEPT**: лимит eventLog 2 MiB теперь считается по UTF-8
байтам, а не по Python-символам. Дополнительно review нашёл crash-path:
`json.loads` принимает lone surrogate, а `.encode("utf-8")` бросал
`UnicodeEncodeError` → 500; сериализатор теперь отдаёт структурированную
ошибку `eventLog contains invalid Unicode`, а
`validate_eventlog_semantics` возвращает её в списке ошибок. Тестовый
payload сделан schema-валидным; добавлены surrogate-тесты для обеих веток.
Проверки: 3 eventLog tests; foundation contracts + game results 38 passed;
полный suite **1234 tests: 1221 passed, 13 skipped, exit 0**;
ruff/format/mypy clean (387). Модели: реализация — `deepseek-flash[1m]`,
review — `code-reviewer` (`deepseek-v4-pro`, text-only), ACCEPT + delta
ACCEPT. Остатки: нет теста ровно на границе 2 MiB, константа 2 MiB
дублируется в serializers/contracts, HTTP-уровень surrogate не
воспроизводился E2E.

## 0.53. Player submit/restart race — 2026-11-25

`ARCADE-SUBMIT-RESTART-001` (`24d9979` + `a81ec48`) — **COMPLETED /
CODE-REVIEW ACCEPT**: игра больше не может запустить следующую сессию,
пока результат предыдущей в пути. Сабмиты одной сессии сериализуются
promise-chain с общим `Idempotency-Key`; `newSession`/`exit` ждут
завершения chain (с перепроверкой, если submit пришёл во время ожидания)
и только затем закрывают сессию/создают новую; два перезапуска
сериализуются. Каждая API-попытка ограничена `AbortSignal.timeout(10s)`,
поэтому зависшая сеть не блокирует restart навсегда. Старые
leaderboard/storage-ответы по-прежнему отбрасываются после смены сессии.
Проверки: обновлённый `player_race` (JS **31/31**), `check:js` clean,
player contract 4 passed. Модели: реализация — `deepseek-flash[1m]`,
review — `code-reviewer` (`deepseek-v4-pro`, text-only), ACCEPT. Остатки
закрыты в `ARCADE-SUBMIT-RESTART-HARDENING-001` (`80eabad`, JS 45/45,
code-review ACCEPT + delta): exit vs pending newSession, тесты
exit/двойного restart/позднего submit, boundary submit surfaced,
терминальный `exited` state. Остаются duplicate idempotent close и
exit-during-create test gap; реальный browser E2E и staging NOT TESTED.

## 0.52. Nightly rating aggregate recalc — 2026-11-25

`ARCADE-RATINGS-NIGHTLY-001` (`006aaca` + `b24ff78` + `4c5dd02`) —
**COMPLETED / CODE-REVIEW ACCEPT**: ТЗ §2.9 требует ночного пересчёта
агрегатов. `recalculate_all` берёт union игр с голосами и существующими
агрегатами, идёт по возрастанию pk, на каждую игру открывает отдельную
транзакцию с одним advisory lock; при совпадении total/count/average/
wr_score/distribution запись не делается, поэтому `recalculated_at` не
двигается и повторный прогон даёт `updated=0`. Dry-run не берёт локов и не
пишет; ошибка одной игры логируется с `game_id` и не останавливает
остальные, soft-timeout пробрасывается. Добавлены дневная beat-задача
`ratings-nightly-recalc` (acks_late, reject_on_worker_lost, 2400/3000 s) и
команда `recalculate_ratings --dry-run --limit N` с ненулевым exit при
ошибках. Проверки: 12 nightly tests, полный suite **1230 tests: 1217
passed, 13 skipped, exit 0**; ruff/format/mypy clean (387);
`makemigrations --check` без изменений. Модели: реализация —
`deepseek-flash[1m]`, plan — `architect`, review — `code-reviewer`
(`deepseek-v4-pro`, text-only), ACCEPT + delta ACCEPT. Остатки: `--limit`
без offset, 6 запросов на игру, 24-часовой catch-up после timeout; live
beat/worker NOT TESTED.

## 0.51. ZIP worker least-privilege env — 2026-11-25

`ARCADE-ZIP-WORKER-SECRETS-001` (`1c19af5` + `d90af22` + `1cbbec3`) —
**COMPLETED / SECURITY-AUDITOR ACCEPT**: изолированный `zip-worker`,
разбирающий недоверенные ZIP, больше не получает полный `.env`. Удалён
`env_file` в base и staging; воркеру передаются ровно 13 не-секретных
переменных: `DJANGO_SETTINGS_MODULE`, `CELERY_BROKER_URL`, `RUN_*`, четыре
переменные квоты и пять worker-side лимитов/TTL. Значения интерполируются
из `.env`/`.env.staging`, сохраняя паритет брокера и лимитов с web.
Проверки: 11 compose tests (exact allowlist, secret-name denylist, quota
parity, defaults vs `base.py`, overlay non-widening, prod pin); полный
suite **1218 tests: 1205 passed, 13 skipped, exit 0**; ruff/format/mypy
clean (384). Live dev: worker healthy, env — только allowlist и системные
переменные, broker URL hash совпал с web, benign probe ZIP прошёл
web→Redis→zip-worker→`COMPLETED.json`, DB/cache DNS недоступны; артефакты
удалены. Модели: реализация — `deepseek-flash[1m]`, plan — `architect`,
review — `security-auditor` (`deepseek-v4-pro`, text-only). Остатки:
dev-lite `.:/app:ro` (M1), пустой `SECRET_KEY` fail-loud (M3), пароль
брокера при requirepass (M4), Sentry из воркера не отправляется (M5);
live staging/prod NOT TESTED.

## 0.50. Complete i18n reseed for reuse-DB — 2026-11-25

`ARCADE-TEST-DB-SEED-001` (`8e5f507` + `995f5d2`) — **COMPLETED**:
transaction-тесты делают flush, а fixture восстанавливал только i18n
0002/0003, поэтому reuse-DB прогон падал на страницах, которым нужны строки
0004-0012. Теперь seed-модули собираются динамически из
`apps/i18n/migrations/[0-9]*_seed_*.py` в порядке миграций (11 модулей),
вызываются идемпотентные `seed_languages`/`seed_strings` перед каждым
transaction-тестом и после teardown; пустой glob или модуль без известной
функции даёт RuntimeError. Проверки: полный suite **1214 tests: 1201
passed, 13 skipped, exit 0** на reuse-DB без `--create-db` (13:00);
targeted transaction+home 4 passed; ruff/format/mypy clean. Модели:
реализация — `deepseek-flash[1m]`, review — `code-reviewer`
(`deepseek-v4-pro`, text-only), ACCEPT + delta ACCEPT. Остатки: прерывание
после flush до teardown-reseed требует следующего transaction-прогона;
один редкий step-up флейк moderation не воспроизведён; продукт не менялся.

## 0.49. Orphan runtime TTL cleanup — 2026-11-25

`ARCADE-RUNTIME-ORPHAN-001` (`34f237f`) — **COMPLETED / CODE-REVIEW ACCEPT**:
runtime-каталоги, на hash которых не ссылается ни одна `GameVersion`,
удаляются по TTL. `cleanup_orphan_runtimes` сканирует обе раскладки
(`<hash>/` и `host_label/<hash>/`), пропускает symlink, не-hash имена,
каталоги моложе `ZIP_RUNTIME_ORPHAN_TTL_SECONDS` (default 24 ч) и ошибки
rmtree; ссылки читаются из `GameVersion.runtime_hash`. Beat-задача
`cleanup_orphan_runtimes` выполняется раз в сутки (acks_late,
reject_on_worker_lost, time limits 240/300), идемпотентна и логирует
`pipeline.runtime_orphan_removed`. Default worker теперь монтирует
`runtime_data` rw и получает `ZIP_PUBLIC_RUNTIME_ROOT=/app/runtime` — без
этого cleanup был молчаливым no-op (поймано review). Проверки: 4 новых
теста (referenced/expired/fresh/symlink/flat, идемпотентность, beat/task
registration, missing/symlink root) + compose regression; полный suite
**1214 tests: 1201 passed, 13 skipped, exit 0** на свежей БД; ruff/format/
mypy clean (383). Live: worker пересоздан с rw-томом, aged orphan удалён,
событие в логе. Модели: реализация — `deepseek-flash[1m]`, review —
`code-reviewer` (`deepseek-v4-pro`, text-only), reject (missing mount) →
delta accept. §5.5 закрыт; остатки — live beat/staging NOT TESTED,
protect-по-ссылке проверен unit-тестами (dev-БД без `GameVersion`).

## 0.48. Concurrent same-game import — 2026-11-25

`ARCADE-ZIP-CONCURRENT-IMPORT-001` (`03aaf0f`) — **COMPLETED /
CODE-REVIEW ACCEPT**: два одновременных импорта нового `technical_id`
больше не создают две карточки. `_persist` первым делом берёт
`pg_advisory_xact_lock` по lowercased `technical_id`, затем под
`select_for_update` повторно читает `Game` и усыновляет карточку,
созданную параллельным импортом; `created`/`updated` и отчёт
пересчитываются. `IntegrityError` с constraint
`catalog_game_technical_id_key` репортится как новый `V_ID_CONFLICT`,
остальные — `V_VERSION_DUP`. `store_runtime` при проигранной rename-гонке
проверяет хэш существующего target и возвращает идентичный бандл.
Проверки: реальный двухпоточный импорт (ровно одна Game/Version, статусы
created+duplicate), spy на advisory lock, adoption-тест,
constraint-классификация, forced rename-race и tampered-target; полный
suite **1210 tests: 1197 passed, 13 skipped, exit 0** на свежей БД;
ruff/format/mypy clean (383). Модели: реализация — `deepseek-flash[1m]`,
review — `code-reviewer` (`deepseek-v4-pro`, text-only), reject → delta
accept. Остатки: orphan runtime закрыт в `ARCADE-RUNTIME-ORPHAN-001`
(`34f237f`); error-code асимметрия rename-ветки; отчёт может содержать
I_IMPORT_CREATED после rollback (cosmetic); threaded-тест без barrier
(как принятый App F harness); `manifest["id"]` vs get; live staging
NOT TESTED.

## 0.47. Stale ZIP job reaper — 2026-11-25

`ARCADE-ZIP-JOB-REAPER-001` (`1687517`) — **COMPLETED / CODE-REVIEW ACCEPT**:
`reap_stale_extraction_jobs` идемпотентно переводит `ZipExtractionJob` в
RUNNING старше `ZIP_JOB_STALE_SECONDS` (default 600 s; fallback на
`created_at`, если `started_at` пуст) в TIMEOUT с `X_JOB_STALE`,
`finished_at` и `updated_at`; UPDATE защищён `status=RUNNING`, поэтому
повторный reaper и терминальные задания не затрагиваются. Beat-задача
`reap_stale_zip_jobs` выполняется каждые 5 минут (time limits 240/300);
позднее завершение web-импорта остаётся авторитетным и перезаписывает
timeout. 3 reaper tests (stale/recent/exact-TTL/null-started, terminal и
queued не трогаются, идемпотентность, task body, beat entry); полный suite
**1203 tests: 1190 passed, 13 skipped, exit 0** на свежей БД; ruff/format/
mypy clean (383). Модели: реализация — `deepseek-flash[1m]`, review —
`code-reviewer` (`deepseek-v4-pro`, text-only), accept после delta.
Остатки: beat только при включённом profile `beat` (операционно); нет
CANCEL-маркера для queued worker (bounded deadline/cleanup); draft остаётся
`uploaded` до 7-дневного purge; инвариант TTL > wait+deadline не
проверяется на старте; OR-запрос использует status-индекс; новый env не
внесён в BA-ENV (owner-контракт); live beat NOT TESTED.

## 0.46. Reset tokens invalidated on email change — 2026-11-25

`ARCADE-EMAIL-RESET-INVALIDATION-001` (`26d8075`) — **COMPLETED /
SECURITY-AUDITOR ACCEPT**: password-reset ссылка, выданная на старый адрес,
больше не действует после смены/удаления email. Изменение email
инвалидирует `PASSWORD_RESET` и `EMAIL_VERIFY` в той же транзакции, что и
запись `EmailAddress`; удаление делает delete+invalidate атомарно.
`password_reset_confirm` после consume проверяет, что у пользователя есть
verified-адрес, совпадающий с email токена (casefold), и что аккаунт
активен; иначе нейтральный redirect без смены пароля. Токены неактивных
аккаунтов не принимаются. 25 `test_accounts` (смена/удаление инвалидируют
токен, старый пароль остаётся; confirm-mismatch с живым токеном; полный
reset flow); полный suite **1200 tests: 1187 passed, 13 skipped, exit 0**
на свежей БД; ruff/format/mypy clean (382). Модели: реализация —
`deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`,
text-only), accept после delta. Остатки: строгий submission-order race
(`ARCADE-EMAIL-RESET-RACE-001`; эффективный порядок линеаризуем, фикс
требует единого lock order); timing-oracle в `password_reset_request`
(pre-existing); single-address assumption; inactive-token остаётся unused
до reactivation; live staging NOT TESTED.

## 0.45. Verified restore-check — 2026-11-25

`ARCADE-RESTORE-CHECK-001` (`cdb567a`) — **COMPLETED / SECURITY-AUDITOR
ACCEPT**: restore-check больше не объявляет SUCCESS по одному числу таблиц.
Отклоняются отсутствующий/пустой/недоступный дамп; SHA-256 сверяется с
успешным `BackupRun` до любых операций с БД и повторно после `pg_restore`;
DROP выполняется с `WITH (FORCE)`; после restore проверяются непустой
`public`, все `REQUIRED_TABLES` (accounts/catalog/gameplay/crm core,
`django_migrations`) и непустая `django_migrations`. В `BackupRun.meta`
пишутся `backup_run_id`, `sha256`, `table_count`, `required_tables`,
`migration_count`; нечисловой SQL-ответ — ошибка; pre-flight OSError
завершает run как failed. 22 unit-теста; полный suite
**1197 tests: 1184 passed, 13 skipped, exit 0** на свежей БД; ruff/format/
mypy clean (382). **Реальный restore на dev** текущим кодом:
`OK verified_at=2026-11-25 01:42:13`, metadata 44 таблицы / 42 миграции /
10 обязательных таблиц, temp DB удалена; staging/production NOT TESTED.
Модели: реализация — `deepseek-flash[1m]`, review — `security-auditor`
(`deepseek-v4-pro`, text-only), accept после delta. Остатки: swap A→B→A
вокруг pg_restore (staff-level FS; закрытие — `/proc/self/fd/N`); нет
advisory-lock между одновременными проверками (spurious visible failure,
не false SUCCESS); проверка структурная, не построчная; роль-суперюзер
БД — owner-gated §5.4; cron использует baked image (нужен rebuild для
нового кода); file-level S608 noqa.

## 0.44. Malformed Content-Length — 2026-11-25

`ARCADE-CONTENT-LENGTH-001` (`ab62a7d`) — **COMPLETED / CODE-REVIEW ACCEPT**:
`SessionResultView` больше не парсит `CONTENT_LENGTH` незащищённым `int()`.
Отсутствующий/пустой заголовок трактуется как 0, нечисловой/отрицательный —
400 `E_INVALID_REQUEST`, превышение лимита — 413 `E_PAYLOAD_TOO_LARGE`;
except-кортеж parenthesized с `# fmt: skip`, чтобы форматтер не переписал
его в PEP 758-форму. Unit-тесты покрывают missing/empty/0/MAX/5000 digits,
non-numeric, negative и oversized; dispatch-level интеграционный тест
проверяет реальный authenticated/CSRF запрос к result-маршруту с
некорректным заголовком. Полный suite **1188 tests: 1175 passed,
13 skipped, exit 0** на свежей БД; ruff/format/mypy clean (382). Модели:
реализация — `deepseek-flash[1m]`, review — `code-reviewer`
(`deepseek-v4-pro`, text-only), reject → delta accept. Попутно исправлен
независимый time-flake `test_credit_window_counts_unique_once_per_30_minutes`
(`116efbd`): фиксированное UTC-полдне вместо `timezone.now()`, иначе прогон
через полночь UTC разносил кредиты по двум строкам `GameDailyStats`.
Остатки: `int()` лоялен к пробелам/`+`/подчёркиваниям/unicode-цифрам (как
Django/DRF), не 500; chunked/без Content-Length отклоняется DRF
(pre-existing); 413 через dispatch не тестировался; live gunicorn/nginx
NOT TESTED.

## 0.43. Blocked votes excluded immediately — 2026-11-25

`ARCADE-RATINGS-BLOCK-001` (`766029e`) — **COMPLETED / SECURITY-AUDITOR
ACCEPT**: `recalculate_user_ratings(user)` пересчитывает все игры
пользователя в детерминированном порядке `game_id`, поэтому multi-game
advisory locks берутся по возрастанию и block/unblock, staff
activation/deactivation и удаление аккаунта не могут образовать
deadlock-цикл. Helper вызывается на каждом реальном переходе `is_active`;
`vote()` внутри транзакции берёт User row lock и повторно проверяет
`is_active` до advisory lock, поэтому block, закоммиченный после быстрой
проверки, отклоняет голос. Оценки остаются в БД и возвращаются в агрегат
при unblock (TS §2.9 п.4). 5 `test_ratings_block` (исключение/восстановление,
детерминированный порядок на non-monotonic UUIDv4, stale-active отказ,
unblock не-голосовавшего, recalculate-фильтр) + 30 related CRM/ratings;
полный suite **1183 tests: 1170 passed, 13 skipped, exit 0** на свежей БД;
ruff/format/mypy clean (382). Модели: реализация — `deepseek-flash[1m]`,
review — `security-auditor` (`deepseek-v4-pro`, text-only), **accept** после
delta. Остатки: thread-based block-vs-vote race test отложен из-за
`ARCADE-TEST-DB-SEED-001`; ночной пересчёт и deploy-backfill для уже
заблокированных — `ARCADE-RATINGS-NIGHTLY-001`; block тяжёлого
голосовавшего — O(votes) запросов под lock; `activate_session`/`heartbeat`
is_active — session residual; live staging NOT TESTED.

## 0.42. Explicit CRM block/unblock — 2026-11-24

`ARCADE-CRM-BLOCK-IDEMPOTENT-001` (`88c2a64`) — **COMPLETED /
SECURITY-AUDITOR ACCEPT**: `/block/` и `/unblock/` больше не вызывают один
toggle. `_set_user_active` под User row lock выставляет запрошенное
состояние: повторный block не разблокирует, повторный unblock не блокирует,
no-op не пишет audit и не повторяет revoke; реальный переход сохраняет
прежний audit `USER_BLOCKED`/`USER_UNBLOCKED` и отзыв SDK-сессий/билетов при
блокировке, tombstone/self guards сохранены. Detail POST принимает только
явные `block`/`unblock`/`delete`; маршруты `toggle/` и `toggle-block/`
удалены. 27 `test_crm_users` (идемпотентность, ровно один audit,
authentication flip, tombstone, block-vs-submit/anonymise/storage/
create-session races); полный suite **1178 tests: 1165 passed, 13 skipped,
exit 0** на свежей БД (прогон ~65 мин из-за нагрузки); ruff/format/mypy
clean (382). Модели: реализация — `deepseek-flash[1m]`, review —
`security-auditor` (`deepseek-v4-pro`, text-only), **accept**.
Остатки: оценки заблокированных исключаются из денормализованного агрегата
только фильтром чтения/ночным пересчётом — следующая задача
`ARCADE-RATINGS-BLOCK-001`; no-op block не повторяет revoke
(теоретическое legacy-окно); `activate_session`/`heartbeat` не
перепроверяют `is_active` под lock (отдельный legacy-срез); tombstone-
сообщение для block сформулировано как «разблокировать»; unblock не входит
в 403/CSRF матрицу; step-up для block не требуется по §2.16.1; live staging
NOT TESTED.

## 0.41. Safe rollback and publication history — 2026-11-24

`ARCADE-ROLLBACK-SAFE-001` (`ecfb419`) — **COMPLETED / SECURITY-AUDITOR
ACCEPT**: `publish_version` и `rollback_version` пишут append-only
`AdminAuditLog` в одной транзакции с переключением `current_version`
(actor/IP, before/after); CRM-view и wizard больше не пишут второй audit.
Rollback разрешён только на версию, которая уже фигурирует в истории
публикаций, проходит validation (0 blockers) и autotest, и совпадает по
score direction/schemaVersion с фактической текущей опубликованной версией
(manifest, не import-time поля `Game`). Статус игры сохраняется:
published/hidden/archived допустимы, hidden/archived не перепубликуются,
draft/review отклоняются; rollback никогда не выставляет `published`.
Новые причины: `V_NOT_PUBLISHED`, `V_GAME_NOT_PUBLISHED`,
`V_SCORE_RULES_CHANGED`. 12 rollback tests + обновлённые CRM audit/step-up
тесты; полный suite **1177 tests: 1164 passed, 13 skipped, exit 0** на
свежей БД; ruff/format/mypy clean (382). Модели: реализация —
`deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`,
text-only), reject → delta accept; ложная syntax-находка (PEP 758)
опровергнута `ast.parse` и реальным импортом на Python 3.14.10.
Остатки: concurrency publish-vs-rollback test заблокирован
`ARCADE-TEST-DB-SEED-001` (row locking корректен по static review);
публикации до появления CRM-аудита и dev `probe_seed` не дают истории —
rollback консервативно блокируется; будущий scheduled-publish task обязан
вызывать `publish_version`; смена score rules требует owner-решения об
эпохе и сейчас блокируется; live staging NOT TESTED. Один полный прогон
упал 1165 errors из-за `DuplicateDatabase`/`ObjectInUse` после
остановленного предыдущего прогона; после очистки сессий gate зелёный.

## 0.40. Registration limits and real-Redis atomicity — 2026-11-24

`ARCADE-REGISTRATION-LIMITS-001` (`bbfdcaf`) — **IMPLEMENTED /
SECURITY-AUDITOR ACCEPT; OWNER DECISION REQUIRED**: регистрация ограничена
device 3/сутки + IP 30/сутки (было 3/сутки только по IP). Device key —
хэш CSRF-cookie с fallback `nocookie:<normalized IP>`; слот резервируется до
валидации и возвращается при невалидной форме/ошибке сохранения,
сохраняется при успехе. IPv6 /64 и IPv4-mapped collapse применяются к
device/IP ключам. Review обнаружил блокирующий дефект: pickle-сериализатор
throttle-кэша ломал атомарный INCR на реальном Redis, django-redis
переходил на неатомарный GET/SET; добавлен JSON-сериализатор (закрывает
также real-Redis неатомарность `de08292`), `ConnectionInterrupted` включён
в fail-closed, добавлен real-Redis конкурентный тест (29 seed + 20 потоков
→ ровно один allowed) и view-lifecycle тесты reserve/release.
49 targeted; полный suite **1166 tests: 1153 passed, 13 skipped, exit 0**
на свежей БД; ruff/format/mypy clean (382). Модели: реализация —
`deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`,
text-only), reject → delta accept.

**OWNER DECISION REQUIRED — расхождения с Приложением E:** (1) device key
через CSRF ротируется при login, поэтому 3/сутки на устройство фактически
~1/token-cycle; строгий device-лимит требует signed device cookie и
обновления cookie policy/legal. (2) Appendix E требует challenge после 3 и
жёсткий блок 100; реализован hard 30/day без challenge, а denied attempts
сохраняют слоты — burst может временно блокировать NAT. Binding-контроль
сейчас — атомарный IP 30/сутки. Остатки: release get/decr TOCTOU;
production trusted-proxy allowlist; live load/staging NOT TESTED.

## 0.39. Account security throttling — 2026-11-24

`ARCADE-AUTH-THROTTLE-001` (`de08292`) — **COMPLETED / SECURITY-AUDITOR
ACCEPT**: счётчики входа/2FA/восстановления/регистрации переведены с общего
allkeys-lru cache на выделенный `throttle` (noeviction) с socket timeouts
1 s. `login_attempt`/`two_factor_attempt` атомарно резервируют попытку до
аутентификации (Argon2) — 5/15 мин и 10/15 мин на аккаунт; успех очищает
аккаунтный счётчик; IP считает только неудачи (60/15 и 30/15). Password
reset — 3/ч на аккаунт и 20/ч на IP, каждый запрос; регистрация резервирует
слот 3/сутки на IP (device key — следующая задача) и возвращает его при
невалидной форме или ошибке сохранения. Security-critical лимиты (auth и
complaints) при отказе Redis fail-closed: нейтральный 503 для форм и 429
`E_RATE_LIMIT` для complaints; публичные игровые лимиты остаются fail-open.
IPv6 агрегируется /64 общим helper'ом `apps/core/net.py`; reset-бакет
использует `casefold`; неудачный owner-recovery пишет `EVENT_2FA_FAILED`.
43 targeted tests (20-поточный login cap, IPv6 /64, 2FA/reset IP-лимиты,
release, fail-closed формы/complaints); полный suite
**1159 tests: 1146 passed, 13 skipped, exit 0** на свежей БД; ruff/format/
mypy clean (382 файла). Модели: реализация — `deepseek-flash[1m]`, review —
`security-auditor` (`deepseek-v4-pro`, text-only), initial + delta accept.
Остатки: account-lockout DoS — свойство выбранной политики; IP-failure
счётчики неатомарны (кратковременный burst overshoot); TTL-repair через
best-effort delete без Lua; malformed 2FA не увеличивает IP-failures; shared
unknown-IP bucket только при misconfigured deployment; device key регистрации
(`ARCADE-REGISTRATION-LIMITS-001`); challenge O4; live Redis/load/staging
NOT TESTED.

## 0.38. Game API throttling scopes — 2026-11-24

`ARCADE-THROTTLE-001` (`b953419`) — **COMPLETED / SECURITY-AUDITOR ACCEPT**:
create/activate/close больше не делят бакет `sessions`. Create остаётся
subject 30/ч + guest-IP 600/ч; activate и close получили отдельные
subject-бакеты 30/ч (Приложение E не задаёт их ставку; активаций и закрытий
не может быть больше созданий). Results получил вторичный IP-лимит 1200/ч
(subject 60/ч). Complaints приведены к Приложению E: 5/сутки на субъект +
30/сутки на IP вместо 20/сутки subject-only; IP-порог ограничивает rotation
гостевых identity до нормативного значения. 9 targeted tests (включая
seeded-bucket 429 в обе стороны и IP-лимиты); полный suite
**1147 tests: 1134 passed, 13 skipped, exit 0** на свежей БД; ruff/format/
mypy clean. Модели: реализация — `deepseek-flash[1m]`, review —
`security-auditor` (`deepseek-v4-pro`, text-only).
Остатки: authenticated users освобождены от `sessions_ip` (pre-existing;
решение владельца или challenge); heartbeat bucket привязан к URL session_id
и позволяет mint новые бакеты невалидными id; reports остаются fail-open при
отказе throttle-Redis; у throttle cache нет socket timeouts; challenge
Приложения E не реализован (owner O4); DRF list-счётчики неатомарны.
Следующие задачи — `ARCADE-AUTH-THROTTLE-001` (атомарные login/2FA/reset,
fail-closed) и `ARCADE-REGISTRATION-LIMITS-001` (device 3/сутки + IP
30/сутки).

## 0.37. Result verification bypass — 2026-11-24

`ARCADE-RESULT-VERIFICATION-001` (`1fc0e97`) — **COMPLETED /
SECURITY-AUDITOR ACCEPT**: при непустом `verification.profile` результат без
`eventLog` получает `missing_event_log`, без непустого `seed` — `missing_seed`;
оба варианта quarantined, `LeaderboardEntry` не создаётся. Пустой manifest-
profile больше не маскирует game-level profile. Валидные `eventLog`+`seed`
по-прежнему получают heuristic-validated; игры без профиля сохраняют
client-reported политику; `leaderboard_only_verified` не изменён.
25 targeted result tests (missing log, missing/blank seed, valid path);
полный suite **1144 tests: 1131 passed, 13 skipped, exit 0** на свежей БД;
ruff/format/mypy clean. Модели: реализация — `deepseek-flash[1m]`,
независимый review — `security-auditor` (`deepseek-v4-pro`, text-only).
Остатки: heuristic baseline допускает пустой `events` при совпадающем seed;
live staging NOT TESTED.

Примечание о тестовой БД: первый прогон с `--reuse-db` дал 20 падений
catalog/home/profile из-за отсутствующих i18n seed-строк — transaction-тесты
делают flush, а `tests/conftest.py` восстанавливает только миграции
0002/0003. На свежей БД полный suite зелёный; это дефект тестовой
инфраструктуры, не продуктового кода. Отдельная задача — расширить reseed
на все i18n seed-миграции.

## 1. Текущий статус

**Проект находится в состоянии каркаса, не MVP.** Этап 0 формально **не
закрыт**; этап 1 **не завершён**. `BA-STAGE-1.1` — ограниченный срез этапа 1,
**NOT_ACCEPTED**. `BA-FIX-001` остаётся открытой, `BA-FIX-003` принят с
некритичными замечаниями.

Принятие **Documentation Block 1** (BA-DOC-001 + FIX-01/02/03) не означает
принятия технического этапа 0, этапа 1 или `BA-STAGE-1.1`. App F в целом не
готов к продуктовой приёмке: реализованы серверные срезы и runtime A+B
(**IMPLEMENTED / TECHNICAL REVIEW**); серверный session/ticket срез
**APPF-SESSION-001** **ACCEPTED** владельцем 2026-11-20; `BA-APPF-002`
**запущена частично** (DB-001/004/005/006/007 реализованы, DB-002/003/008 —
в App F-срезах), контракты закрыты внутренне в `ADR-APPF-001`.

Технические пакеты **BA-I18N-002** и **BA-STAGE-1.2-E2E** выполнены и не
требуют решения владельца: языковой реестр переживает отказ Redis,
`language_url` не отдаёт 500 при недоступном реестре, широкие
`except Exception` в i18n-middleware/root убраны; browser/E2E проверяет
шесть языков, root redirect, 404, переключатель, 360px и healthz.
R-006/R-007 закрыты regression-тестами; R-003/R-004/R-005 остаются.
BA-STAGE-1.2-E2E зафиксирован как **IMPLEMENTED / AWAITING INDEPENDENT
REVIEW**, а не как приёмка.

**BA-STAGE-2.1** (регистрация, вход и профиль по §2.10) реализован в dev:
модели/миграция аккаунтов, регистрация, вход/выход, подтверждение email,
нейтральное восстановление пароля, смена пароля с инвалидацией сессий,
профиль/настройки, экспорт JSON, запрос удаления с окном 7 дней и Celery-
анонимизация, Argon2id, HIBP-hook и rate limits. Пакет имеет статус
**PARTIAL**, а не Done: отсутствуют утверждённые юридические тексты/версии,
история игр и личные рекорды (модели GameResult/leaderboards ещё не
реализованы; есть только GameSession из APPF-SESSION-001), обработка bounce и полный cleanup игровых данных; анонимная
идентичность подготовлена сервисом, но не подключена к запросам, требующим
субъекта. 2FA персонала в этот пакет не входила.

**BA-STAGE-2.2** (2FA персонала) реализован в dev как **PARTIAL**:
TOTP-секрет, обязательный enrollment для staff, двухшаговый вход,
recovery-коды (10, hash, single-use), защита от replay, отключение через
password+TOTP, инвалидация прочих сессий, уведомление на verified email и
middleware, не пропускающий staff-сессию без подтверждённой 2FA. Owner
recovery и `LoginEvent` добавлены в 2.4; остаются роли/CRM step-up,
уведомления о смене ролей и browser E2E staff-сценариев.

**BA-STAGE-2.3** (browser E2E аккаунтов) — **IMPLEMENTED / AWAITING
INDEPENDENT REVIEW**: 2 E2E-сценария (регистрация → профиль → export →
logout/login → смена пароля → login с новым паролем → deletion request/
cancel; отказ формы без согласия) прошли на dev-стеке. Полный E2E-набор —
13 passed (11 shell + 2 account). Это не приёмка §2.10/2FA: legal texts,
game history/records, bounce/provider и роли/CRM step-up остаются.

**BA-STAGE-2.4** (2FA completion) — **PARTIAL**: добавлены офлайн-код
владельца (только superuser, одноразовый, после использования требует
повторного enrollment), `LoginEvent` без plaintext login/IP, regeneration
recovery-кодов через password+TOTP, события enable/disable/recovery.
Остаются роли и CRM step-up (CRM — stub), уведомления о смене ролей и
шифрование TOTP-секрета; retention закрыт в 2.5.

**BA-STAGE-2.5** (retention cleanup) — **PARTIAL**: Celery Beat
`accounts.cleanup_expired_account_records` удаляет истёкшие
`AnonymousIdentity`/`AccountToken`, `LoginEvent` старше 365 дней и
`NicknameReservation` с истёкшим сроком; reservation теперь использует
`NICKNAME_RESERVATION_DAYS=730`. Не покрыты `SecurityEvent` (App F),
`GameStorage`/`GameSession`, mail-логи, бэкапы и согласия — их модели/
владельцы сроков ещё не реализованы.

**BA-QUALITY-001** (coverage) — добавлен `make coverage`, конфигурация
`coverage.run/report` с порогом 70 % и `fail_under=70`; фактический общий
coverage — **81.65 %** (2594 statements, 476 missed) при 177 passed,
2 skipped. Низкие модули: `hibp.py` 39 %, `health.py` 59 %, `ba_i18n.py`
63 %, `coverage.py` 36 %, `theme/views.py` 40 %, `storage.py` 0 %;
порог по совокупности выполнен, но это не независимая проверка и не
закрывает пробелы по отдельным модулям.

**BA-CATALOG-001** (публичный каталог) — **PARTIAL**: список только
`published`, фильтры по основному жанру/мобильной поддержке/длительности,
поиск по локализованным названию/описанию (минимум 2 символа), сортировка
new/old, локализованный detail с fallback `en`, genre page и HTMX partial.
Не реализованы: дополнительные жанры и теги (в моделях нет M2M), FTS/
`pg_trgm`-ранжирование, рейтинг/популярность/число голосов (нет моделей
ratings/leaderboards), бейдж покрытия локализации, play-кнопка (App F).
5 integration tests.

**BA-CATALOG-002** (жанры/теги) — **IMPLEMENTED / AWAITING INDEPENDENT
REVIEW**: добавлены additive-модели `GameGenre`/`GameTag` (M2M через
таблицы), фильтры по дополнительному жанру и тегам, tag options в форме,
миграция `catalog.0003` применена; 6 integration tests. FTS/`pg_trgm`,
ratings/popularity и play остаются вне пакета.

**BA-CATALOG-003** (FTS/`pg_trgm`) — **PARTIAL**: поиск использует
`SearchVector`/`SearchQuery` с конфигурацией языка (или `simple`),
`TrigramSimilarity` и прежний `icontains` fallback; 7 integration tests.
Вектор вычисляется в запросе, `GameTranslation.search_vector` не
заполняется, отдельного GIN-индекса для выражения нет, `unaccent` в
запросе не применяется — производительность/ранжирование не нормативные.

**BA-CATALOG-004** (persisted vector) — **PARTIAL**: `GameTranslation`
обновляет `search_vector` через post_save (simple, weights A/B/C);
добавлена data-migration `catalog.0004` для backfill существующих строк;
поиск использует stored vector + GIN, query-time FTS/trigram остаётся
fallback. Не реализованы `unaccent`, `SearchRank`-ранжирование, обновление
при bulk/import и проверка плана запроса на объёме.

**BA-CATALOG-005** (unaccent/ranking/bulk) — **IMPLEMENTED / AWAITING
INDEPENDENT REVIEW**: `unaccent()` применяется в persisted vector и
запросе; `SearchRank` задаёт порядок при поиске; Celery Beat
`catalog.refresh_catalog_search_vectors` пересчитывает vector после
bulk/import; backfill-миграция `catalog.0005`; 8 integration tests. План
запроса на объёме и ratings/popularity/play остаются.

## 1.1. AI infrastructure — BA-AUTONOMY-003

**BA-AUTONOMY-003** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**.
Основная сессия остаётся Flash; Pro (`architect`, `code-reviewer`,
`security-auditor`) работает в text-only режиме: Flash передаёт бриф,
Pro возвращает план/вердикт без tool-вызовов. Причина — реальный Pro
вызов маршрутизируется, но tool-использование ненадёжно (`leading-only`).
`ANTHROPIC_DEFAULT_OPUS_MODEL` изменён на `deepseek-v4-pro` (backup
`~/.bashrc`); Sonnet/Haiku/subagent default — Flash. Добавлены
`ba-plan`, `bash_guard.py`, guard для `ai-dev`, `NOW.md`; исправлены
указатели `docs/spec` → `technical_specification/`. Текущий полный suite —
185 passed, 2 skipped, coverage 82,34 %; реестровые 81,65 %/177 —
исторический срез BA-QUALITY-001. Детали —
`docs/foundation/BA-AUTONOMY-003_REPORT.md`.

## 1.2. App F: серверный session/ticket срез — APPF-SESSION-001

**APPF-SESSION-001** — **ACCEPTED владельцем 2026-11-20** (OD-STATUS-007);
независимый text-only review `code-reviewer` и `security-auditor`
(deepseek-v4-pro) — **accept**; evidence —
`docs/audits/APPF-SESSION-001_REVIEW_EVIDENCE.md`.

Реализованы `GameSession`, одноразовый launch ticket, активация и heartbeat
по §2.12.1–2.12.4: `POST /api/v1/sessions` (201
`{session_id, ticket, expires_at}`), `/activate` (200 `{context}`),
`/heartbeat` (204). CSRF обязателен и для анонимных; throttle scopes
`sessions`/`heartbeat` с ключом по живой guest-identity (IP — fallback);
лимит «≤3 активных на (субъект, игра)» под advisory-lock и при создании, и
при активации. Subject хранится как `(subject_type, subject_id)` без FK —
временное техническое решение до DB-001. 24 integration tests (включая
3 конкурентных сценария); полный suite — 209 passed, 2 skipped. Детали —
`docs/foundation/APPF-SESSION-001_REPORT.md`.

Найден и закрыт скрытый дефект: свежая БД не мигрировала
(`catalog.0001` citext без зависимости от `core.0001_extensions`); добавлена
только graph-зависимость, schema не менялась. Это осознанное исключение из
правила «применённые миграции не редактировать».

## 1.3. App F: throttle hardening — APPF-SESSION-002

**APPF-SESSION-002** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**;
блокеры review сняты. Лимиты приведены к Приложению E: создание сессий
30/час субъект + 600/час IP (/64), heartbeat 3/мин на сессию, structured 429,
отдельный `redis-throttle` (noeviction), `ClientIPMiddleware` для реального
IP из nginx. 37 session tests; отчёт —
`docs/foundation/APPF-SESSION-002_REPORT.md`.

## 1.4. App F: результат и рекорды — APPF-RESULT-001

**APPF-RESULT-001** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**;
`POST /api/v1/sessions/{id}/result` с `Idempotency-Key`, `GameResult` +
`LeaderboardEntry`, DB-001/002/003 (CHECK субъекта, триггеры консистентности),
гость 403 без записи, 100-параллельный тест. 19 tests; отчёт —
`docs/foundation/APPF-RESULT-001_REPORT.md`.

## 1.5. App F: публичный leaderboard — APPF-LEADERBOARD-001

**APPF-LEADERBOARD-001** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**;
`GET /api/v1/games/{id}/leaderboard?limit=10|100` и `/me/best`, порядок
direction → achieved_at → user_id, строка `me`, только published-игры,
read-throttle 120/min. Review accept; 7 tests; отчёт —
`docs/foundation/APPF-LEADERBOARD-001_REPORT.md`.

## 1.6. App F: хранилище игры — APPF-STORAGE-001

**APPF-STORAGE-001** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**;
`GET/PUT /api/v1/games/{id}/storage`, 64 КиБ, revision/If-Match, TTL гостя
90 дней, активная сессия обязательна, DB-008 trigger `pg_column_size`.
12 tests (включая гонку create); review — accept; отчёт —
`docs/foundation/APPF-STORAGE-001_REPORT.md`.

## 1.7. App F: игровое время — APPF-PLAYTIME-001

**APPF-PLAYTIME-001** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**;
`UserGamePlaytime`, зачёт приращения credited_ms только для `mode=user`
(гости/preview/autotest исключены), удаление при анонимизации; review
accept; 40 session tests; отчёт —
`docs/foundation/APPF-PLAYTIME-001_REPORT.md`.

## 1.8. App F: оценки игр — APPF-RATINGS-001

**APPF-RATINGS-001** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**;
оценки 1–5 после порога playtime, возраст 1 ч, 1/24 ч и 5/30 дней,
20/сутки, транзакционный агрегат под advisory-lock, публичный summary;
review accept; 10 tests; антифрод §2.9.6 (IP/журнал) — owner-gap; отчёт —
`docs/foundation/APPF-RATINGS-001_REPORT.md`.

## 1.9. App F: популярность и close — APPF-POPULARITY-001

**APPF-POPULARITY-001** — **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**;
`GamePlayCredit`/`GameDailyStats`, зачёт при завершении сессии (≥15 с,
mode user/guest, окно 30 мин), `POST /sessions/{id}/close`; review accept;
8 tests; R-032 (guest identity inflation) — owner-gap; отчёт —
`docs/foundation/APPF-POPULARITY-001_REPORT.md`.

## 1.10. ZIP pipeline: безопасный preflight — BA-ZIP-PREFLIGHT-001

**BA-ZIP-PREFLIGHT-001** — **TECHNICALLY ACCEPTED** (agent, OD-TECH-001);
продуктовая приёмка — владелец.
Metadata-only проверка игрового ZIP без распаковки и исполнения:
`apps/pipeline/validation/codes.py` (стабильные коды/severity/лимиты) и
`structure.py` (`preflight_zip`). Проверяются лимиты (25/100/20 МБ,
2000 файлов, 100:1), абсолютные пути/`..`/backslash, NFKC, symlink/
спецфайлы/шифрование, подмена размеров local vs central, дубликаты и
регистро-коллизии, Windows-reserved, allowlist расширений и служебные
файлы; возвращаются SHA-256 и структурированные diagnostics для CRM.
16 unit tests; full suite — 297 passed, 2 skipped; ruff/mypy зелёные;
code-reviewer — accept; security-auditor — **accept** после устранения
M-1/M-2 (остаток O-1…O-5/m-4…m-7 — R-034). Срез не зависит от
BA-SDK-1.1/BA-ENV-1.1/BA-GAME-2.2; изолированная распаковка —
следующий пакет BA-ZIP-EXTRACT-001. R-033 фиксирует границу metadata-only.
Отчёт — `docs/foundation/BA-ZIP-PREFLIGHT-001_REPORT.md`.

## 1.11. ZIP pipeline: безопасная распаковка — BA-ZIP-EXTRACT-001

**BA-ZIP-EXTRACT-001** — **TECHNICALLY ACCEPTED** (agent, OD-TECH-001);
продуктовая приёмка — владелец.
`apps/pipeline/services/unpack.py`: повторный preflight, потоковая
распаковка чанками 64 КиБ, независимый счётчик фактических байт, лимиты
20 МБ/файл и 100 МБ/итог, CRC, канонические пути, запрет file-vs-dir и
prefix-конфликтов, `O_EXCL|O_NOFOLLOW`, атомарный rename, очистка staging.
11 unit tests; full suite — 308 passed, 2 skipped; ruff/mypy зелёные.
CPU/RAM/time/disk/network-изоляция worker — отдельный срез
BA-ZIP-WORKER-001; сервис даёт byte caps и cooperative deadline.
Отчёт — `docs/foundation/BA-ZIP-EXTRACT-001_REPORT.md`.

## 1.12. ZIP pipeline: изолированный extraction worker — BA-ZIP-WORKER-001

**BA-ZIP-WORKER-001** — **TECHNICALLY ACCEPTED** (agent, OD-TECH-001);
продуктовая приёмка — владелец.
Отдельный Compose-сервис `zip-worker` (prefork, очередь `zip`): сеть
`zipnet` только с `redis-broker`; `read_only` rootfs, `cap_drop: ALL`,
`no-new-privileges`, pids 64, mem 512m, cpus 1.0, tmpfs `/tmp` 64m;
`zip_uploads` ro / `zip_artifacts` rw; source через
`O_NOFOLLOW|O_NONBLOCK` + `fstat` + `/proc/self/fd`; per-job flock;
statvfs reserve; ATTEMPTS/quarantine; `cancel_check`; JSON-аудит; cleanup.
22 новых теста; full suite — 330 passed, 2 skipped; ruff/mypy зелёные;
code/security review — **accept**; остатки R-033/R-035/R-036/R-037.
Отчёт — `docs/foundation/BA-ZIP-WORKER-001_REPORT.md`.

## 1.13. BA Dev Control — Telegram-пульт автономной разработки

**BA-DEVCONTROL-001** — **TECHNICALLY ACCEPTED** (agent, 2026-11-21);
live setup — токен владельца и opt-in `--enable-autonomous`. Sandbox
test runner реализован; автономный `/continue` по умолчанию выключен.
Отдельный stdlib-сервис `devcontrol/` (не Django): long polling, owner-only
авторизация, `/status` `/report` `/progress` `/next` `/tasks` `/continue`
`/pause` `/resume` `/stop` `/logs` `/ask`, inline-кнопки. Управляет одной
фоновой сессией через поддерживаемые `claude --bg` / `agents --json` /
`logs` / `stop`; state/events/inbox в `~/.local/state/ba-devcontrol` (0700,
0600, atomic, flock); токен — `creds/telegram.env` (0600, вне Git).
Узкий permissions + `denyInsteadOfPrompting`, без bypass/auto; hooks
Stop/PermissionRequest/SessionEnd. 31 tests; full 360/3 skipped; live probe
`--bg` + Stop hook. Нужны токен владельца и live Telegram-проверка; первый
автономный запуск может требовать одобрения permission-конфигурации.
Отчёт — `docs/foundation/BA-DEVCONTROL-001_REPORT.md`.

## 1.14. ZIP hardening — BA-ZIP-HARDENING-001 (R-035)

**BA-ZIP-HARDENING-001** — **TECHNICALLY ACCEPTED** (agent, 2026-11-21);
code/security review — **ACCEPT**. Закрывает
остаток R-035: method allowlist (stored/deflate), fsync каждого файла и
staging/destination каталогов перед atomic rename, fsync COMPLETED/ATTEMPTS
и audit, раздельные коды read (`X_ARCHIVE_BAD`) / write (`X_IO`). 4 новых
теста; full suite — 369 passed, 3 skipped; benchmark 2000 files — 7.7 с.
Остаток: directory fsync best-effort. Отчёт —
`docs/foundation/BA-ZIP-HARDENING-001_REPORT.md`.

## 1.15. Качество поиска и покрытие — BA-QUALITY-002

**BA-QUALITY-002** — **TECHNICALLY ACCEPTED** (agent, 2026-11-21);
code/security review — **ACCEPT**. Dev-only benchmark
`catalog_benchmark` подтвердил существующий GIN на persisted
`search_vector` (10k: Bitmap Index Scan ~2.4 мс для FTS). Кандидатные
trigram/unaccent GIN не выбраны/невозможны (`unaccent` STABLE), новый
индекс не добавлен. Full OR остаётся Seq Scan (~150 мс на 10k) — residual.
Покрытие: **90.88 %, ни одного модуля <70 %**; 397 passed, 3 skipped.
Отчёт — `docs/foundation/BA-QUALITY-002_REPORT.md`.

## 1.16. R-036 Phase 1 — delivery observability (non-behavioral)

**R-036 Phase 1** — **TECHNICALLY ACCEPTED** (agent, 2026-11-21);
code-reviewer/security-auditor — **ACCEPT**. Добавлены структурированные
события `celery.task.received/failure/retry` и worker
shutdown/process_shutdown; только безопасные поля (task id/name, queue,
redelivered, retries, exception type, worker/pid/exitcode), без args/
kwargs/результата/текста исключения. R-036-контракт зафиксирован в
docstrings и 5 contract tests. Живая проверка worker выявила и исправила
`Consumer.name`-объект и потерю handler после `dictConfig` (fd-2 JSON
handler). Full — **402 passed, 3 skipped**; ruff/format/mypy clean.
Поведение доставки (`acks_late`, `reject_on_worker_lost`,
`acks_on_failure_or_timeout`, `visibility_timeout`) не изменялось.
Phase 2 — **AWAITING OWNER DECISION**; отчёт —
`docs/foundation/R-036_PHASE1_REPORT.md`.

## 1.17. App F / DB-001 — tombstone-анонимизация сессий при удалении

**BA-APPF-002 / DB-001** (approved OD-DB-001; owner chose tombstone) —
**TECHNICALLY ACCEPTED** (agent, 2026-11-21); first review found finished-
session UUID + race; re-review after fix — **ACCEPT**. `GameSession` получает
`SUBJECT_DELETED`; migration `gameplay.0011`; `anonymize_user` блокирует все
сессии пользователя, ставит `subject_type=deleted` + случайный per-session
UUID, created/active закрывает и очищает ticket/binding; finished/expired
состояния сохраняются. Full — **403 passed, 3 skipped**; ruff/format/mypy
clean; migration applied/check clean. Остаток — retention APPF-OD-030.
Отчёт — `docs/foundation/BA-APPF-002_DB001_SESSION_CLEANUP_REPORT.md`.

## 1.18. App F / DB-006 — immutable GameVersion

**BA-APPF-002 / DB-006** (approved OD-DB-006) — **TECHNICALLY ACCEPTED**
(agent; code/security review — **ACCEPT**). `GameVersion` content/hash/version
защищены model `save()` guard и PostgreSQL trigger; `created_by`/
`manual_review_by` только unchanged/→NULL, поэтому `ON DELETE SET NULL` не
ломает каталог. Migrations `catalog.0006`/`0007`; 16 tests; full
**419 passed, 3 skipped**; ruff/format/mypy clean; migration checks clean.
Остатки: 0006/0007 intermediate, strict `manual_review_at`,
`GameVersion.game` CASCADE/DB-004 вне scope. Отчёт —
`docs/foundation/BA-APPF-002_DB006_REPORT.md`.

## 1.19. App F / DB-005 + DB-007 — public name и mode↔subject

**BA-APPF-002 / DB-005** — `GameTranslation.name` ограничен 60 символами
(migration `catalog.0008`); длинное manifest name — будущий импортёр.
**DB-007** — `GameSession` CHECK `ck_gameplay_session_mode_subject`:
user→user, guest→anon, preview→user/anon, autotest→user; `deleted` tombstone
разрешён для любого mode. Migration `gameplay.0012` (финальная, сразу с
deleted exception). 14 targeted tests; full **433 passed, 3 skipped**;
ruff/format/mypy clean; migration checks clean. Существующие
агрегаты уже исключают preview/autotest (`is_test`, popularity только
user/guest, playtime только user). Остатки: tombstone-сессии в старых
popularity-кредитах и возможная смена mode через UPDATE — отдельные
DB-001/mode-immutability срезы; DB-005 precheck не усекает данные. Отчёт —
`docs/foundation/BA-APPF-002_DB005_DB007_REPORT.md`.

## 1.20. App F / DB-004 + DB-001/DB-007 residuals

**DB-004** — `Game.technical_id`/`host_label` immutable после первой
публикации; DELETE `Game` запрещён trigger. Model `save()` + migrations
`catalog.0009`/`0010` (case-sensitive identity guard); DB-008 storage trigger
verified direct test. **DB-001 residual** — при удалении аккаунта
удаляются `GamePlayCredit` пользователя; `GameDailyStats` остаётся
историческим агрегатом. **DB-007 residual** — `GameSession.mode` immutable:
model guard + migration `gameplay.0013`; DB-001 tombstone не меняет mode.
Full **441 passed, 3 skipped**; ruff/format/mypy clean; migration checks
clean. Отчёт — `docs/foundation/BA-APPF-002_DB004_RESIDUALS_REPORT.md`.

## 1.21. App F runtime, SDK и player — срез A+B

**IMPLEMENTED / TECHNICAL REVIEW** (контракт BA-SDK-1.1 v1.1.0 submitted,
не approved). Реализованы `sdk/1.1.0/ba-sdk.js`, host-протокол, player host,
`game_play` с серверным create+activate (ticket не рендерится), no-store,
точный runtime origin, full `runtime_hash`, CSRF relay, guest normalization.
`play.html` использует iframe sandbox; `game_detail` получил Play/Leaderboard links; добавлен heuristic verifier baseline (points/sec, idle gap, event schema, quarantine, heuristic trust).
Full **456 passed, 4 skipped**; JS `node --check` clean. Независимый review —
**INCOMPLETE** (E2E/probe passed; pin `BA_PORTAL_ORIGIN` добавлен, но diff-evidence/JSON-Schema и parentOrigin — residual). Отчёт — `docs/foundation/BA-APPF-002_RUNTIME_SDK_REPORT.md`.

## 2. Статусы работ

| Работа | Статус | Что означает |
|---|---|---|
| Documentation Block 1 (BA-DOC-001 + FIX-01/02/03) | **ACCEPTED** | Документация принята владельцем; техническая приёмка не следует |
| BA-FIX-003 | **ACCEPTED** с некритичными замечаниями | AUD3-001/AUD3-002 закрыты в BA-I18N-002; AUD3-003/005 остаются |
| BA-FIX-001 | **NOT_ACCEPTED** / открыта | Часть A-001/A-003 исправлена; формального закрытия владельцем нет |
| BA-FIX-002 | **PARTIAL** | Первоначальное исправление R-002; не является окончательным устранением |
| BA-I18N-002 | **COMPLETED**; не принят | R-006/R-007 закрыты; 147 tests; R-003/R-004/R-005 остаются |
| BA-STAGE-1.2-E2E | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW** | 11 browser/E2E passed на dev-стеке; CI/обычный suite по умолчанию skip; не приёмка |
| BA-STAGE-2.1 | **PARTIAL**; core §2.10 реализован, не принят | 17 account integration + 4 service tests; blockers: legal texts/versions, game history/records models, bounce, anonymous request wiring |
| BA-STAGE-2.2 | **PARTIAL**; TOTP 2FA персонала реализована, не принята | 9 2FA integration tests суммарно с 2.4; остаются roles/CRM step-up, encryption, E2E staff |
| BA-STAGE-2.3 | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW** | 2 account E2E + 11 shell E2E passed на dev-стеке; не приёмка |
| BA-STAGE-2.4 | **PARTIAL**; owner recovery, LoginEvent, regeneration реализованы | 9 2FA integration tests; roles/CRM step-up остаются |
| BA-STAGE-2.5 | **PARTIAL**; account retention cleanup реализован | 1 retention test; SecurityEvent/GameStorage/mail/backup/consent сроки не покрыты |
| BA-QUALITY-001 | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW** | `make coverage`; 81.65 % при пороге 70 %; низкие модули перечислены |
| BA-CATALOG-001 | **IMPLEMENTED / TECHNICAL REVIEW**; публичный list/detail/genre/filters/search/FTS/tags/ratings/popularity/pagination/SEO | Product acceptance pending; missing rating vote UI and TOP-100 leaderboard pagination; audit — `BA_PRODUCT_ROADMAP_AUDIT.md` |
| BA-CATALOG-002 | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW** | M2M `GameGenre`/`GameTag`, фильтры; 6 integration tests; без FTS/ratings/play |
| BA-CATALOG-003 | **PARTIAL**; FTS+trigram+language config | 7 tests; query-time vector |
| BA-CATALOG-004 | **PARTIAL**; persisted vector/GIN/backfill | 7 tests; unaccent/ranking/bulk добавлены в 005 |
| BA-CATALOG-005 | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW** | unaccent, SearchRank, bulk refresh; 8 tests; нет benchmark |
| BA-STAGE-1.1 | **NOT_ACCEPTED** | Ограниченный срез этапа 1; не самостоятельный нормативный этап |
| BA-FOUNDATION-001 | **COMPLETED**; не принят | Отчёт Partial/Blocked; независимая проверка выявила ограничения; этап 0 не закрыт |
| BA-FOUNDATION-002 | **PARTIAL — внутренние контракты приняты (ADR-APPF-001)** | SDK/ENV v1.1.0 внутренне приняты; design-схема/App J остаются; внешние оригиналы/публикация не требуются для внутренней разработки |
| Предыдущий аудит App F | **COMPLETED** | Отчёт существует; вывод: runtime App F отсутствует, проверены только схемы/валидатор |
| BA-APPF-001 | **COMPLETED**; не принят | Подготовлены 45 проектных решений; 29 Blocker, 17 вопросов владельцу |
| BA-APPF-002 | **PARTIAL / IN_PROGRESS** — DB-001/004/005/006/007 и runtime A+B реализованы; контракты закрыты внутренне (ADR-APPF-001); product acceptance открыта | Не приёмка App F |
| APPF-CONTRACT-CLOSURE-001 | **TECHNICALLY ACCEPTED (Architect/internal)** | ADR-APPF-001: BA-GAME A, BA-SDK/ENV, 64 КиБ/unknown/`sessionId`, DB-001…008, trust/EventLog/storage/leaderboard, retention, roles/2FA/step-up, email adapter, production requirements; внешние действия не выполнялись |
| BA-SDK-1.1 / BA-ENV-1.1 | **INTERNALLY ACCEPTED (Architect)** | v1.1.0 — внутренние контракты; `ba-sdk.js`/JSON Schema и production-конфигурация остаются реализацией/внешним deploy |
| BA-GAME-2.2 | **DECIDED (Architect): A** | A — canonical; B — историческое подмножество; ТЗ не изменялось |
| APPF-RETENTION | **DECIDED (technical/internal)** | Сроки Приложения D обязательны; `[PROP]`-сроки — временные внутренние значения; юридическая проверка ПДн/бэкапов остаётся |
| BA-DB-SCHEMA-002 | **PARTIAL — DB-001…008 закрыты на уровне моделей/миграций** | DB-002/003/008 реализованы в App F-срезах; DB-004/005/006/007 — в catalog/gameplay; документационная синхронизация `DB_SCHEMA.md` — остаток |
| BA-PROD-001 | **REQUIREMENTS RECORDED; external actions pending** | Production baseline в ADR D13; домены/TLS/S3/CDN/Sentry/deploy/credentials — внешние действия владельца |
| BA-AUTONOMY-003 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | Pro text-only plan done; guards; NOW; docs pointers; 185 tests; security review **accept**; owner acceptance pending |
| APPF-SESSION-001 | **ACCEPTED** (владелец, 2026-11-20) | GameSession/ticket/activate/heartbeat §2.12.1–2.12.4; 24 tests (3 конкурентных); полный suite 209; code/security review **accept**; evidence в AUDIT_REGISTER |
| APPF-SESSION-002 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | Throttle Прил. E: subject 30/ч + IP 600/ч, heartbeat 3/мин, redis-throttle, реальный IP; блокеры review сняты |
| APPF-RESULT-001 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | Result API + GameResult + LeaderboardEntry; DB-001/002/003; 19 tests; review |
| APPF-LEADERBOARD-001 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | Публичный leaderboard + me/best; 7 tests; review accept |
| APPF-STORAGE-001 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | Storage 64 КиБ/revision/TTL; 12 tests; review accept |
| APPF-PLAYTIME-001 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | UserGamePlaytime mode=user; 40 session tests; review accept |
| APPF-RATINGS-001 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | Оценки/порог/лимиты/агрегат; 10 tests; review accept; антифрод owner-gap |
| APPF-POPULARITY-001 | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** | Play credit/daily stats/close; 8 tests; review accept; R-032 owner-gap |
| BA-ZIP-PREFLIGHT-001 | **TECHNICALLY ACCEPTED** (agent); product — owner | Metadata-only ZIP preflight; 16 tests; full 297/2 skipped; review accept; R-033 extraction sandbox — следующий пакет |
| BA-ZIP-EXTRACT-001 | **TECHNICALLY ACCEPTED** (agent); product — owner | Streaming safe extraction; 11 tests; full 308/2 skipped; security review accept; worker isolation — BA-ZIP-WORKER-001 |
| BA-ZIP-WORKER-001 | **TECHNICALLY ACCEPTED** (agent); product — owner | Отдельный `zip-worker` (`zipnet`, prefork, read_only, limits, cancel, audit); 22 new tests; full 330/2 skipped; code/security review accept; R-033/R-035/R-036/R-037 |
| BA-ZIP-HARDENING-001 (R-035) | **TECHNICALLY ACCEPTED** (agent); product — owner | fsync files/dirs, stored/deflate local+central, read/write codes; 54 ZIP tests; full 369/3; 2000 files 7.7s; review accept |
| BA-QUALITY-002 | **TECHNICALLY ACCEPTED** (agent); product — owner | GIN search_vector подтверждён; trigram/unaccent не обоснован; coverage 90.88 %; 397/3; review accept |
| R-036 Phase 1 | **TECHNICALLY ACCEPTED** (agent); Phase 2 — owner | Delivery observability/docstrings/contract tests; 402/3; code/security review accept; delivery behavior unchanged; Phase 2 awaiting owner |
| BA-APPF-002 / DB-001 | **TECHNICALLY ACCEPTED** (agent) | Tombstone all user sessions on deletion; open aborted + ticket/binding cleared; finished/expired history kept; 403/3; review accept; migration 0011 |
| BA-APPF-002 / DB-006 | **TECHNICALLY ACCEPTED** (agent) | GameVersion content immutable via model guard + DB trigger; audit FKs only →NULL; 419/3; code/security review accept; migrations 0006/0007 |
| BA-APPF-002 / DB-005/007 | **TECHNICALLY ACCEPTED** (agent) | Public name 60; mode↔subject CHECK incl. deleted tombstone; 433/3; migrations 0008/0012 |
| BA-APPF-002 / DB-004 + residuals | **TECHNICALLY ACCEPTED** (agent) | Game identity/delete guard; GamePlayCredit cleanup; mode immutable; 441/3; migrations 0009/0010/0013 |
| BA-APPF-002 / runtime A+B | **IMPLEMENTED / TECHNICAL REVIEW** | SDK, host protocol, player host, play view, leaderboard page, heuristic verifier; 456/4; runtime E2E 2 passed; JS host tests 4 passed; review incomplete |
| BA-DEVCONTROL-001 | **TECHNICALLY ACCEPTED** (agent); live setup — token/opt-in | Мониторинг/отчёты/задачи/ask/hooks; sandbox test runner; 31 tests; full 360/3; code/security review accept; Telegram API blocked — нужен proxy/VPN + токен |
| BA-DOC-002 | **COMPLETED**; не принят | Актуализация шести реестров; ожидает проверки владельцем |

Статусы `COMPLETED`, `ACCEPTED`, `PARTIAL` и `NOT_ACCEPTED` не
взаимозаменяемы: завершение работы, техническая готовность и приёмка — разные
события.

## 3. Что фактически готово

- core: UUIDv7/citext, middleware/CSP, JSON-логи, healthz/readyz, storage.
- accounts: `User` + Argon2id, `UserProfile`, `EmailAddress`,
  `NicknameHistory`/`NicknameReservation`, `AccountToken`,
  `AnonymousIdentity`, `UserLegalAcceptance`; регистрация/вход/выход,
  email verification, password reset, профиль, смена пароля, экспорт,
  deletion request/cancel, Celery-анонимизация; BA-STAGE-2.1 — **PARTIAL**.
- 2FA персонала: TOTP, обязательный enrollment, recovery-коды, replay-
  protection, disable через password+TOTP, staff-middleware, owner offline
  code, `LoginEvent` и regeneration; BA-STAGE-2.2/2.4 — **PARTIAL** из-за
  отсутствующих ролей/CRM step-up.
- Retention: Celery cleanup для гостей, токенов, `LoginEvent` и nickname-
  резервов; BA-STAGE-2.5 — **PARTIAL** (глобальные сроки §2.22 не все).
- Coverage: `make coverage`, порог 70 %, фактически 81.65 %; CI-команда
  `pytest --cov=apps` читает конфигурацию; BA-QUALITY-001 — implemented.
- Catalog: published-only list, primary genre/mobile/duration filters,
  localized search (min 2), new/old sort, detail fallback `en`, genre page
  и HTMX partial; BA-CATALOG-001 — **PARTIAL**. Дополнительные жанры и
  теги (M2M), фильтры — BA-CATALOG-002; FTS+trigram — BA-CATALOG-003;
  persisted `search_vector`/GIN — BA-CATALOG-004; `unaccent`/ranking/bulk —
  BA-CATALOG-005.
- ZIP preflight: metadata-only структура/пути/типы/лимиты/коллизии/
  расширения, SHA-256, diagnostics; без распаковки; BA-ZIP-PREFLIGHT-001 —
  **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**. Safe extraction —
  BA-ZIP-EXTRACT-001; изолированный `zip-worker` — BA-ZIP-WORKER-001;
  обе работы ожидают приёмки владельцем.
- Browser E2E: регистрация/вход/смена пароля/deletion window; полный набор
  13 E2E passed; BA-STAGE-2.3 — **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**.
- Публичная i18n-оболочка и языковая маршрутизация BA-STAGE-1.1
  реализованы, но этап не принят.
- catalog: модели/миграции; публичные detail/play/leaderboard — JSON-заглушки.
- i18n: шесть языков, словари, middleware, тесты; BA-I18N-002 добавил
  устойчивый языковой реестр и regression-тесты R-006/R-007; R-002 имеет
  ограниченную доказательную базу, R-003/R-004/R-005 остаются.
- theme: токены → CSS; CRM: backup/restore-check; dev-lite и staging nginx.
- BA-FOUNDATION-002: DRAFT SDK/ENV, message schemas, semantic validator,
  SQL/ERD design, App J mapping; это **не** работающая App F.

## 4. Что не готово

- Skeleton, не функциональность: пустые `apps/analytics`, `apps/content`,
  `apps/moderation` и часть пустых service/template/API-файлов в других
  приложениях — заготовки структуры, а не реализованные модули. Не считать
  их наличие признаком готовности; удалять/заполнять — только по решению
  задачи, не выдавать пустые файлы за stub-реализацию.
- App F runtime: серверные срезы session/ticket, result, leaderboard,
  storage, playtime, ratings и popularity реализованы (частично принят
  только SESSION-001); `sdk/1.1.0/ba-sdk.js`,
  `static/src/js/host_protocol.js` и `static/src/js/player.js` реализованы
  как runtime A+B, но остаются **IMPLEMENTED / TECHNICAL REVIEW**, не
  продуктовая приёмка.
- BA-SDK-1.1/BA-ENV-1.1 v1.1.0 **внутренне приняты Architect** (ADR-APPF-001);
  внешние оригиналы/публикация не требуются для внутренней разработки, но
  JSON Schema/`ba-sdk.js`-актуализация, production-конфигурация и внешние
  действия остаются.
- App F client/runtime: runtime A+B реализует postMessage, origin/source,
  sessionId/requestId, SDK injection и play view, но остаётся
  **IMPLEMENTED / TECHNICAL REVIEW**. Полный EventLog/verifier/replay и
  сквозная продуктовая приёмка не завершены; наличие серверных API само по
  себе не является сквозной системой.
- ZIP pipeline: preflight и потоковая safe-extraction реализованы; OS-level
  sandbox worker, manifest/catalog/locales, SDK injection, runtime bundle и
  публикация — не реализованы.
- Аккаунты §2.10: утверждённые тексты/версии Terms и Privacy, страницы
  `/legal/terms/` и `/legal/privacy/`; история игр, личные рекорды и места;
  обработка bounce/недоставляемых адресов; сквозная проверка удаления
  аккаунта для `GameResult`/`LeaderboardEntry`/`GameRatingVote`/
  `GameStorage`/`UserGamePlaytime` (модели реализованы в App F-срезах);
  подключение `AnonymousIdentity` к первому
  запросу, требующему субъекта; 2FA персонала: офлайн-код восстановления
  владельца, отдельный журнал входов/SecurityEvent, уведомления о смене
  ролей и CRM step-up.
- Каталог: рейтинг/популярность/голоса, бейдж покрытия, публичный play
  runtime, benchmark/план запроса на объёме. Persisted vector/GIN,
  unaccent/ranking/bulk и M2M жанров/тегов есть.
- `/api/v1/` реализован для sessions/activate/heartbeat/result,
  leaderboard/me-best, storage, ratings и close; reports, locales и
  остальные endpoints отсутствуют. Полноценные CRM/2FA/роли, модерация,
  аналитика, ZIP pipeline (кроме preflight), production compose/Nginx/
  monitoring/WAL/PITR/S3 не готовы.
- SQL design частично реализован в Django-моделях/миграциях App F-срезов;
  DB-001/002/003/008 закрыты в коде, DB-004/005 и сквозная схема — до
  импорта/CRM (см. BA-APPF-001).

## 5. Блокирующие вопросы

После `ADR-APPF-001` внутренние контрактные блокеры сняты. Остались только
внешние и product-acceptance пункты; сводка — `OWNER_DECISIONS.md` D.1.

**Внутренние (решены Architect, ADR-APPF-001):**

1. BA-SDK-1.1/BA-ENV-1.1 v1.1.0 внутренне приняты; `sessionId`/64 КиБ/
   unknown-поля/EventLog/trust/storage/leaderboard закрыты.
2. BA-GAME-2.2: canonical = A; B — историческое подмножество.
3. DB-001…DB-008 закрыты; реализованные constraints не переписываются.
4. Retention: сроки Приложения D обязательны; `[PROP]`-сроки — временные
   внутренние значения до юридической проверки.
5. Роли §2.16, staff TOTP 2FA, recovery, step-up, журнал/уведомления.
6. Email: единый адаптер поверх Django SMTP; dev/staging Mailpit.
7. Production requirements зафиксированы письменно (ADR D13).

**Новые внутренние решения, требующие владельца (2026-11-24):**

- `ARCADE-SCHEDULED-PUBLISH-001` — разрешить минимальную миграцию схемы
  (запись target version для отложенной публикации) либо отклонить задачу.
- `ARCADE-RETENTION-HARDENING-001` — разрешить миграцию индексов под
  retention purge; без неё остаются full-table scans на больших объёмах.
- `ARCADE-RUNTIME-BUILD-SCHEMAS-001` — разрешить изменение Dockerfile
  assets stage (COPY `scripts/`/`schemas/`, python3) либо оставить parity
  test/`check:schemas` как достаточный guard.
- R-054 — решить `expires_at` vs `expiresAt` и нужен ли legacy alias
  `session_id` для внешних клиентов.
- R-055 — подтвердить DRAFT-схемы после tightening (limit enum, maxLength)
  как финальный публичный контракт.
- `ARCADE-ACCOUNTS-E2E-002` / `ARCADE-CRM-E2E-001` — подготовить live
  dev DB/browser stack для E2E либо принять эти сценарии как NOT TESTED.
- R-036 Phase 2 (Celery ack/idempotency/visibility) — решение владельца.

**Внешние (не решены и не выполнялись):**

8. Legal texts/versions Terms/Privacy, DSA/EN 301 549, GDPR-основания и
   согласия — владелец/юрист.
9. Email/S3/CDN/Sentry/платные провайдеры, домены/DNS/TLS, hosting,
   credentials и production deploy — владелец/провайдер.
10. Реальный игровой ZIP, лицензии и приёмка полного пути — игровая
    команда/владелец.
11. Продуктовая приёмка срезов App F/Browser Arcade — владелец.
12. Формальное закрытие этапов 0/1/3 — не решено; внутренняя приёмка
    контрактов его не заменяет.

## 6. Решения, необходимые от владельца

**Делегировано и закрыто Architect (ADR-APPF-001):** BA-SDK-1.1,
BA-ENV-1.1, BA-GAME-2.2, DB-001…DB-008, App F trust/EventLog/storage/
leaderboard, retention, роли/2FA/step-up, email adapter, production
requirements. Эти пункты не требуют отдельного ответа владельца для
внутренней разработки; владелец может пересмотреть их через новый ADR.

**Требует внешнего действия/решения владельца:**

1. Утвердить юридические тексты Terms/Privacy/cookies и их версии для
   `TERMS_VERSION`/`PRIVACY_VERSION`; решить публикацию `/legal/*`, DSA/
   EN 301 549 и GDPR-основания.
2. Выбрать и подключить транзакционного email-провайдера (ЕС), настроить
   SPF/DKIM/DMARC и bounce-webhooks.
3. Определить production-домены/TLS, хостинг, S3/CDN, Sentry, monitoring,
   backup и WAL/PITR; выдать credentials и окно deploy.
4. Принять реальный игровой ZIP и лицензии/права; провести приёмку полного
   пути ZIP→CRM→игра→рекорд→обновление.
5. Провести продуктовую приёмку App F и Browser Arcade.
6. Решить судьбу остаточных R-003/R-004/R-005; AUD3-001/AUD3-002 и
   R-006/R-007 закрыты технически в BA-I18N-002.
7. Принять решения 2026-11-24 из §5: scheduled-publish schema, retention
   indexes, Docker assets stage, R-054 expiresAt/alias, R-055 DRAFT schemas,
   live E2E environment, R-036 Phase 2.
7. Определить, когда формально закрывать этап 0/этап 1.
8. Принять или вернуть BA-DOC-002 и обновлённые реестры.
9. Решить, где хранится канонический экземпляр ТЗ в Git.

## 7. Следующий согласованный шаг

**Не начинать этап 1 целиком и не запускать BA-APPF-002.** BA-STAGE-2.1,
2.2, 2.4 и 2.5 доведены до **PARTIAL**; приёмка §2.10/2FA требует решений
владельца по legal texts и email provider (§6.9–6.10), процесса офлайн-
восстановления (§6.11), а также моделей gameplay/leaderboards для истории и
cleanup. Следующий незаблокированный пакет — `BA-QUALITY-002`
(поисковый benchmark/EXPLAIN на объёме, GIN для unaccent-выражения,
подъём покрытия `hibp/health/storage/theme`); он не требует App F.
Рейтинги/популярность/play и CRM-роли/step-up остаются заблокированы
App F и решениями владельца.
Параллельно владелец проверяет `docs/foundation/BA-APPF-001_DESIGN_DECISIONS.md`
и DRAFT-контракты, принимает решения по §6; только затем — отдельное задание
на SQL-исправления/App F. До этого App F не считать готовым к реализации или
приёмке.

**Сверка 2026-11-22:** этот раздел — историческая запись нормативного плана,
а не текущая карта. Код Browser Arcade/App F уже содержит server slices,
runtime A+B, каталог, SEO/i18n, аккаунты, ZIP preflight/extract/worker и CRM
dashboard. Внутренние контракты закрыты в `ADR-APPF-001`; внешние
юридические/платные/инфраструктурные действия и product acceptance остаются
открытыми. Актуальная дорожная карта и три категории —
`docs/foundation/BA_PRODUCT_ROADMAP_AUDIT.md`.

## 8. Ссылки

- [TASK_HISTORY](../tasks/TASK_HISTORY.md)
- [ADR-APPF-001](../decisions/ADR-APPF-001.md)
- [OWNER_DECISIONS](../decisions/OWNER_DECISIONS.md)
- [AUDIT_REGISTER](../audits/AUDIT_REGISTER.md)
- [RISK_REGISTER](../risks/RISK_REGISTER.md)
- [CONTEXT_RECOVERY](../handoff/CONTEXT_RECOVERY.md)
- BA-FOUNDATION-001: `BA-FOUNDATION-001_REPORT.md` (корень; запрошенный
  `docs/foundation/BA-FOUNDATION-001_REPORT.md` отсутствует).
- BA-FOUNDATION-002: `docs/foundation/BA-FOUNDATION-002_REPORT.md`
  (запрошенный `reports/...` заблокирован guard-хуком).
- App F audit: `docs/foundation/BA-AUDIT-APP-F-REPORT.md`.
- App F prep: `docs/foundation/BA-APPF-001_DESIGN_DECISIONS.md`.
- BA-STAGE-2.1 report: `docs/foundation/BA-STAGE-2.1_REPORT.md`.
- BA-STAGE-2.2 report: `docs/foundation/BA-STAGE-2.2_REPORT.md`.
- BA-STAGE-2.4 report: `docs/foundation/BA-STAGE-2.4_REPORT.md`.
- BA-STAGE-2.5 report: `docs/foundation/BA-STAGE-2.5_REPORT.md`.
- BA-QUALITY-001 report: `docs/foundation/BA-QUALITY-001_REPORT.md`.
- BA-CATALOG-001 report: `docs/foundation/BA-CATALOG-001_REPORT.md`.
- BA-CATALOG-002 report: `docs/foundation/BA-CATALOG-002_REPORT.md`.
- BA-CATALOG-003 report: `docs/foundation/BA-CATALOG-003_REPORT.md`.
- BA-CATALOG-004 report: `docs/foundation/BA-CATALOG-004_REPORT.md`.
- BA-CATALOG-005 report: `docs/foundation/BA-CATALOG-005_REPORT.md`.
- Нормативные ТЗ: `technical_specification/ts_site.txt`,
  `technical_specification/ts_game.txt`.

## 9. Git-снимок APPF-SESSION-001

```text
Branch: main
HEAD: f43ab9d (docs: sync App F git snapshot)
Origin: git@github.com:ElkinVA/breaktime-arcade.git (private, SSH)
App F server slices: 10907fd, 57fda8e, 3214abf, f319e18, 9b704d5
APPF-SESSION-001: product c935237, records 16946f6
Checkpoint: 214af0d, tag checkpoint-2026-11-20-pre-autonomy
Tag: ba-autonomy-003 (предыдущий пакет)
ai-dev HEAD: d09a3f1344bf8d45cc019893213e504174c50b6f
ai-dev tag: ai-dev-autonomy-003
Status: clean
Remote: отсутствует
```

## 10. Ограничения доказательной базы

- Отчёт агента, независимый аудит и приёмка владельцем — разные источники.
- Отдельные первичные отчёты BA-FIX-001/002/003 и BA-AUDIT-002/003 в файлах
  не найдены; сведения в реестрах не выдаются за полный лог.
- BA-FOUNDATION-001: отчёт есть в корне; ограничения независимой проверки
  зафиксированы по постановке BA-DOC-002, отдельный файл независимой
  проверки не найден.
- `reports/BA_AUDIT_20261118_162920.zip` — generated-отчёт, в котором
  BA-FIX-001 обозначен как настройка AI-среды; это не отчёт о i18n-фиксах и
  не доказательство приёмки.
- Тесты BA-FIX-003 в документационных задачах не перезапускались; их
  результаты остаются заявленными исполнителем.
- Этап 0 не закрыт; App F реализован частично (серверные срезы + runtime
  A+B в technical review); BA-APPF-002 запущена частично (DB-001/004/005/
  006/007 реализованы, DB-002/003/008 — в App F-срезах); контракты закрыты
  внутренне в ADR-APPF-001, product acceptance остаётся.
- BA-STAGE-2.1: результаты тестов/lint/mypy/check и HTTP-проверок
  зафиксированы в `docs/foundation/BA-STAGE-2.1_REPORT.md`; это self-check
  исполнителя, не независимый аудит и не приёмка §2.10.
- BA-STAGE-2.2/2.4: 9 2FA integration tests; full suite — 177 passed,
  2 skipped (оба E2E-модуля skip без BA_E2E); отчёты —
  `docs/foundation/BA-STAGE-2.2_REPORT.md` и
  `docs/foundation/BA-STAGE-2.4_REPORT.md`.
- BA-STAGE-2.5: 1 retention test; отчёт —
  `docs/foundation/BA-STAGE-2.5_REPORT.md`.
- BA-QUALITY-001: `make coverage` — 81.65 % при пороге 70 %; отчёт —
  `docs/foundation/BA-QUALITY-001_REPORT.md`.
- BA-CATALOG-001…005: 8 integration tests; full suite — 185 passed,
  2 skipped; отчёты — `docs/foundation/BA-CATALOG-001_REPORT.md` …
  `BA-CATALOG-005_REPORT.md`.


## 1.23. AI Control Plane — bounded hardening package

Five large tasks accepted by independent Pro review: isolated worktree
lifecycle/recovery, hard task/wall/token/API budgets, env/worktree isolation,
Telegram notifier and VPS transfer package. Final gate **720 passed,
11 skipped**; ruff/format/mypy clean. Technical debt: R-040 (no OS sandbox),
live Telegram/VPS start not exercised, worktree QA uses sandbox/targeted checks.
No game/App F features changed. Evidence — `docs/foundation/AI_AUTONOMY_EVIDENCE.md`.


## 1.24. Browser Arcade product cycle after AI HQ commissioning

Two real catalog/rating UI tasks were completed through the autonomous cycle:
`ARCADE-RATING-DETAIL-001` (`63b6137`) and `ARCADE-RATING-LIST-001`
(`3c58dcb`). Auto-next worked: the second was claimed and completed after the
first without an owner command. Full gate **776 passed, 11 skipped**.
AI HQ VPS installation and live Telegram delivery remain owner/network
blockers; see `docs/foundation/AI_HQ_COMMISSIONING_REPORT.md`.


`ARCADE-POPULARITY-001` (`f211161`) completed the next product cycle:
30-day popularity indicator/cache and `sort=popular`. Review accepted with a
minor product-behavior divergence from §2.8 (secondary sort key) recorded for
product follow-up. Full gate **776 passed, 11 skipped**.


Catalog follow-ups: `ARCADE-CATALOG-SORTS-001` (`3f5b16a`) and
`ARCADE-POPULARITY-ORDER-001` (`670923f`) completed and accepted.
`ARCADE-I18N-UI-001` hit the old token budget once and is being resumed under
the new policy: token/cost are accounting metrics, not stop conditions.
Full gate **776 passed, 11 skipped**.


`ARCADE-SEO-SITEMAP-001` (`64f1fd9`) added per-language sitemap index and
robots.txt for the public portal. The product queue continues with CRM
dashboard, catalog pagination, leaderboard attempts, SEO meta and empty-search
tasks. Full gate **776 passed, 11 skipped**.


`ARCADE-CATALOG-PAGINATION-001` (`824eb28`) completed catalog pagination with
canonical/noindex and HTMX fragment support. `ARCADE-CRM-DASHBOARD-001`
(`4242a98`) then replaced the CRM stub with real operational counters. Product
queue continues with leaderboard attempts, SEO meta and empty-search. Full gate
**776 passed, 11 skipped**.

## 1.25. Browser Arcade / App F — сверка с ТЗ (2026-11-22)

После завершения текущей продуктовой очереди проведена read-only сверка с
BA-PLAT-4.2/BA-GAME-2.2. Фактический код опережает историческую запись §7,
но нормативные контракты и product acceptance не закрыты. Работы разделены
на A (можно реализовывать), B (внешние юридические/инфраструктурные действия)
и C (реализовано, нужна продуктовая приёмка). Актуальная карта —
`docs/foundation/BA_PRODUCT_ROADMAP_AUDIT.md`. STOP установлен; новых задач
автоматически не запускается. Свежий quality gate: **792 passed, 11 skipped**.

## 1.26. Contract/ADR closure — ARCADE-P0-CONTRACT-CLOSURE-001

`ADR-APPF-001` (`docs/decisions/ADR-APPF-001.md`) фиксирует внутренние
технические решения Architect по делегированию `OD-AUTONOMY-006`:

- canonical BA-GAME-2.2 = **A** (B — историческое подмножество; ТЗ не
  переписывалось);
- BA-SDK-1.1/BA-ENV-1.1 v1.1.0 — **внутренне принятые контракты**; 64 КиБ,
  strict unknown-поля, `sessionId`/`session_id`, EventLog, trust,
  storage/If-Match, leaderboard/`myBest`;
- DB-001…DB-008 закрыты; реализованные constraints не переписываются;
- retention: сроки Приложения D обязательны, `[PROP]`-сроки — временные
  внутренние значения до юридической проверки;
- роли §2.16, staff TOTP 2FA, recovery, step-up, журнал/уведомления;
- email — единый адаптер поверх Django SMTP; production-провайдер не
  подключён;
- production requirements зафиксированы письменно; deploy, домены/TLS,
  S3/CDN/Sentry, paid services и реальный игровой ZIP **не выполнялись**.

Это **не** продуктовая приёмка App F и не закрытие этапов 0/1. Внешние
юридические, платные и инфраструктурные действия остаются за владельцем и
явно отделены в `OWNER_DECISIONS.md` (раздел D.1) и `NOW.md`.

Проверки: `ruff check`/`ruff format --check`/`mypy` — clean; sandbox
integration suite — passed; `test_contract_schemas` — 10 passed. Полная
pytest-коллекция в sandbox ограничена pre-existing copy allowlist
(`scripts/`, `sdk/`, `docs/` не копируются), поэтому часть тестов падает
только на отсутствующих файлах; это ограничение sandbox, не регрессия
документационной задачи.

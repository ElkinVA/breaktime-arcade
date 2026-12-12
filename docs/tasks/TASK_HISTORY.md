# TASK_HISTORY — Breaktime Arcade

**Дата актуализации:** 2026-12-12 (legal closeout and owner input register;
earlier: minimum legal draft pages, immutable candidate retention, owner launch
decisions, snapshot taxonomy protection, production runtime gate,
published-game draft isolation review fixes; Live Room throttling residuals and
WSL autonomy-unit diagnosis; CRM/accounts browser E2E, player start-error i18n,
email reset race, trusted sandbox).
Хронология подтверждённых работ и аудитов. Запись не является приёмкой.
Точные даты ранних работ в постоянных файлах не зафиксированы; ниже указано
«дата не зафиксирована», а не выдуманная дата. Статусы: `COMPLETED`,
`ACCEPTED`, `PARTIAL`, `BLOCKED`, `REJECTED`, `NOT_STARTED`, `SUPERSEDED`,
`NOT_ACCEPTED`.

## 1. Записи работ

### BA-OFFSITE-BACKUP-PR13-REVIEW-FIX-001 — PR13 review closeout

- **ID:** `BA-OFFSITE-BACKUP-PR13-REVIEW-FIX-001`.
- **Статус:** **IMPLEMENTED — EXACT-SHA CI PENDING; PR #13 Draft/Open; OWNER
  ACCEPTANCE PENDING; NOT PRODUCTION READY** (2026-12-12).
- **Основание:** branch `security/BA-OFFSITE-BACKUP-REWORK-001`, prior head
  `a930fbeb1700d45d1fee611c9e03f89670de7f26`, PR #13 base
  `635a355d977d633b1973a3ff8bdd6bf3609f178b`.
- **Результат:** decimal 5 GB single-PUT ceiling (`5 000 000 000` bytes) with
  startup/preflight validation; ordinary restore rejects service
  `ba_restore_check` DB while `run_restore_check()` remains allowed; S3
  `StreamingBody` closed on success/failure without masking primary error;
  restore runbook corrected for retained target, `--drop-target`, partial DB
  cleanup and remote drill evidence; build-only settings profile for
  collectstatic; quality CI installs PG18 client/GnuPG.
- **Проверки:** backup-focused **121 passed**, MinIO **3 passed**, production
  runtime **93 passed / 10 skipped**, full suite **1915 passed / 39 skipped /
  0 failed / exit 0**, coverage **87.89%**, Ruff/format/mypy/check/
  makemigrations clean, Compose and shell syntax valid.
- **CI:** prior run `48978375371` failed image/e2e/quality; logs required
  authentication, reproducible local causes fixed; final exact-SHA run pending.
- **Остаток:** final CI, provider/bucket/credentials/object lock/restore drill,
  multipart >5 GB, owner acceptance.
- **Модели:** implementation — `deepseek-flash[1m]`; review **accept** (code + security; no blockers/majors; minors addressed).

### BA-OFFSITE-BACKUP-REWORK-001 — encrypted off-site backup and restore

- **ID:** `BA-OFFSITE-BACKUP-REWORK-001`.
- **Статус:** **IMPLEMENTED — TECHNICAL VERIFICATION COMPLETE; SECOND-ROUND
  REVIEW ACCEPT (CODE + SECURITY); OWNER ACCEPTANCE PENDING; NOT PRODUCTION
  READY** (2026-12-12).
- **Основание:** base `635a355d977d633b1973a3ff8bdd6bf3609f178b`, branch
  `security/BA-OFFSITE-BACKUP-REWORK-001`; code `e05a11d5027aa3d0569e990ffd7936c91aa2c1bc`; PR #12 not modified.
- **Результат:** BAENC v1 + GnuPG AES-256/MDC, passphrase custody, S3
  conditional create/unique key/bounded timeout+retry, native checksum or
  read-back (composite checksum handled), single-PUT fail-closed cap,
  atomic local finalize, layered readiness, stale `RUNNING` handling,
  retention minimum/active-restore protection, full remote restore into an
  isolated DB, production fail-closed settings/preflight, docs/env updates.
- **Проверки:** backup **121 passed**, MinIO S3 **3 passed**, production
  runtime **93 passed / 10 skipped**, full suite **1915 passed / 39
  skipped / 0 failed / exit 0**; Ruff/format/mypy/check/makemigrations clean; coverage **87.89%** (threshold 70%);
  Compose/shell syntax valid; staging 11 healthy and backups unchanged.
- **Review:** first-round code/security review found real issues (restore
  completeness gate, production zip-worker role, restore cadence, stale
  restore retention); fixes implemented and second-round review ACCEPT (code + security; M1 documented, M2 fixed).
  Python 3.14 PEP 758 makes `except A, B:` valid; the earlier candidate
  syntax-error finding was false.
- **Остаток:** owner provider/bucket/credentials/object lock/restore drill;
  no multipart >5 GB (5 000 000 000 bytes); no GitHub CI/Draft PR; no production deployment.
- **Модели:** implementation — `deepseek-flash[1m]`; independent review —
  `code-reviewer` and `security-auditor` (Pro, text-only).

### BA-PRODUCTION-GATES-READINESS-001 — production gates readiness

- **ID:** `BA-PRODUCTION-GATES-READINESS-001`.
- **Статус:** **PARTIALLY COMPLETED — TECHNICAL GATES HARDENED; DRAFT PR/CI
  PENDING; NOT PRODUCTION READY** (2026-12-12).
- **Основание:** start `8f1d7aa6e197ca59b79e31056087bcb32e02069f`, branch
  `security/BA-PRODUCTION-GATES-READINESS-001`.
- **Результат:** browser publish evidence bound to exact runtime hash,
  required checks, nested provenance and freshness; runtime gate host binding
  and raw-path fail-closed hardening; capability redaction in browser error
  evidence; production preflight browser flags; `npm ci` + lockfile; production
  readiness/build/off-site docs.
- **Проверки:** targeted **230 collected / 220 passed / 10 skipped / 0
  failed** (134 s); Ruff/format/mypy/check/makemigrations clean; npm ci/asset
  build via temporary mirror; staging backup restore into temp DB; staging
  performance 771 gate calls for 771 requests.
- **Review:** code **ACCEPT** (after fixes, residual minors); security
  **ACCEPT** (after fixes, residual minors); no owner acceptance.
- **Commit:** `b08b3f56bf85f4de245c16063d34fbfe77f244d6`.
- **Отчёт:** final report in `/opt/ba-reports/BA-PRODUCTION-GATES-READINESS-001_FINAL_REPORT.md`.

### ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001 — SEO index policy

- **ID:** `ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001`.
- **Статус:** **IMPLEMENTED — OWNER-APPROVED INDEX/NOINDEX POLICY;
  CODE/SECURITY REVIEWS ACCEPT; CI GREEN; OWNER ACCEPTANCE
  PENDING; NOT PRODUCTION READY** (2026-12-05).
- **Основание:** start `bfc026f5be1922b90eb57292352f0bb55f07aac7`, PR #11
  Draft/open; OD-SEO-001/OD-LANG-001.
- **Результат:** clean home/catalog, published game detail, genre with
  published games и published ContentPage с реальным ready-переводом
  indexable; поиск/фильтры/sort/query, empty genres, deep pages, play shell,
  account/auth — noindex. Canonical/hreflang и sitemap используют approved
  ready locale registry (active EN + `ui_ready_at`); неготовые локали
  canonicalize to EN и не попадают в sitemap. Empty genres, hidden/draft/
  archived/unpublished games и untranslated/empty ContentPages исключены.
  Robots больше не блокирует account/play, чтобы был читаем X-Robots-Tag;
  CRM restrictions сохранены. No migration.
- **Проверки:** focused **58 passed**; broader **191 passed**; account/core/
  legal **64 passed**; full fresh-DB **1777/1755/22/0** (CI quality `47506017229`);
  browser E2E passed; CI `47506017229` all five jobs success; Ruff/format/mypy/makemigrations clean.
- **Review:** code **ACCEPT**; security **ACCEPT**.
- **Commit:** implementation `5207dbbcdc040b86ad1db83f5ab955e077abe228`;
  docs/final SHA — в итоговом handoff.
- **Отчёт:** `docs/foundation/ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001_REPORT.md`.
- **Границы:** no content/translation readiness changes, no new migration,
  no private/CRM/candidate opening, no ranking/submission/legal changes,
  no merge/deploy/main/PR #6/#9/#10.

### ARCADE-PB-HIDDEN-VISIBILITY-001 — owner-private hidden PB

- **ID:** `ARCADE-PB-HIDDEN-VISIBILITY-001`.
- **Статус:** **IMPLEMENTED — OWNER-PRIVATE HIDDEN RESULT; CODE/SECURITY
  REVIEWS ACCEPT; GITHUB ACTIONS GREEN; OWNER ACCEPTANCE PENDING; NOT
  PRODUCTION READY** (2026-12-05).
- **Основание:** start `ed083abad013969f7e0c70c49de17d64a83b5915`, PR #11
  Draft/open on base `infra/ARCADE-PRODUCTION-RUNTIME-001`; OD-PB-001.
- **Результат:** `personal_game_records()` показывает владельцу скрытый
  `LeaderboardEntry` и лучший скрытый `GameResult` за текущую эпоху для
  published-игры; EN/RU marker, публичного rank нет. Публичные
  PB/leaderboard/`me/best` сохраняют `is_public=True`; public+hidden
  coexistence не заменяет public PB; stale/unpublished/quarantine/test
  исключены; playtime независим; профиль `Cache-Control: private, no-store`.
  Data-only `i18n.0022`; schema change нет. Production hide writer пока
  отсутствует.
- **Проверки:** targeted profile **14 passed**; leaderboard/results **43
  passed**; full fresh-DB **1768 collected/1747 passed/21 skipped/0
  failed/errors** (CI quality `47496357268`); browser E2E passed; Ruff/mypy
  clean.
- **Review:** code **ACCEPT**; security **ACCEPT**; delta reviews **ACCEPT**.
- **Commit:** implementation `7e61f6dfc8ae37d2eaa473e867a30a4c54d50734`;
  docs/final SHA — в итоговом handoff.
- **Отчёт:** `docs/foundation/ARCADE-PB-HIDDEN-VISIBILITY-001_REPORT.md`.
- **Границы:** no public rank/API exposure; no production hide writer;
  no changes to scoring/anti-cheat/submission/Live Room/legal; no
  merge/deploy/main/PR #6/#9/#10.

### ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001 — legal closeout

- **ID:** `ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001`.
- **Статус:** **IMPLEMENTED — OWNER/LEGAL INPUTS NOT PROVIDED; LOCAL AND
  GITHUB ACTIONS GREEN; NOT PRODUCTION READY** (2026-12-04).
- **Основание:** start `601662e9f9711f20ba50cf719a620a9a6b99ccf7`, PR #11
  Draft/open on base `infra/ARCADE-PRODUCTION-RUNTIME-001`.
- **Результат:** cookie inventory сверен с кодом: `django_language`
  устанавливается только `game_play()` как session cookie (max_age=None),
  Path=/, Secure on HTTPS, SameSite=Lax; legal pages/URL switcher его не
  ставят. Privacy row исправлен, E2E проверяет фактические cookies/Set-Cookie.
  Создан `docs/decisions/LEGAL_AND_INFRA_OWNER_INPUTS.md` со всеми A–F
  полями `NOT PROVIDED`; R-094/R-095 остаются OPEN; production gate и
  historical evidence сохранены.
- **Проверки:** targeted legal/retention **69 passed**; legal browser E2E
  **7 passed** including actual cookie inventory; full fresh-DB **1739
  passed/21 skipped/0 failed/exit 0**; Ruff/mypy/check clean; JS 47/47;
  CI runs `47375676794` on `b13e39b`, `47378902530` on `a592229`,
  `47383578633` on `136ee17` and `47386124716` on `46b766e` — all five jobs
  success. Commits after `b13e39b` are docs-only; the full suite was not
  re-run and 1739/21/0 belongs only to the `b13e39b` tested tree.
- **Commit:** implementation `191bc6b75514526f04f94a2feb3d77ef21c20ee1`;
  docs `b13e39b`; final docs-only `a592229`; metadata reconciliation
  `136ee17` with CI `47383578633`; final metadata baseline `46b766e` with CI
  `47386124716`.
- **Отчёт:**
  `docs/foundation/ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001_REPORT.md`.
- **Границы:** no legal approval, no merge/deploy, no main/PR #6/#9/#10,
  no changes to `anonymize_user()`/`UserLegalAcceptance` retention.

### ARCADE-LEGAL-MINIMUM-PAGES-001 — minimum legal pages (drafts)

- **ID:** `ARCADE-LEGAL-MINIMUM-PAGES-001`.
- **Статус:** **IMPLEMENTED — DRAFT TEXTS AND OWNER/LEGAL APPROVAL PENDING;
  LOCAL AND GITHUB ACTIONS VERIFICATION GREEN; NOT PRODUCTION READY**
  (2026-12-04).
- **Основание:** task on PR #11; exact start
  `cce1c5263d962dfc9187d984374d98277edfa822`; owner decision
  `OD-LEGAL-001` (combined Terms & Game Rules, separate Privacy Notice with
  cookies, no separate Cookie Policy).
- **Результат:** EN draft legal routes, legacy localization redirects,
  registration/footer links, mandatory consent, exact version persistence,
  draft banner, noindex/sitemap exclusion for drafts, production
  `check`/WSGI/ASGI fail-closed gate, and immutable exact-7-day candidate
  retention. Owner/legal identity, contact, jurisdiction, effective date,
  processors, game rights, moderation/acceptance retention and RU completeness
  remain explicit placeholders.
- **Проверки:** targeted legal/retention tests **69 passed**; legal browser
  E2E **5 passed**; production runtime gate E2E **1 passed**; Ruff/mypy/Django
  check clean; JS 47/47; production `check --deploy` with drafts fails
  `core.E001`/`E002`; WSGI/ASGI startup with drafts raises
  `ImproperlyConfigured`, approved versions succeed; full fresh-DB
  **1739 passed, 21 skipped, 0 failed/errors, exit 0** (1760 collected).
  CI run `47353801409` on final legal head `601662e` — all five jobs success;
  earlier runs `47348528816`/`47351144425` are historical. Code and security
  reviews **ACCEPT** after fixes. The closeout package corrects the
  `django_language` row to its actual game-play setter.
- **Commit:** implementation `15fd3224742aca2d96aa482768e81bb3bac03b35`;
  docs `7385d19`; final legal package head `601662e`.
- **Отчёт:** `docs/foundation/ARCADE-LEGAL-MINIMUM-PAGES-001_REPORT.md`.
- **Границы:** no legal approval, no Production Ready claim, no production
  deploy/merge/force-push; PR #11 remains Draft/open on its existing base;
  no ads/tracking, invented legal data or paid services.

### ARCADE-OWNER-DECISIONS-AND-CANDIDATE-RETENTION-001 — owner policy + retention

- **ID:** `ARCADE-OWNER-DECISIONS-AND-CANDIDATE-RETENTION-001`.
- **Статус:** **IMPLEMENTED — LOCAL TECHNICAL VERIFICATION COMPLETE AND
  GITHUB ACTIONS GREEN; INDEPENDENT CODE/SECURITY REVIEWS ACCEPT (delta);
  OWNER ACCEPTANCE PENDING; NOT PRODUCTION READY** (2026-12-04).
- **Основание:** owner decision message 2026-12-04; integration branch/PR #11,
  exact start `c9f1b6fc627f73b0977be8146fd63501f5fd7af5`.
- **Результат:** owner decisions A.17/F recorded (four-game launch target,
  EN/fallback language policy, current Live Room rates/5m/120s, Part B
  post-launch deferral, public-only PB and owner-private hidden result, SEO
  index/noindex, minimum legal pages, backup targets, infrastructure inputs).
  Terminal candidate retention changed to 7 days from explicit
  `terminal_at`; `expires_at` no longer shortens retention; missing timestamps
  are not deleted early; migration `pipeline.0005` adds the field and gives
  legacy terminal rows a conservative migration-time timestamp;
  private runtime/assets cleanup remains after commit; published/current/
  rollback/audit protection retained; GameImportDraft remains 7 days.
- **Проверки:** targeted candidate retention **17 passed**; retention/snapshot
  subset **25 passed**; pipeline/retention/snapshot/runtime/draft subset
  **95 passed**; full fresh-DB **1687 passed, 21 skipped, 0 failed/errors,
  exit 0**; production runtime module 86; Ruff 580; mypy 422; production
  check and migration plans clean. CI run `47325517533` on the docs tree
  `d57a2d2ccbd0e4cbf44c864308800569e0e7ef0d` and final CI run `47327529310`
  on final head `cce1c5263d962dfc9187d984374d98277edfa822` — each all five
  jobs success. The 1687/21/0 local count is not attributed to the docs-only
  SHA.
- **Commit:** implementation `645217cdb4420552b01ea921dc79c828a7c5a850`; docs
  `d57a2d2ccbd0e4cbf44c864308800569e0e7ef0d`; final head
  `cce1c5263d962dfc9187d984374d98277edfa822`.
- **Отчёт:**
  `docs/foundation/ARCADE-OWNER-DECISIONS-AND-CANDIDATE-RETENTION-001_REPORT.md`.
- **Независимая проверка:** code-reviewer initial reject based on a Python
  ≤3.13 interpretation of the repo's Python 3.14 PEP 758 syntax; delta
  **accept** after portability/M1 fixes. security-auditor initial reject,
  delta **accept** after M1/M2 fixes; documented file-cleanup residual M3.
- **Границы:** no Part B, no AI HQ, no production deploy/merge/force-push;
  PR #11 remains Draft/open on its existing base.

### ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001 — review fixes

- **ID:** `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001`.
- **Статус:** **IMPLEMENTED — INDEPENDENT CODE/SECURITY REVIEW ACCEPTED
  (technical); OWNER ACCEPTANCE PENDING; NOT PRODUCTION READY** (2026-12-03).
  Part A review fixes only; Part B not implemented.
- **Основание:** independent review findings for
  `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`; branch
  `feat/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`, existing Draft PR #10,
  exact base `957dd92608b2c0214ea91d4dae4ef4ce56191bea`, original HEAD
  `6ce830dca76df38f3556157e09a6b1c0684552e3`.
- **Результат:** full effective hash over all snapshot entities/effective
  tags/assets/overrides/decisions/active additional genres; asset SHA/size
  verification before materialization and fail-closed missing hash; recompute
  under row locks. Public runtime served only when the exact requested hash is
  the current published version (`auth_request` + internal Django gate); old
  runtime preserved for rollback; cleanup no longer treats any `GameVersion`
  as published proof. `GameVersionGenre` snapshot/materialization/rollback and
  catalog-filter tests. DB triggers reject `UPDATE` on all snapshot tables.
  Candidate retention disabled by default pending owner decision; if
  configured — terminal-only, audited, idempotent, safe; quota counts
  candidate roots. Capability tokens redacted from nginx/Gunicorn/Django
  access logs with request IDs preserved.
- **Границы:** no Part B, no merge/rebase/force-push/retarget, no PR #11, no
  `main` change, no production deploy. Production nginx template dependency is
  documented, not implemented.
- **Проверки:** targeted **184 passed, exit 0**; full fresh-DB **1591 passed,
  11 skipped, exit 0** (1602 collected); ruff check/format (576 files), mypy
  422, Django check, `makemigrations --check`, JS 47/47 и dev/e2e `nginx -t`
  passed locally; populated-DB upgrade rehearsal `UPGRADE_REHEARSAL_OK`;
  GitHub CI run **47103471099** on `f89e64c` — all five jobs **success**.
  A docs-only closeout commit follows; local and GitHub evidence remain
  separate.
- **Модели:** implementation/checks `deepseek-flash[1m]`; independent
  code review `deepseek-v4-pro` text-only **accept + delta accept**;
  independent security audit `deepseek-v4-pro` text-only initial **reject**
  (nginx-normalization gate bypass, portal capability logs) → **delta
  accept** after fixes; mixed-case minor fixed and tested. Owner acceptance
  pending; verdicts are technical, not owner acceptance.
- **Commit:** review-fix `9b302e70e638cafd4b3a02a91383ac6d3bf54ef6`;
  runtime-gate fix `f89e64cdd122092cd1b513f59c1ef9736180f311`; docs closeout
  follows.
- **Отчёт:**
  `docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001_REPORT.md`.

### ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001 — Part A implementation

- **ID:** `ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001`.
- **Статус:** **IMPLEMENTED — AWAITING INDEPENDENT REVIEW / OWNER
  ACCEPTANCE; NOT PRODUCTION READY** (2026-12-03). Part A only; Part B not
  implemented.
- **Основание:** owner approved all `PROP-LIFECYCLE-001…012` on 2026-12-03;
  exact base `957dd92608b2c0214ea91d4dae4ef4ce56191bea` (design branch/PR #9).
- **Результат:** version-scoped immutable snapshots
  (`GameVersionCatalog`, translations, genres, tags, assets);
  materialized active projection; `Game.current_version` sole pointer;
  private `GameVersionCandidate` with state/conflict/audit flow; private
  candidate runtime/assets and short-lived tickets; published/hidden/archived
  isolation; identity-only new-game import; explicit hidden/archived reveal;
  extended `publish_version()`/`rollback_version()`; legacy backfill and
  fail-closed legacy rollback; CRM diff/preview/cancel/publish surfaces;
  browser runner optional private `runtime_url`.
- **Границы:** no Part B (`GameScheduledPublication`, Beat, claim/lease/
  reaper/retry, schedule UI), no automatic `Game.publish_at`, no production
  deploy/merge, no unrelated features.
- **Проверки:** affected integration/unit selection **90 passed, exit 0**;
  full fresh-DB gate **1568 passed, 11 skipped, exit 0** (collected 1579);
  ruff/format, mypy 421, `makemigrations --check`, Django check, JS syntax and
  worktree dev nginx `nginx -t` passed. GitHub CI not available from this
  environment (no GitHub write credentials); no PASS claim for CI, browser
  E2E, staging or production deploy.
- **Модели:** implementation `deepseek-flash[1m]`; independent code review
  `deepseek-v4-pro` text-only **accept (technical)** after delta; independent
  security audit **accept (security delta)** after origin/private-mode/path
  token fixes; owner product/legal acceptance pending.
- **Commit:** code `95f7b43828d767b9bc8635090dc95264c9e5a674`; docs/report
  follow-up commit recorded in the handoff.
- **Отчёт:** `docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001_REPORT.md`.

### ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001 — design proposal

- **ID:** `ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001`.
- **Статус:** DESIGN PROPOSAL / AWAITING OWNER DECISIONS; docs-only; not
  implemented; not Production Ready.
- **Результат:** ADR для draft isolation опубликованных/hidden/archived игр
  (version-scoped immutable candidate snapshot + materialized active
  projection) и target-bound scheduled publish (`GameScheduledPublication`,
  Beat claim/cancel/retry, reuse `publish_version()`); exact base `e8c88dd`,
  branch `docs/ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001`.
- **Границы:** runtime code, models, migrations, Celery schedule, CRM,
  publishing/importer and production config unchanged;
  `V_PUBLISHED_UPDATE_BLOCKED` remains stopgap.
- **Owner:** proposals `PROP-LIFECYCLE-001…012` in `OWNER_DECISIONS.md` §E
  are **not approved**.
- **Проверки:** docs-only; no runtime test claim; independent architect/code/
  security reviews recorded in the report.
- **Модели:** design `deepseek-flash[1m]`; independent reviews
  `deepseek-v4-pro` text-only: architect **ACCEPT**, code **ACCEPT**, security
  **ACCEPT** after delta closure of all blocker/major findings; minors
  addressed or documented.
- **Commit:** docs-only branch commit recorded in the final handoff; no
  runtime code commit.

### ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001 (completed 2026-11-29)

- **ID:** `ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001`.
- **Результат:** real-view integration test полного CRM-пути: staff + реальный
  step-up (password/TOTP), ZIP upload → analysis/card/check → wizard publish
  v1 → public detail/play → game-card publish v2 → public detail/play →
  rollback v1 → public detail/play; затем post-publish upload отклонён
  `V_PUBLISHED_UPDATE_BLOCKED`, malformed ZIP — `V_ARCHIVE_BAD`. Без обхода
  permissions/CSRF/publication gates; canonical `LIVE_ROOM_GAMES` не
  мутируются. ZIP extraction — существующий inline test fixture.
- **Статус:** **COMPLETED (technical); reviewer + security ACCEPT (minor
  findings fixed); not owner-accepted.** Targeted module 13/13; full
  fresh-DB gate 1487 passed/21 skipped/exit 0 (1228.19 s); ruff/format 560,
  mypy 414, JS 47/47, makemigrations no changes. No browser E2E claim.
  Report: `docs/foundation/ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001_REPORT.md`.
  Next READY: `ARCADE-BACKUP-OFFSITE-001`.

### ARCADE-WEBSITE-COMPLETION-001 (strategic reorientation, 2026-11-29)

- **ID:** `ARCADE-WEBSITE-COMPLETION-001`.
- **Решение владельца:** сначала полностью завершить Breaktime Arcade как
  игровой сайт; AI Headquarters — только инструмент разработки, без
  масштабного развития до приёмки сайта.
- **Аудит:** master plan
  `docs/status/WEBSITE_COMPLETION_MASTER_PLAN.md`; проверены ТЗ, продукт,
  код, игры, тесты, live dev stack. Вердикт: существенный dev/demo-продукт,
  **не launch-complete**.
- **P0:** отсутствуют legal/static pages и consent (`/en/legal/terms/` 404);
  `compose.prod.yml`/`infra/nginx/prod.conf.j2` — 0 байт; backup/DR и
  monitoring не production-capable; реальный email provider отсутствует;
  published-game update заблокирован draft isolation, scheduled publish —
  мёртвый код; launch catalogue/rights и финальный current-HEAD/staging QA
  не закрыты.
- **Live-дефекты:** `web` 502 из-за mode 600 на
  `apps/gameplay/api/throttling.py` (восстановлен 644, `/en/` 200);
  worker был false-unhealthy из-за слишком короткого
  `celery inspect ping -t 5` (10 с succeeds; healthcheck исправлен на
  `-t 10`, 25 s timeout); `make up` запускает Beat (base `beat` + dev-lite
  `manual`), но свежесть schedule-файла и реальное выполнение 5-минутных
  задач ещё нужно проверить; `/readyz` degraded (`backup: stale`).
- **Статус:** plan recorded; timer paused; первый безопасный website task —
  `ARCADE-DEV-WORKER-HEALTH-001` в исходном scope, затем Beat verification.
  R-074/R-075 не закрываются; rates не меняются; AI HQ expansion
  приостановлен.
- **Выполнено после плана:** worker healthcheck исправлен (`-t 10`, 25 s
  timeout; 13 compose tests pass), `make up` запускает Beat, все три
  5-минутные задачи наблюдались, `rooms-expire` завершил 40 expired/54
  cleaned; backup task успешен, `/readyz` ready; source-permission guard
  добавлен; `missing`/stale backup теперь 503; публичный
  `/<lang>/pages/<slug>/` route/view/template и языковые записи sitemap для
  опубликованных переведённых ContentPage реализованы. Current-HEAD full
  fresh-DB gate: **1487 passed, 21 skipped, exit 0, 1228.19 s**; reuse-db
  false card failures — P2 test-infrastructure residual. Отчёт Beat:
  `docs/foundation/ARCADE-LIVE-BEAT-VERIFY-001_REPORT.md`.
- **Дальше:** только безопасные website tests/docs (CRM publish E2E,
  recovery/ratings E2E, current-HEAD gate) до ответов владельца по P0:
  legal texts, production topology, backup/DR/monitoring, email, draft
  isolation/scheduled publish, launch catalogue/rights, Live Room sign-off.

### ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001 (implemented 2026-11-29)

- **ID:** `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001`.
- **Результат:** в `tests/unit/test_throttle_failopen_counter.py` добавлены
  тесты с реальным `logging.Handler`, чей `emit` бросает исключение, и с
  реальным `logging.Formatter`, который бросает при форматировании (через
  handler, не глотающий ошибку). При принудительном `RedisError` исключение не
  выходит из `allow_request`: fail-open возвращает `True`, fail-closed —
  `False`, точный counter `(scope, exception class, fail_closed)` растёт на
  единицу, а bounded-событие содержит только
  `event`/`scope`/`error`/`fail_closed`/message без raw
  IP/user/session/guest/текста исключения. Control-тест доказывает, что
  реальный сбой sink действительно выходит из обычного logging dispatch;
  тест восстановления доказывает, что handlers, level, `propagate`, `disabled`
  и глобальный `logging.disable` восстанавливаются в `finally`. Существующие
  mocked-logger тесты не изменены. Production-код, rates, settings,
  permissions, CSRF, CSP, fail-open, schema и alerts не менялись.
- **Статус:** **IMPLEMENTED (technical candidate); trusted checks, QA,
  reviewer и security evidence — после handoff; not owner-accepted; R-075
  OPEN; no production/staging или external-alert claim.** Отчёт:
  `docs/foundation/ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001_REPORT.md`.

### ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001 (implemented 2026-11-29)

- **ID:** `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001`.
- **Результат:** новый integration-тест
  `tests/integration/test_live_rooms.py::test_room_command_subject_primary_http_429_and_retry_after`
  с реальным участником комнаты и реальным `RoomCommandView`. После
  разрешённой команды, создавшей реальный subject-ключ, бакет
  `rooms_command` заполняется до ставки из settings (120/min); следующая
  команда возвращает HTTP 429, `E_RATE_LIMIT` и `Retry-After`. Bounded
  `room.throttle.rejected` содержит только `scope=rooms_command`,
  `layer=subject`, `window`/`suppressed`, без `retry_after` и без raw
  IP/user/session/guest identity. Другой client IP также получает 429
  (subject primary); точный subject-denial counter = 2 (второй denial
  посчитан и подавлен окном лога); детерминированно, cache очищается в
  `finally`. `RoomLeaveView` использует те же subject/IP scopes; его IP-429
  уже покрыт отдельным тестом. Rates/settings/permissions/CSRF/CSP/fail-open/
  schema/alert не менялись.
- **Статус:** **IMPLEMENTED (technical candidate); trusted checks, QA,
  reviewer и security evidence — после handoff; not owner-accepted; R-074
  OPEN; no production/staging claim.** Отчёт:
  `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001_REPORT.md`.

### ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001 (completed via timer, 2026-11-29)

- **ID:** `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001`.
- **Результат:** детерминированный event-driven replay
  (`tests/unit/test_room_command_throttle_load_replay.py`) реальных
  `RoomSubjectRateThrottle` (`rooms_command`, 120/min) и
  `RoomCommandIpRateThrottle` (`rooms_command_ip`, 1200/min) для одной полной
  комнаты 12 игроков за одним IP; ставки читаются из settings, fake clock,
  без polling loop. Измерено: `round_phase_events` 61/61/0/0,
  `ip_boundary_events` 1200/1200/0/0, `subject_cap_envelope`
  1440 offered/1200 allowed/0 subject 429/**240 IP 429**. IP-бакет 1200/min
  срабатывает раньше 12 × 120/min subject caps при >100 командах/мин/игрока.
  Рекомендация (не применена): минимум 1440/min, предпочтительно 1800/min;
  лимиты, policy, permissions, CSRF, CSP и fail-open не менялись.
- **Статус:** **COMPLETED (technical, `fe50b6c`, timer-triggered); QA PASS;
  reviewer ACCEPT (no findings); security audit ACCEPT (4
  minor/informational); not owner-accepted; R-074 OPEN.** Trusted sandbox:
  full pytest exit 0, ruff/format 540 files, mypy 414 files, makemigrations
  No changes, JS 47/47. Logical 429 counts, not an HTTP/CGNAT load test;
  actual HTTP 429/`Retry-After` remains in existing integration tests.
  Отчёт: `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001_REPORT.md`.

### ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001 (completed via timer, 2026-11-29)

- **ID:** `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001`.
- **Результат:** rate-limited `logger.error` в
  `apps/gameplay/api/throttling.py` обёрнут в
  `contextlib.suppress(Exception)`, поэтому падение handler/formatter не
  выходит из `_record_throttle_failure` -> `allow_request` и не превращает
  отказ cache в 500. Точный counter и fail-open/fail-closed решения не
  изменены; логирование остаётся вне lock; `Exception`, не `BaseException`,
  сохраняет прерывания. Два теста с raising logger: fail-open True/delta 2,
  fail-closed False/delta 1, один bounded event, lock не удерживается,
  identity/exception text отсутствуют. Это follow-up security M1, не дубль
  hardening `b3b1e75`.
- **Статус:** **COMPLETED (technical, `f0589512`, timer-triggered); QA PASS;
  reviewer ACCEPT (1 minor); security audit ACCEPT (2 minor, 1 informational);
  not owner-accepted; R-075 OPEN.** Trusted sandbox: full pytest exit 0, ruff/format 540 files,
  mypy 414 files, makemigrations No changes, JS 47/47. Отчёт:
  `docs/foundation/ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001_REPORT.md`.

### ARCADE-THROTTLE-FAILOPEN-HARDENING-001 (completed via timer, 2026-11-29)

- **ID:** `ARCADE-THROTTLE-FAILOPEN-HARDENING-001`.
- **Результат:** 60s log rate-limit timestamp перенесён под counter lock;
  добавлены OSError и 32-thread concurrency tests; документирована convention
  `error` = exception class name. Full pytest/ruff/mypy/makemigrations/JS
  exit 0; QA pass; reviewer accept.
- **Статус:** **COMPLETED (technical, `b3b1e75`, timer-triggered); QA pass;
  reviewer accept; security audit ACCEPT (3 minor); not owner-accepted.** No
  external alert is claimed.

### ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001 (completed via timer, 2026-11-29)

- **ID:** `ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001`.
- **Результат:** exact process-local counter `(scope, layer)` плюс не более
  одного bounded `room.throttle.rejected` события на 60-секундное окно с
  `scope`/`layer`/`window`/`suppressed`; identity/секреты не пишутся;
  fail-open/лимиты/permissions не менялись. Full pytest/ruff/mypy/
  makemigrations/JS exit 0; QA pass; reviewer accept (3 minor).
- **Статус:** **COMPLETED (technical, `1faf31c`, timer-triggered); QA pass;
  reviewer accept; security audit ACCEPT (3 minor); not owner-accepted.** No
  external alert is claimed.

### ARCADE-THROTTLE-FAILOPEN-COUNTER-001 (completed via timer, 2026-11-29)

- **ID:** `ARCADE-THROTTLE-FAILOPEN-COUNTER-001`.
- **Результат:** process-local lock-protected counter
  `(scope, exception class, fail_closed)` increments on every RedisError/OSError;
  existing 60-second rate-limited `throttle.cache_failed` event retained with
  bounded fields. No raw IP/user/session/guest/exception text. Fail-open and
  fail-closed decisions unchanged. Full pytest, ruff/format, mypy,
  makemigrations and JS checks exit 0; QA pass; reviewer accept (process-local
  counter, global whitelist convention, registry-process minors).
- **Статус:** **COMPLETED (technical, `92f212d`); QA pass; reviewer accept;
  security audit ACCEPT (2 minor); not owner-accepted.** No external alert is
  claimed; `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` remains BLOCKED.

### ARCADE-ROOM-THROTTLE-OBSERVABILITY-001 (completed 2026-11-29)

- **ID:** `ARCADE-ROOM-THROTTLE-OBSERVABILITY-001`.
- **Результат:** добавлен `room.throttle.rejected` только с `scope`, `layer`,
  `retry_after` (client identity не пишется и не хешируется); 429
  read/command/leave сохраняют `Retry-After`, тесты проверяют header,
  telemetry и отсутствие identity. Детерминированный replay 1/2/3/4 комнат
  × 12 игроков за одним IP на 1200 ms: 1/2/3 комнаты — 0 false 429, 4 комнаты
  — 600/2400 (25%) IP-layer false 429. Рекомендация (не применена):
  `rooms_read_ip` ≥2400/min (предпочтительно 3000), `rooms_command_ip`
  ≥1440/min (предпочтительно 1800). Лимиты, schema, permissions, CSRF, CSP и
  fail-open не менялись.
- **Статус:** **COMPLETED (technical)** — trusted sandbox full pytest exit 0,
  ruff/format exit 0, mypy exit 0 (414 files), makemigrations no changes, JS
  47/47; QA **pass**; independent reviewer **accept** with two minor findings
  (retry-after rounding accuracy, replay is not HTTP load); independent
  security review **ACCEPT** with no findings. Not owner-accepted; R-074 open.
  Candidate/merge `504cd8b`. Отчёт:
  `docs/foundation/ARCADE-ROOM-THROTTLE-OBSERVABILITY-001_REPORT.md`.

### READY queue for R-074/R-075 (created 2026-11-29)

- **ID:** `ARCADE-ROOM-THROTTLE-OBSERVABILITY-001` — **COMPLETED
  (technical, `504cd8b`)**; QA pass + reviewer accept (two minor) + security
  audit ACCEPT. Telemetry, 429/Retry-After, 1/2/3/4 replay and recommendation;
  `rooms_read_ip`/`rooms_command_ip` unchanged.
- **ID:** `ARCADE-THROTTLE-FAILOPEN-COUNTER-001` — **COMPLETED
  (technical, `92f212d`)**; QA pass + reviewer accept + security audit accept.
  Safe counter/event only; no external alert claim.
- **ID:** `ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001` — **COMPLETED
  (technical, `1faf31c`)**; QA pass + reviewer accept + security audit accept.
- **ID:** `ARCADE-THROTTLE-FAILOPEN-HARDENING-001` — **COMPLETED
  (technical, `b3b1e75`)**; QA pass + reviewer accept + security audit accept.
- **ID:** `ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001` — **COMPLETED
  (technical, `fe50b6c`)**; deterministic event-driven command replay: one
  full room 61/61/0/0, IP boundary 1200/1200/0/0, subject envelope
  1440/1200/0/240 (IP binds before the 12×120/min subject caps);
  recommendation only, no rate change; QA PASS/reviewer ACCEPT/security
  ACCEPT (4 minor/informational).
- **ID:** `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001` — **COMPLETED
  (technical, `f0589512`)**; `contextlib.suppress(Exception)` around the
  rate-limited `logger.error`; exact counter and decisions unchanged; QA
  PASS/reviewer ACCEPT (1 minor); security ACCEPT (2 minor, 1 informational).
- **ID:** `ARCADE-ROOM-THROTTLE-COMMAND-MULTI-ROOM-001` — **READY**;
  deterministic 2/3-room command replay behind one IP, exact counts,
  recommendation only; tests/docs only.
- **ID:** `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001` — **READY**;
  actual HTTP 429/`Retry-After` for command subject bucket, different-IP
  bypass and identity-free telemetry; tests/docs only.
- **ID:** `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001` — **READY**; real
  logging handler/formatter failure test, complementing the mocked guard.
- **ID:** `ARCADE-PRODUCTION-PROXY-TRUST-001` — **BLOCKED**; production
  topology/trusted proxies/XFF/config generation/staging-like target absent.
- **ID:** `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` — **BLOCKED**; Sentry
  DSN/alert destination/owner/SLO absent.
- **Статус:** queue **3 READY / 15 BLOCKED / 50 COMPLETED**; READY ≠
  ACCEPTED. New READY cards are tests/docs-only and require no rate,
  product-policy, permission, secret or production-infrastructure change.

### READY queue expansion — 2026-11-29

- **`ARCADE-ROOM-THROTTLE-COMMAND-MULTI-ROOM-001`** — цель: измерить
  aggregate command headroom 2/3 полных комнат за одним IP; scope: tests/docs;
  deps: `fe50b6c`; acceptance: exact counts 2×1200/3×1200 all allowed,
  2×2400/3×3600 with 0 subject 429 and IP 1200/2400, identity-free, full
  checks; risks: synthetic in-memory, no CGNAT; permissions: tests/docs only.
- **`ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001`** — цель: actual HTTP
  429/`Retry-After` для command subject bucket; scope: integration test;
  deps: `fe50b6c`; acceptance: 429/`E_RATE_LIMIT`/header, telemetry
  `scope=rooms_command`,`layer=subject`, no identity, different IP cannot
  bypass, cache cleanup; risks: fixture/cache-key complexity; permissions:
  tests/docs only.
- **`ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001`** — цель: real logging
  handler/formatter failure, not a mocked logger; scope: unit test; deps:
  `f0589512`; acceptance: no exception escapes, fail-open True/fail-closed
  False, exact counter, bounded event, state restored in `finally`; risks:
  logging global state/flakiness; permissions: tests/docs only.

### AUTONOMY-WSL-UNITS-001

- **ID:** AUTONOMY-WSL-UNITS-001.
- **Результат:** восстановлена регистрация WSL user units: добавлен
  `autonomy/vps/wsl/install.sh`, который идемпотентно линкует service и timer,
  отказывается заменять посторонние файлы, проверяет владельца/права unit и
  каталогов и делает `daemon-reload`. Timer теперь `LoadState=loaded`,
  `UnitFileState=linked`, `inactive`; `is-enabled` → `linked` (не enabled),
  `list-timers` пуст. Unit-тесты пакета: 13 passed; ruff clean. Security audit:
  ACCEPT с minor M2–M4; M2 mode-bit checks (`find -perm /022`) реализованы,
  M3 env 0600 задокументирован, M4 monotonic-timer caveat задокументирован.
  Independent code review: первоначальный reject из-за неверного `-o`/`-g`
  permission test; после исправления — delta **ACCEPT**.
- **Причина отсутствия timer:** на момент диагностики в
  `~/.config/systemd/user` был только symlink service, `is-enabled` вернул
  `No such file or directory`. Journal показывает, что вручную запущенный
  timer работал каждые 30 минут (06:07–10:08) и был остановлен в 10:17;
  поскольку он не был постоянно слинкован/enabled, после остановки unit
  исчез.
- **Причина `failed` у service:** `autonomy.orchestrator` требует чистый
  `main`; репозиторий на feature-ветке → `MergeGateError`, exit 2.
  ExecStart/venv/claude/env/unit verify проверены; service сброшен в
  `inactive` (`Result=success`, `ExecMainStatus=0` после reset; успешного
  запуска не было).
- **Main-интеграция и ручной запуск:** локальный `main` fast-forward до
  `8ef098f`; один bounded systemd run завершил
  `ARCADE-ROOM-THROTTLE-OBSERVABILITY-001` (QA pass, reviewer/security
  accept). После включения исходный timer дал `SubState=elapsed` и
  `NextElapse=infinity`, потому что monotonic-триггеры уже прошли.
- **Исправление расписания:** в канонический timer добавлен
  `OnCalendar=*-*-* *:00,30:00`; `daemon-reload` и restart требуются.
- **Фактические timer-triggered runs:** 13:20:24 и 13:39:58 MSK; второй
  завершил `ARCADE-THROTTLE-FAILOPEN-COUNTER-001` (`92f212d`, QA pass,
  reviewer accept). Timer временно остановлен на финальное обслуживание;
  требуется re-enable и проверка next elapse.
- **Статус:** PARTIAL — реальный timer-triggered run подтверждён; финальный
  re-enable/next-elapse ещё не зафиксирован. Autonomy не заявлена до этого.
- **Дата:** 2026-11-29.

### ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001

- **ID:** ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001.
- **Результат:** для room `read`/`command`/`leave` добавлены IP-secondary
  buckets (`rooms_read_ip` 1800/min, `rooms_command_ip` 1200/min) при
  сохранении subject-primary; `leave` использует command IP bucket;
  нестроковый/небулев `ready` теперь возвращает `E_INVALID_PAYLOAD` вместо
  приведения к truthy.
- **Проверки:** 5 implementation tests + 2 R-074/R-075 verification tests
  (`test_live_rooms.py` 32 tests); broader live-room набор (rooms, races,
  idempotency, recovery, observability) **62 passed**; ruff/format/mypy/
  makemigrations clean; full gate **1462 tests: 1441 passed, 21 skipped,
  0 failed/errors, exit 0, 1656.27 s**; isolated live-room E2E **4 passed,
  exit 0, 340.01 s**; code review и security audit — **ACCEPT**. Дополнительно: 1799/1800
  boundary pass; fail-open read+command pass; R-074 quantified (1200 ms poll,
  1800/min = 3 full rooms/IP), R-075 prod nginx chain empty — оба open.
- **Статус:** TECHNICALLY ACCEPTED FOR DEVELOPMENT (владелец, 2026-11-29);
  **NOT PRODUCTION READY / FINAL OWNER ACCEPTANCE OPEN**; R-074/R-075 остаются
  открытыми.
- **Остаток:** bets — owner decision; side-effecting GET read_room; per-phase
  timeout; IP-rate tuning не load-tested (R-074).
- **Дата:** 2026-11-29.

### ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001

- **ID:** ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001.
- **Результат:** восстановлен после аварийного выключения WSL и сохранён
  checkpoint `3dbca57` (финальный код — `37df8d7`); реализованы 16:9 cover/placeholder, Play CTA, clamp
  120 символов, duration-бакеты §2.8 с data-only `i18n.0021`, жанры сразу
  после hero, EN/RU, responsive и 6 реальных screenshots; добавлен
  изолированный `ba-e2e` E2E-стек (отдельные БД/Redis/тома, loopback-порты)
  с настоящим import/publish и неизменённым host-loss тестом.
- **Проверки:** targeted integration 103 + clamp/alt; card browser 15/15
  (189 s); full isolated browser E2E **59 passed, exit 0, 959.51 s**; fresh-DB
  gate **1454 passed, 21 skipped, exit 0, 990.25 s**; ruff/format/mypy/
  makemigrations clean; published surface после прогона — две канонические
  игры; code reviewer и security auditor — **ACCEPT**.
- **Статус:** ACCEPTED (продуктовая приёмка владельца, 2026-11-29);
  техническая приёмка — независимые code review и security audit ACCEPT.
- **Остаток:** cover storage.exists per card (R-071); i18n.0021 override
  caveat (R-072); staging/production browser run не выполнялся; dev
  `worker`/`readyz` residuals pre-existing.
- **Дата:** 2026-11-29.

### ARCADE-PUBLIC-PLATFORM-ACCEPTANCE-STAGE-001

- **ID:** ARCADE-PUBLIC-PLATFORM-ACCEPTANCE-STAGE-001.
- **Результат:** dev catalog очищен от test-only `e2ecrm*`/`probe` и
  unreferenced test runtime; probe и CRM E2E теперь сами seed/cleanup;
  финальный E2E выявил утечку публичного жанра `e2ecrm` и пустых runtime
  parents — fixture очищен и cleanup усилен (`705d262`); E2E compose команды
  fail-fast; `seed_live_room` cleanup partial/idempotent; SEO live audit,
  visual acceptance report и LR-3 A/B decision package подготовлены;
  tag params ограничены, duplicate reset устранён.
- **Проверки:** два fresh-DB gate на `705d262` — **1424 passed, 20 skipped,
  1 warning, exit 0** каждый (1375.06 s и 1461.34 s); full browser E2E —
  **43 passed, 1 failed (LR-3 host-loss) 923.96 s**, не общий PASS; targeted
  CRM 4/4, probe 6/6, catalog 11/11; lint 551 файл, mypy 413 файлов, Django
  check/migrations чисто; stack core healthy, отдельный `worker` unhealthy
  (pre-existing); code reviewer **ACCEPT** (`705d262`), security **ACCEPT WITH
  RESERVATIONS** (`dab81d3`, dev-only); independent QA **PASS WITH
  RESERVATIONS** (`705d262`: 50/50 targeted unit+integration, 11/11 targeted
  browser E2E, clean public surface; CRM teardown re-run depth and pre-existing
  dev `/readyz`/worker notes).
- **Статус:** technical package complete; product acceptance owner.
- **Дата:** 2026-11-28/29.

### ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001

- **ID:** ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001.
- **Результат:** reliability root cause (WSL host clock steps backward;
  bounded step-up skew tolerance, frozen session activation clock); catalog
  language filter on effective supported languages, combined filters/sort/
  HTMX/pagination, explicit empty states with filter-respecting suggestions,
  query-preserving canonical/hreflang, EN/RU filter/card/detail/error strings,
  360px header wrap, generic local-path override hardening.
- **Проверки:** full fresh-DB gates at `d074b4e` 1409/19 exit 0 twice;
  security review closed its only reservation (C0/DEL control characters);
  integration suite after fixes exit 0; full browser E2E 43/44 with LR-3
  published-runtime blocker; catalog filter E2E 6/6; genre journey 2/2;
  lint/types/check/makemigrations clean; two final fresh-DB gates **1418
  passed, 20 skipped, exit 0** each; code review ACCEPT WITH RESERVATIONS
  (closed), security ACCEPT (closed), independent QA PASS WITH RESERVATIONS
  (targeted integration 168/168, targeted browser 11/11, cleanup verified).
- **Статус:** TECHNICAL CLOSEOUT COMPLETE / QA PASS WITH RESERVATIONS;
  product acceptance owner.
- **Остаток:** final gates/reviews; `LIVE_ROOM_GAMES` /
  `V_PUBLISHED_UPDATE_BLOCKED` E2E blocker; filtered-URL SEO and empty-search
  product policy owner decisions.
- **Дата:** 2026-11-28.

### AUTONOMY-TIMER-001 — permanent autonomous cycle

- **ID:** AUTONOMY-TIMER-001.
- **Результат:** `ba-autonomy-orchestrator.timer` enabled/active; 30-min
  schedule, bounded `--max-tasks 1`, `RUN_LOCK`, QA/Reviewer gates and
  recovery/logging retained. READY=0 performs one architect proposal per
  activation, not a busy loop.
- **Проверки:** `systemctl status` active waiting; next activation
  18:22:56 MSK; timer-triggered `ARCADE-RATINGS-RECALC-QUERIES-001`
  completed (`6719929`).
- **Статус:** ACTIVE; timer leave enabled. Control cycle before activation:
  `ARCADE-RESTORE-CHECK-SERIALIZE-001` (`e84c90e`).
- **Дата:** 2026-11-27.

### ARCADE-RESTORE-CHECK-SERIALIZE-001 — restore-check lock

- **ID:** ARCADE-RESTORE-CHECK-SERIALIZE-001.
- **Результат:** DB advisory lock serializes concurrent restore-check runs;
  loser gets clear non-SUCCESS, no false SUCCESS; concurrency test.
- **Проверки:** successful orchestrator cycle; QA pass; Reviewer ACCEPT
  with two minor residuals (pooled lock, failed BackupRun alerting).
- **Статус:** COMPLETED (`e84c90e`); product acceptance owner.
- **Дата:** 2026-11-27.

### ARCADE-RATINGS-RECALC-QUERIES-001 — single GROUP BY

- **ID:** ARCADE-RATINGS-RECALC-QUERIES-001.
- **Результат:** distribution in one GROUP BY query instead of five
  per-star counts; output unchanged; query-count tests.
- **Проверки:** first timer-triggered cycle completed (`6719929`); QA pass;
  Reviewer ACCEPT (minor exact query-count pin).
- **Статус:** COMPLETED; product acceptance owner.
- **Дата:** 2026-11-27.

### ARCADE-SEO-TECH-ACCEPTANCE-001 — blocked candidate

- **ID:** ARCADE-SEO-TECH-ACCEPTANCE-001.
- **Результат:** candidate `b47f240` includes SEO audit/fixes but full
  sandbox pytest fails `test_unknown_language_prefix_is_404`: custom 404
  page contains `id="lang-menu"` for unknown language.
- **Статус:** BLOCKED / TEST_REGRESSION_CANDIDATE; not bypassed; needs
  product fix or owner decision.
- **Дата:** 2026-11-27.

### ARCADE-CRM-E2E-001 — CRM staff browser scenarios

- **ID:** ARCADE-CRM-E2E-001.
- **Результат:** `tests/e2e/test_crm_e2e.py`: staff login + 2FA, dashboard,
  games list/card/versions, step-up, complaint resolve, audit log; тестовая
  fixture создаёт disposable owner/game/version/complaint через dev-lite
  `manage.py shell`.
- **Проверки:** host CRM E2E **2/2**; lint 516 formatted; mypy 412;
  standard suite 1366 passed/17 skipped; QA PASS; Reviewer ACCEPT.
- **Autonomy:** цикл создал candidate, но упал на `ruff format`; файл
  отформатирован, проверен вручную; Reviewer сначала ошибочно отверг
  Python 3.14 PEP 758 `except A, B:`, после correction — ACCEPT.
- **Статус:** COMPLETED / QA+REVIEWER ACCEPT; commit `0eca6a0`; product
  acceptance owner.
- **Остаток:** dev fixture не делает cleanup; full `make e2e` 31/1 из-за
  unrelated LR-3 stale runtime; `expect_navigation` deprecated.
- **Дата:** 2026-11-27.

### ARCADE-ACCOUNTS-E2E-002 — account browser scenarios

- **ID:** ARCADE-ACCOUNTS-E2E-002.
- **Результат:** host Playwright scenarios для export download, password
  change, deletion request/cancel, staff 2FA enrollment/verify/disable;
  test-only staff fixture через dev-lite shell; leaderboard rank assertion
  исправлен для top-10 cap.
- **Проверки:** Accounts **5/5**; baseline shell/account **13/13**;
  standard **1366 passed, 17 skipped, exit 0**; lint 515 formatted; mypy
  412. QA PASS; Reviewer ACCEPT.
- **Full E2E:** 31 passed, 1 failed — later LR-3 host-loss из-за
  устаревшего published runtime (`#claim-host` отсутствует;
  `V_VERSION_DUP`/`V_PUBLISHED_UPDATE_BLOCKED`). Не skip/маска; вне
  baseline 13, Accounts acceptance не блокирует.
- **Статус:** COMPLETED / QA+REVIEWER ACCEPT; product acceptance owner.
- **Интеграция:** commit `5442127`; test-only changes; main после push.
- **Модели:** developer/QA — `deepseek-flash`; reviewer —
  `deepseek-v4-pro` (text-only).
- **Дата:** 2026-11-27.

### ARCADE-PLAYER-ERROR-I18N-001 — player start-error localization

- **ID:** ARCADE-PLAYER-ERROR-I18N-001.
- **Результат:** play page передаёт `{% ba_t 'gameplay.start_error' %}`
  через `data-start-error`; `player.js` использует это значение как
  fallback и не содержит hardcoded Russian. Migration `0013` сеет
  published en/ru; de/nl/fr/es используют English fallback, coverage badge
  остаётся честным.
- **Проверки:** integrated trusted checks на `377fa6f`: pytest exit 0;
  `makemigrations-check` exit 0 (`No changes detected`); ruff 515
  formatted; mypy 412; js 47/47; `FAILED=[]`. QA PASS; Reviewer ACCEPT
  (три non-blocking minors: cache lag, reverse migration, coverage).
- **Интеграция:** product candidate `e0c6230` (tree `874631d`);
  operational evidence fix `8d55edc`; merge `377fa6f`; коммиты не
  дублированы, история не переписана.
- **Статус:** COMPLETED / QA+REVIEWER ACCEPT; product acceptance owner.
  Прежний QA failure сохранён в истории (`qa_failures=1`, `last_error`).
- **Модели:** developer `deepseek-flash[1m]`; QA `deepseek-flash`;
  reviewer `deepseek-v4-pro` (text-only).
- **Дата:** 2026-11-27.

### AUTONOMY-MAKEMIGRATIONS-EVIDENCE-001 — named migrations check

- **ID:** AUTONOMY-MAKEMIGRATIONS-EVIDENCE-001.
- **Результат:** `--tool makemigrations-check` реально выполняет
  `python manage.py makemigrations --check --dry-run`; parent evidence
  сохраняет label, semantic command, sandbox command и result. Старый
  pytest `test_no_missing_migrations` остаётся регрессией в full suite.
- **Проверки:** focused unit tests и autonomy/devcontrol suite pass;
  sandbox `makemigrations-check` на кандидате — exit 0, `No changes
  detected`; `make lint/types` clean.
- **Статус:** FIXED / operational only; commit `8d55edc`.
- **Модели:** implement — `deepseek-flash[1m]`; independent QA/Reviewer —
  `deepseek-flash`/`deepseek-v4-pro`.
- **Дата:** 2026-11-27.

### AUTONOMY-SANDBOX-CHECKS-001 — trusted ruff/mypy config

- **ID:** AUTONOMY-SANDBOX-CHECKS-001.
- **Результат:** `devcontrol/sandbox/run_tests.py` копирует `ruff.toml` и
  `mypy.ini`; sandbox ruff зеркалит `make lint`; регрессия в
  `tests/unit/test_devcontrol.py`.
- **Проверки:** unit test 33 passed / 1 skipped; `make lint` 515 files;
  mypy 412; sandbox ruff/mypy на кандидате — clean. Code review — ACCEPT
  (два minor: candidate-controlled configs и отсутствие проверки строки
  команды).
- **Статус:** FIXED / REVIEW ACCEPT; commit `71177d2`.
- **Модели:** implement — `deepseek-flash[1m]`; review — `deepseek-v4-pro`.
- **Дата:** 2026-11-27.

### ARCADE-EMAIL-RESET-RACE-001 — email change vs reset confirm

- **ID:** ARCADE-EMAIL-RESET-RACE-001.
- **Результат:** `_update_email` (add/change/remove) и POST
  `password_reset_confirm` берут единый `User.objects.select_for_update()`
  до `EmailAddress`/токенов; уведомление старому адресу после коммита;
  новая race-интеграция на PostgreSQL. Схема/migrations не менялись.
- **Проверки:** race tests 4/4; full sandbox **1359 passed, 11 skipped,
  exit 0** (1370 collected); ruff 515 formatted; mypy 412; `make lint/types`
  clean; code review ACCEPT, security review ACCEPT.
- **Статус:** COMPLETED / CODE+SECURITY REVIEW ACCEPT / product acceptance
  owner. Первый повторный bounded-run упал на test setup `force_login`/
  `update_last_login`; исправлено `11ea832`. Candidate `401df05`.
- **Модели:** developer `deepseek-flash[1m]`; code/security review —
  `deepseek-v4-pro` text-only.
- **Остатки:** reset-request читает адрес без lock; pre-existing AB-BA с
  `verify_email_token`; lock удерживается на PBKDF2/session invalidation.
- **Дата:** 2026-11-27.

### ARCADE-RATINGS-OFFSET-001 — ratings backfill paging

- **ID:** ARCADE-RATINGS-OFFSET-001.
- **Результат:** `recalculate_ratings --offset N`; `recalculate_all` принимает
  keyword-only `offset=0`, детерминированные pk-страницы, сохранены
  dry-run/failure isolation/unchanged skip; тесты offset/limit и invalid
  offset. Схема не менялась.
- **Проверки:** clean orchestrator bounded-run завершился `status=completed`
  (`cef14b5`); QA pass; reviewer ACCEPT с minor (direct
  `recalculate_all(offset=-1)` latent hardening; command already rejects).
  Full suite/ruff/mypy/js — orchestrator checks clean; final main suite
  **1363 passed, 17 skipped, exit 0** (666.30 s), ruff 515, mypy 412.
- **Статус:** COMPLETED / QA+REVIEWER ACCEPT; product acceptance owner.
- **Модели:** developer/QA — `deepseek-flash[1m]`; reviewer —
  `deepseek-v4-pro`.
- **Дата:** 2026-11-27.

### ARCADE-SUBMIT-RESTART-CLEANUP-001 — protected SDK scope

- **ID:** ARCADE-SUBMIT-RESTART-CLEANUP-001.
- **Результат:** bounded-run остановлен до candidate: developer предложил
  изменение `sdk/1.1.0/ba-sdk.js`, а `sdk/` входит в `PROTECTED_PARTS`.
- **Статус:** BLOCKED / `PROTECTED_PATH_SCOPE`; обход protected path не
  выполнялся; нужно решение владельца о scope SDK или отдельная задача.
- **Дата:** 2026-11-27.

### OWNER-VISION-MAPPING-2026-11-26 — product/SEO mapping

- **ID:** OWNER-VISION-MAPPING-2026-11-26.
- **Результат:** новые owner-требования сопоставлены с текущей
  архитектурой; current plan не переориентирован; future-only
  avatar/site rating/collections/social/ads/SEO analytics/AI factory
  внесены в BACKLOG как deferred; минимальный SEO-acceptance —
  `ARCADE-SEO-TECH-ACCEPTANCE-001` (audit only). Mass/low-quality SEO
  pages и game factory не начаты.
- **Документ:** `docs/foundation/OWNER_PRODUCT_VISION_MAPPING_2026-11-26.md`.
- **Статус:** ANALYSIS ONLY; product/scope decisions remain owner.
- **Дата:** 2026-11-26.

### AUTONOMY-CHECKPOINT-001 — owner checkpoint & notifications

- **ID:** AUTONOMY-CHECKPOINT-001.
- **Назначение:** OWNER_ACTION_REQUIRED gate (отдельно от STOP), статус
  AI HQ, Windows toast, persistent report, безопасное возобновление.
- **Результат:** `autonomy/gate.py`, `status_report.py`, `windows_notify.py`;
  orchestrator check before claim/each model/merge, CLI
  `pause/checkpoint/resume/status`, шесть статусов + additive STOPPED,
  `RUNNING` только по flock+PID, report 0600, toast best-effort.
- **Проверки:** focused **28 passed**; существующие autonomy/control tests
  pass; full gate **1355 passed, 17 skipped, exit 0** (840.31 s);
  ruff/format/mypy clean (412); реальный pause/status/resume и Windows
  toast. Code-reviewer сначала REJECT по M1/M2; исправлено, delta
  **ACCEPT**; security — **ACCEPT** после minor fixes; последний
  QA-boundary check исправлен после отчёта. Exact-commit CI **#163**
  (`9adfa09`) — success (quality, e2e, frontend, image, django-next).
- **Статус:** IMPLEMENTED / CODE+SECURITY REVIEW ACCEPT / FULL GATE+CI
  PENDING; timer остаётся выключенным. `enqueue`/`recover` — owner-
  исключения; toast best-effort; WSL must be running.
- **Модели:** architect plan — `deepseek-v4-pro`; implement — `deepseek-flash[1m]`;
  code/security review — `deepseek-v4-pro` (text-only).
- **Дата:** 2026-11-26.

### AUTONOMY-CONTINUATION-001 — WSL heartbeat installation

- **ID:** AUTONOMY-CONTINUATION-001.
- **Назначение:** закрыть разрыв между bounded-запусками: таймер
  периодически запускает существующий `autonomy.orchestrator`, без
  параллельного оркестратора.
- **Решение владельца 2026-11-26:** 30-минутный systemd user timer,
  architect/reviewer — `deepseek-v4-pro`, developer/QA —
  `deepseek-flash[1m]`, текущие лимиты (`--max-tasks 1`,
  `BA_MAX_RUN_SECONDS=3600`).
- **Сделано:** `autonomy/vps/wsl/ba-autonomy-orchestrator.service` и
  `.timer`; unit-файлы связаны в `~/.config/systemd/user`, выполнен
  `daemon-reload`. Timer **не включён**.
- **Проверка:** текущий `~/.config/ba/deepseek.env` система принимает
  (без `export`), service process видит `ANTHROPIC_AUTH_TOKEN` и
  `ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic`. После
  исправления trusted sandbox (`71177d2`) задача
  `ARCADE-EMAIL-RESET-RACE-001` завершена технически (race tests 4/4;
  full sandbox 1359 passed / 11 skipped), но orchestrator bounded-run
  упал на test setup и был завершён вручную после исправления теста.
  Чистый end-to-end success ещё не подтверждён; timer остаётся
  выключенным. Историческая journal-запись с секретом относится к
  старому `export`-файлу, в Git секрет не попал.
- **Gate check 2026-11-27:** `pause` + `run --max-tasks 1` вернул
  `paused`/`OWNER_ACTION_REQUIRED` без claim; queue не изменилась; gate
  очищен. Full suite main **1363 passed / 17 skipped**, ruff/mypy clean;
  main запушен (`dcc6070`).
- **Timer OFF:** команда `systemctl --user enable --now
  ba-autonomy-orchestrator.timer` заблокирована auto-mode permission
  harness; требуется ручное действие владельца.
- **Статус:** PARTIAL — auth verified, clean bounded-run confirmed,
  gate verified; timer ожидает owner action; Windows/WSL autostart
  не настраивался.
- **Следующий шаг:** владельцу выполнить enable timer; затем CI/QA
  следующего run.
- **Модели:** orchestrator routing Pro/Flash; установка/проверка —
  `deepseek-flash[1m]`.

### ARCADE-SUBMIT-RESTART-HARDENING-001 — exit/restart boundary

- **ID:** ARCADE-SUBMIT-RESTART-HARDENING-001.
- **Назначение:** закрыть code-reviewer minors 2–4 пакета
  ARCADE-SUBMIT-RESTART-001: exit во время pending newSession, тесты
  exit/двух restart/позднего submit, молчаливый boundary submit,
  недостижимый `exited` state.
- **Результат:** `exitRequested` отменяет queued newSession и закрывает
  replacement, созданный в гонке; `HostBridge.markExited()` делает
  `exited` терминальным, а `sendResult`/`sendSession` больше не могут
  переоткрыть состояние; boundary submit получает
  `E_SESSION_FINISHED` вместо silent drop; убран redundant `setSession`.
- **Проверки:** JS **45/45**, `check:js` clean, player/SDK Python
  contracts **15 passed**; тесты: два быстрых restart, exit vs pending
  restart, late submit за границей close, терминальный exited state.
  Exact-commit CI **#159** — success (quality, frontend, e2e, image,
  django-next), включая full Python gate.
- **Статус:** COMPLETED / CODE-REVIEW ACCEPT + DELTA ACCEPT / CI #159
  SUCCESS; browser E2E/staging NOT TESTED.
- **Остатки:** duplicate close в двух interleavings (server close
  idempotent 204); exit-during-create тестом не покрыт; surfaced
  `E_SESSION_FINISHED` часто гасится SDK `cancelPending`; 30-s heartbeat
  после exit (pre-existing).
- **Модели:** implement — `deepseek-flash[1m]`; review — `code-reviewer`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `80eabad`.
- **Дата:** 2026-11-26.

### ARCADE-LIVE-ROOM-004 — LR-3 reliability, idempotency and load

- **ID:** ARCADE-LIVE-ROOM-004.
- **Назначение:** доказать корректность Live Room при повторных/конкурентных
  запросах, нагрузке, restart и сбоях Celery; закрыть остатки LR-2b.
- **Результат:** `RoomCreateRequest` + `0002` с subject/payload binding,
  TTL 7 дней, атомарным create; SDK 1.2/host bridge/live.js requestId;
  12 PostgreSQL race tests; load diagnostic command + baseline;
  recovery tests; real web/worker restart и две Celery expiry task;
  `#claim-host` topbar и реальный 125-s multi-browser E2E; safe structured
  events без секретов, ограниченной command cardinality.
- **Проверки (промежуточные):** idempotency 13, races 12, observability
  4, recovery 3, Live Room 25, loadtest guard 1; QA independently
  executed 32 targeted + 26 existing/guard, reproduced load point
  1×8×10 s (69 reads, p95 128.8 ms, 0 errors); JS 40/40; ruff/mypy
  clean. Host-loss E2E локально NOT VERIFIED (stale published runtime,
  in-container topology, 30/30 sessions throttle), но exact-commit CI
  **#157** e2e job success на fresh published runtime; full gate **1324
  passed, 17 skipped, exit 0** (640.78 s). **Статус:** IMPLEMENTED /
  CODE+SECURITY REVIEW ACCEPT / QA WITH RESERVATIONS / CI #157 SUCCESS;
  product acceptance owner; не production-ready.
- **Модели:** implement — `deepseek-flash[1m]`; reviews — `code-reviewer`/
  `security-auditor` (`deepseek-v4-pro`, text-only); QA — `qa-engineer`
  (`deepseek-flash[1m]`).
- **Дата:** 2026-11-26.

### ARCADE-CI-AUTONOMY-RESTORE-001 — CI green for autonomy

- **ID:** ARCADE-CI-AUTONOMY-RESTORE-001.
- **Назначение:** восстановить зелёный CI после run #153 (7 worktree и
  Landlock failures) без ослабления sandbox/checks.
- **Результат:** `f89ece6`: `interpreter_read_roots()` добавляет только
  `sys.prefix`/`sys.base_prefix`/parent interpreter, исключая `/` и host
  HOME; `Orchestrator` принимает test-only `checks_runner`, production
  оставляет `_run_orchestrator_checks`; regression test проверяет, что
  failed trusted checks блокируют QA и очищают worktrees.
- **Проверки:** autonomy targeted **101 passed**; GitHub Actions run
  **#154** на `f89ece6` — **success** (quality, frontend, e2e, image,
  django-next):
  `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45786462804`.
  Independent code/security review ACCEPT; Landlock не получает host home,
  `/`, docker socket; injection недоступна untrusted repo.
- **Статус:** **COMPLETED / CI VERIFIED / REVIEW ACCEPT**.
- **Дата:** 2026-11-26.

### ARCADE-LIVE-ROOM-003 — Live Room LR-2b cartridge and browser E2E

- **ID:** ARCADE-LIVE-ROOM-003.
- **Назначение:** завершить Live Room LR-2b: отдельная игра
  `whos_undercover_live`, host/player экраны, все фазы, reconnect/stale,
  приватность и реальные multi-browser E2E без нового room API.
- **Результат:** `games-src/whos_undercover_live` 1.0.0 (SDK `^1.2`):
  create/join по коду, lobby readiness/start, приватный reveal, clues,
  secret vote, tie, Mr. White guess, final reveal/replay, en/ru +
  fallback-бейдж, stale retry с тем же requestId (до трёх коллизий),
  stopPolling/roomId guards. `js/live.js` использует только SDK
  room.create/join/state/command/leave и sdk.storage. Server:
  `E_BALANCE`/`E_UNDERCOVER`/`E_PLAYERS` на create; start/restart
  перепроверяют фактический стол. CI: `make undercover-live-seed`,
  `seed_dev_game` через настоящий pipeline.
- **Проверки:** `tests/integration/test_live_rooms.py` — **25 passed**;
  `tests/unit/test_whos_undercover_live_package.py` — **5 passed**;
  `tests/e2e/test_live_rooms_e2e.py` — **3 passed** с 4–5 независимыми
  browser contexts (civilian win/replay, true 2:2 tie/round 2, Mr. White
  steal) и privacy assertion; финальный current-source harness — **3
  passed**; JS **40/40**; ruff/format clean; mypy 406; full Python gate
  **1291 passed, 17 skipped, exit 0 (814 s)**.
- **Review:** независимые code-reviewer и security-auditor — **ACCEPT**
  (delta подтверждён); must-fix нет. Найдены и исправлены: очистка ввода
  Mr. White каждым poll, двойной create/join, устаревшие async-записи;
  tie-сценарий исправлен на истинную ничью 2:2.
- **Статус:** **IMPLEMENTED / INDEPENDENT CODE+SECURITY REVIEW ACCEPT**;
  product acceptance owner. LR-3/load/host-loss E2E/create idempotency
  остаются; Live Room не production-ready.
- **Модели:** Flash `deepseek-flash[1m]`; Pro reviewers code/security
  (`deepseek-v4-pro`, text-only).
- **Commit:** `2c9d8f7`; GitHub Actions run **#155** на этом коммите —
  **completed success** (quality/frontend/e2e/image/django-next,
  `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45801918631`).
- **Дата:** 2026-11-26.

### ARCADE-LIVE-ROOM-001 — Live Room server backend (LR-0/LR-1)

- **ID:** ARCADE-LIVE-ROOM-001.
- **Назначение:** server-authoritative Live Room для Who's Undercover без
  изменения BA-SDK-1.1 и Pass & Play.
- **Результат:** `docs/decisions/ADR-LIVE-ROOM-001.md`; `apps/rooms`
  (`Room`, `RoomMember`, `RoomCommand`, migration `0001_initial`); create/
  join/leave; lobby ready/start; серверное назначение ролей/слов; private
  viewer snapshots; reveal/clues/secret vote/tie/Mr. White/win/restart;
  requestId + required expectedVersion; TTL и beat cleanup; host transfer и
  stale-host claim; account-deletion scrub; CSRF/throttles/no-store.
- **Security delta после review:** leave mid-game → forfeit и разрешение
  фазы; host explicit leave → transfer; idle TTL в beat; replay после
  expiry; раскрытие ролей только для FINISHED; repeat leave 204; cookie
  identity на error-путях; повторный скан в anonymize_subject.
- **Проверки:** `tests/integration/test_live_rooms.py` — 20 passed;
  accounts — 25 passed; full gate **1281 passed, 15 skipped, exit 0
  (617 s)**; ruff/format clean (501), mypy clean (406). LR-2b/LR-3 не
  реализованы; E2E/load/staging не проверялись.
- **Статус:** **IMPLEMENTED / INDEPENDENT CODE + SECURITY REVIEW ACCEPT**
  (`c6daf09`); не продуктовая приёмка. Остаток 5-min stale forfeit — LR-2
  product/UX sign-off; per-phase timeout отсутствует.
- **Дата:** 2026-11-26.
- **Следующий шаг:** LR-2b — Live Room UI, two-browser E2E; LR-3 —
  load/crash/observability.

### ARCADE-LIVE-ROOM-002 — additive SDK 1.2 room transport

- **ID:** ARCADE-LIVE-ROOM-002.
- **Назначение:** аддитивный канал Live Room для статических картриджей без
  изменения SDK 1.1 и Pass & Play.
- **Результат:** `schemas/messages/ba_room.json` и `ba_room_data.json`;
  generated host registry; `sdk/1.2.0` с `room.create/join/state/command/
  leave` и отдельным 120/min bucket; host bridge `ba:room` через
  CSRF/session API; extracted/tested `static/src/js/room_api.js`;
  nested-JSON 400 guard; `E_ROOM_STALE`/stable-requestId contract.
- **Проверки:** JS **40/40**; targeted Python 36 + pipeline 42; full gate
  **1281 passed, 15 skipped, exit 0 (617 s)**; ruff 501, mypy 406;
  independent code + security review **ACCEPT** with fixes applied
  (`80fbcc2`).
- **Статус:** **IMPLEMENTED / INDEPENDENT CODE + SECURITY REVIEW ACCEPT**
  (`ecd4346` + `80fbcc2`); UI/E2E не реализованы; product acceptance owner.
- **Дата:** 2026-11-26.
- **Следующий шаг:** LR-2b — Live Room game UI и two-browser E2E.

### ARCADE-P5-ARCHER-001 — Archer game

- **ID:** ARCADE-P5-ARCHER-001.
- **Назначение:** полноценная 60-секундная аркада «Лучник» и публикация.
- **Результат:** `games-src/archer` v1.3.3; fixed timestep, 4 цели, combo,
  6 языков, SDK, assets, pack.py; live CRM/worker/publish/iframe/result/
  leaderboard/update/rollback; Neon регрессия.
- **Статус:** **IMPLEMENTED / PRO REVIEW ACCEPT**; product/staging/prod —
  owner. Исходный `index4(1).html` отсутствовал.
- **Дата:** 2026-11-23.
- **Отчёт:** `ARCHER_ACCEPTANCE_REPORT.md`, `ARCHER_PROGRESS.md`.
### ARCADE-P4 — operational hardening + Neon Snake

- **ID:** ARCADE-P4 (A1–A6, B).
- **Назначение:** system-wide ZIP quota/retention, sync-wait analysis,
  staging preparation, resilience, review evidence, first real game.
- **Результат:** `0ba8bfe`, `16fb095` (quota/retention), A3/A4/A6 docs,
  Neon Snake `d1ebc41`, catalogue/media/CSP/mobile fixes `5f8bd2b`; live
  CRM→zip-worker→publish→iframe→SDK result/leaderboard; v1.1.0 update and
  rollback. Fresh **966/12**, E2E **18**.
- **Статус:** **IMPLEMENTED / TECHNICAL REVIEW**; product/staging/legal
  owner-level. Hard FS quota/load NOT TESTED.
- **Дата:** 2026-11-22.
- **Отчёт:** `docs/foundation/ARCADE_P4_ACCEPTANCE_REPORT.md`,
  `ARCADE_P4_PROGRESS.md`, `ARCADE_P4_OWNER_ACTION_LIST.md`.

### BA-AUDIT-001 — исходный независимый аудит

- **ID:** BA-AUDIT-001.
- **Назначение:** проверить BA-STAGE-1.1 и checkpoint.
- **Результат:** A-001–A-007: `Content-Language`, Accept-Language, `fields.pyi`,
  внутренний API Django, unknown prefix, fallback без `en`, смешанный diff.
- **Статус:** **COMPLETED** (аудит); привёл к BA-FIX-001; приёмки
  BA-STAGE-1.1 не было.
- **Дата:** не зафиксирована; постоянный отчёт в файлах не найден.
- **Отчёт/источник:** `AUDIT_REGISTER.md`, `TASK_HISTORY.md`; отдельный
  первичный файл отсутствует.
- **Остаток/зависимости:** BA-FIX-001 остаётся открытой; A-007 — процессный
  вопрос.

### BA-STAGE-1.1 — ограниченный срез этапа 1

- **ID:** BA-STAGE-1.1.
- **Назначение:** публичная шестиязычная оболочка, выбор языка, переключатель,
  базовые i18n-маршруты.
- **Результат:** реализация в dev, интеграционные тесты, языковая семантика;
  staging не затрагивался.
- **Статус:** **NOT_ACCEPTED**. Не является самостоятельным нормативным
  этапом; этап 0 не закрыт, этап 1 не завершён.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** код/тесты BA-STAGE-1.1, `PROJECT_STATUS.md`,
  `AUDIT_REGISTER.md`; отдельный итоговый отчёт не найден.
- **Остаток/зависимости:** BA-FIX-001 открыт; AUD3-001/AUD3-002 и R-006/R-007
  закрыты в BA-I18N-002; R-003/R-004/R-005 остаются; приёмка не выполнена.

### BA-FIX-001 — исправления после BA-AUDIT-001

- **ID:** BA-FIX-001.
- **Назначение:** устранить A-001/A-003/A-004, дополнить A-002 и обработать
  A-005/A-006 в утверждённых границах.
- **Результат:** исправлены middleware/`Content-Language` и часть
  Accept-Language; добавлены тесты; согласован stub; внутренний API
  документирован; зафиксированы strict 404 и active `en`.
- **Статус:** **NOT_ACCEPTED** / открыта. A-001/A-003 исправлены;
  A-002/A-005/A-006 обработаны; A-004 — техническое замечание/риск; A-007 —
  процессный вопрос. Формального закрытия владельцем нет.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `PROJECT_STATUS.md`, `AUDIT_REGISTER.md`,
  `RISK_REGISTER.md`; отдельный отчёт именно об этих i18n-исправлениях не
  найден. `reports/BA_AUDIT_20261118_162920.zip` содержит generated-отчёт
  с заголовком BA-FIX-001 о настройке AI-среды; это **другой артефакт**, его
  нельзя использовать как доказательство i18n-исправлений.
- **Остаток/зависимости:** D-001/D-006 исправлены; R-002 имеет ограниченную
  доказательную базу; R-003/R-004/R-005 остаются; R-006/R-007 и AUD3-001/
  AUD3-002 закрыты технически в BA-I18N-002.

### BA-AUDIT-002 — повторный независимый аудит

- **ID:** BA-AUDIT-002.
- **Назначение:** проверить реализацию после BA-FIX-001 и утверждённых
  решений.
- **Результат:** D-001 (blocking cache/readiness bypass), D-006
  (transaction invalidation), D-002, D-003, D-004/A-007, D-005; на момент
  отчёта BA-FIX-001 не готов к закрытию.
- **Статус:** **COMPLETED** (аудит); BA-FIX-001 остаётся **NOT_ACCEPTED**.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `AUDIT_REGISTER.md`, `TASK_HISTORY.md`; отдельный
  первичный файл BA-AUDIT-002 не найден.
- **Остаток/зависимости:** D-001/D-006 исправлены последующими работами;
  D-002/D-003/D-004/D-005 и A-007 требуют учёта; R-004/R-005 ограничивают
  доказательную базу.

### BA-FIX-002 — первоначальное исправление R-002

- **ID:** BA-FIX-002.
- **Назначение:** устранить 406 при активном `en`, если кэш активных языков
  не содержал `en` после `QuerySet.update()`/`bulk_update()`.
- **Результат:** helper обновления кэша и regression-тесты; исправление
  оказалось неполным: повторное чтение кэша могло снова вернуть список без
  `en`; инфраструктурные ошибки требовали отдельной обработки.
- **Статус:** **PARTIAL**; R-002 не считать окончательно устранённым только
  этой работой. Формальная приёмка BA-FIX-002 не зафиксирована.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `PROJECT_STATUS.md`, `TASK_HISTORY.md`,
  `RISK_REGISTER.md`; отдельный первичный отчёт BA-FIX-002 не найден.
- **Остаток/зависимости:** R-002 доработан в BA-FIX-003; R-003 остаётся
  отдельным риском; R-004/R-005 ограничивают доказательства.

### BA-FIX-003 — обработка отказа получения активных языков

- **ID:** BA-FIX-003.
- **Назначение:** доработать R-002: 503 при отсутствии `en` и при ошибках
  cache/DB; не допускать необработанных 500.
- **Результат:** повторная проверка после обновления кэша,
  `MissingFallbackLanguageError`, единая обработка в middleware/root, тесты
  cache/DB/повторного списка.
- **Статус:** **ACCEPTED** с некритичными замечаниями (решение владельца).
  Приёмка BA-STAGE-1.1 из этого не следует.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `AUDIT_REGISTER.md` (BA-AUDIT-003),
  `OWNER_DECISIONS.md` (OD-STATUS-001), `RISK_REGISTER.md`; отдельный
  первичный отчёт BA-FIX-003 не найден.
- **Остаток/зависимости:** AUD3-001/AUD3-002 и R-006/R-007 закрыты в
  BA-I18N-002; AUD3-003/AUD3-005 и R-004/R-005 остаются; R-003 остаётся.

### BA-AUDIT-003 — проверка BA-FIX-003

- **ID:** BA-AUDIT-003.
- **Назначение:** независимо проверить BA-FIX-003 и отсутствие регрессий.
- **Результат:** AUD3-001 (широкий `except Exception`), AUD3-002
  (`language_url`), AUD3-003 (mock-тесты), AUD3-004 (Git-статус `views.py`),
  AUD3-005 (изоляция); блокирующих замечаний нет.
- **Статус:** **COMPLETED** (аудит); BA-FIX-003 **ACCEPTED** с
  некритичными замечаниями; BA-STAGE-1.1 **NOT_ACCEPTED**.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `AUDIT_REGISTER.md`; отдельный первичный файл
  BA-AUDIT-003 не найден.
- **Остаток/зависимости:** AUD3-001/AUD3-002 закрыты в BA-I18N-002;
  AUD3-003/AUD3-005 и R-003/R-004/R-005 остаются.

### BA-DOC-AUDIT-001 — инвентаризация документации

- **ID:** BA-DOC-AUDIT-001.
- **Назначение:** проверить сохранение требований, решений, аудитов, рисков и
  статуса в постоянных файлах.
- **Результат:** выявлены отсутствие реестров, пустые `docs/`, untracked
  specs, устаревшие отчёты/инструкции и противоречия.
- **Статус:** **COMPLETED**; инициировал BA-DOC-001.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `AUDIT_REGISTER.md`.
- **Остаток/зависимости:** документальный контекст митигирован Block 1;
  README/CLAUDE/.claude и AI Dev-статус остаются устаревшими.

### BA-DOC-001 — восстановление постоянного контекста

- **ID:** BA-DOC-001.
- **Назначение:** создать шесть постоянных документов управления.
- **Результат:** созданы документы в `docs/status`, `docs/decisions`,
  `docs/audits`, `docs/risks`, `docs/tasks`, `docs/handoff`; код/тесты/
  конфигурация/CLAUDE/README/.claude/AI Dev не изменялись.
- **Статус:** **COMPLETED**; входит в **ACCEPTED** Documentation Block 1.
- **Дата:** не зафиксирована; документы датированы 2026-11-19.
- **Отчёт/источник:** сами шесть документов; отдельный acceptance-файл не
  найден.
- **Остаток/зависимости:** исправления FIX-01/02/03; техническая приёмка
  этапов не следует.

### BA-DOC-001-FIX-01 — корректировка документации

- **ID:** BA-DOC-001-FIX-01.
- **Назначение:** исправить OD-01–OD-04 в четырёх документах BA-DOC-001.
- **Результат:** разделены решения владельца, нормативные/технические
  требования и ограничения задач; уточнены источники тестов и статус
  BA-FIX-001.
- **Статус:** **COMPLETED**; входит в **ACCEPTED** Documentation Block 1.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `OWNER_DECISIONS.md`, `PROJECT_STATUS.md`,
  `TASK_HISTORY.md`, `CONTEXT_RECOVERY.md`.
- **Остаток/зависимости:** BA-FIX-001 остаётся открытым; BA-FIX-003 —
  ACCEPTED с замечаниями; BA-STAGE-1.1 — NOT_ACCEPTED.

### BA-DOC-001-FIX-02 — вторая корректировка документации

- **ID:** BA-DOC-001-FIX-02.
- **Назначение:** уточнить R-002/BA-FIX-002, D-001/D-006 и
  OD-HTTP-004.
- **Результат:** BA-FIX-002 обозначен как неполное первоначальное
  исправление; D-001/D-006 уточнены; OD-HTTP-004 перенесён в технические
  замечания.
- **Статус:** **COMPLETED**; входит в **ACCEPTED** Documentation Block 1.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `PROJECT_STATUS.md`, `TASK_HISTORY.md`,
  `OWNER_DECISIONS.md`.
- **Остаток/зависимости:** R-002 требует ограниченного подтверждения;
  R-003/R-004/R-005 остаются; R-006/R-007 закрыты в BA-I18N-002.

### BA-DOC-001-FIX-03 — заключительная корректировка Block 1

- **ID:** BA-DOC-001-FIX-03.
- **Назначение:** разделить `TECH-HTTP-004`, актуализировать историю FIX-02 и
  порядок BA-AUDIT-002/BA-FIX-002/BA-FIX-003.
- **Результат:** TECH-HTTP-004A/B/C; уточнены PROJECT_STATUS/TASK_HISTORY;
  проведена сквозная проверка шести документов.
- **Статус:** **COMPLETED**; входит в **ACCEPTED** Documentation Block 1.
- **Дата:** не зафиксирована.
- **Отчёт/источник:** `PROJECT_STATUS.md`, `TASK_HISTORY.md`,
  `OWNER_DECISIONS.md`, `AUDIT_REGISTER.md`, `RISK_REGISTER.md`,
  `CONTEXT_RECOVERY.md`.
- **Остаток/зависимости:** Block 1 принят; техническая приёмка этапов не
  следует.

### Documentation Block 1 — BA-DOC-001 + FIX-01/02/03

- **ID:** Documentation Block 1 (сводная запись, не отдельный этап).
- **Назначение:** постоянный контекст управления проектом.
- **Результат:** шесть документов созданы, исправлены и согласованы.
- **Статус:** **ACCEPTED** владельцем (BA-DOC-002 input; решение
  `OD-STATUS-005`). Принятие документации **не** означает принятия этапа 0,
  этапа 1 или BA-STAGE-1.1.
- **Дата:** 2026-11-19 (дата фиксации).
- **Отчёт/источник:** `OWNER_DECISIONS.md`; отдельный подписанный
  acceptance-файл не найден.
- **Остаток/зависимости:** обновлять реестры после значимых работ; README/
  CLAUDE/.claude/ AI Dev остаются устаревшими.

### BA-FOUNDATION-001 — фундамент этапа 0

- **ID:** BA-FOUNDATION-001.
- **Назначение:** инвентаризация и укрепление фундамента этапа 0: архитектура,
  инфраструктура, миграции, тесты, документация, JSON Schema, частичный SDK
  baseline.
- **Результат:** заполнены manifest/catalog/eventLog schemas; DRF
  deny-by-default; nginx listener healthcheck; обновлены architecture/API/
  runbooks; проверены тесты, миграции, dev-стек, backup и restore-check.
- **Статус:** **COMPLETED** (работа выполнена); **не ACCEPTED**. Отчёт
  имеет статус Partial/Blocked: этап 0 не закрыт; независимая проверка
  выявила ограничения; приёмка остаётся владельцу.
- **Дата:** 2026-11-19 (дата отчёта).
- **Отчёт/источник:** `BA-FOUNDATION-001_REPORT.md` в корне. Запрошенный
  `docs/foundation/BA-FOUNDATION-001_REPORT.md` **не найден**; отдельный
  отчёт независимой проверки также не найден.
- **Остаток/зависимости:** BA-SDK/ENV, sessionId conflict, неполные
  message schemas, частичная SQL-схема, production infra, Docker digest,
  `docs/spec` пуст. BA-FOUNDATION-002 продолжает контрактную/проектную часть.

### BA-FOUNDATION-002 — контракты и проектная схема этапа 0

- **ID:** BA-FOUNDATION-002.
- **Назначение:** закрыть контрактные/проектные требования этапа 0 после
  BA-FOUNDATION-001: DRAFT SDK/ENV, sessionId, App F schemas, SQL/ERD, App J,
  digest/CI.
- **Результат:** DRAFT `BA-SDK-1.1`/`BA-ENV-1.1`; внешний `sessionId`/
  внутренний `session_id`; 14 message schemas; semantic validator; SQL/ERD/
  DB_SCHEMA; App J mapping; сравнение BA-GAME; dev-lite digest; CI checks.
- **Статус:** **PARTIAL / BLOCKED**. Этап 0 не закрыт; DRAFT не утверждены;
  независимая проверка не завершена.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-FOUNDATION-002_REPORT.md`;
  запрошенный `reports/BA-FOUNDATION-002_REPORT.md` заблокирован guard-хуком.
- **Остаток/зависимости:** оригиналы BA-SDK/ENV, payload-схемы, BA-GAME,
  production infra, base Python/Node digest, SQL design → Django/DB
  implementation.

### BA-AUDIT-APP-F — предыдущий аудит App F

- **ID:** BA-AUDIT-APP-F (идентификатор по имени отчёта; отдельного ID в
  документе нет).
- **Назначение:** проверить фактическую реализацию postMessage, origin/source,
  sessionId/requestId, JSON Schema, rate limit, idempotency, состояния
  сессии, submit/leaderboard/storage и EventLog.
- **Результат:** runtime App F отсутствует. `apps/gameplay`, SDK, host
  protocol, player и iframe-страница пусты/0 байт. Существуют только DRAFT
  schemas, `apps/core/contracts.py` и contract-тесты; сквозной системы нет.
- **Статус:** **COMPLETED** (аудит); вывод — App F не реализован; это не
  приёмка и не создание нового аудита.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-AUDIT-APP-F-REPORT.md`.
- **Остаток/зависимости:** origin/source, session/request replay, states,
  rate/size, idempotency, server trust, EventLog, leaderboard/storage,
  browser/E2E не подтверждены; см. `BA-APPF-001`.

### BA-APPF-001 — подготовка проектных решений App F

- **ID:** BA-APPF-001.
- **Назначение:** подготовить целевую архитектуру, протокол, lifecycle,
  результаты/идемпотентность, leaderboard/storage, EventLog, SQL/App J,
  тесты и критерии приёмки App F.
- **Результат:** `docs/foundation/BA-APPF-001_DESIGN_DECISIONS.md`: 45
  решений, 29 Blocker, 17 вопросов владельцу; DRAFT/PREP ONLY, без
  реализации.
- **Статус:** **COMPLETED** (подготовка); **не ACCEPTED**. Ни одно
  `APPF-DEC-*` не является решением владельца.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-APPF-001_DESIGN_DECISIONS.md`.
- **Остаток/зависимости:** решения владельца, BA-SDK/ENV, BA-GAME, SQL
  DB-001…DB-008, `myBest`/`autotest:finish`/`ba.fail`/`ba:error`, лимиты,
  EventLog transport, preview subject.

### BA-APPF-002 — реализация App F

- **ID:** BA-APPF-002.
- **Назначение:** реализация App F по утверждённым решениям (в текущей
  истории задания на реализацию не было).
- **Результат:** **не запускалась**; отчёта и кода нет.
- **Статус:** **NOT_STARTED**.
- **Дата:** не применима.
- **Отчёт/источник:** отсутствует; не выдумывать.
- **Остаток/зависимости:** требует утверждения BA-APPF-001, BA-SDK/ENV,
  BA-GAME и SQL-исправлений.

### BA-DOC-002 — актуализация реестров и единого статуса

- **ID:** BA-DOC-002.
- **Назначение:** восстановить хронологию и согласовать шесть документов
  управления после BA-FOUNDATION-002, App F audit и BA-APPF-001.
- **Результат:** обновлены PROJECT_STATUS, TASK_HISTORY, OWNER_DECISIONS,
  AUDIT_REGISTER, RISK_REGISTER, CONTEXT_RECOVERY; код/схемы/ТЗ не менялись.
- **Статус:** **COMPLETED**; **не ACCEPTED**, ожидает проверки владельцем.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** сами шесть документов; отдельного отчёта нет.
- **Остаток/зависимости:** проверка владельцем; решения по §6
  PROJECT_STATUS; BA-APPF-002 не запускать.

### BA-I18N-002 — устойчивость языкового кэша и ошибок i18n

- **ID:** BA-I18N-002.
- **Назначение:** закрыть R-006/R-007 без изменения ТЗ: падение Redis не
  должно ломать публичные страницы, `language_url` не должен отдавать 500,
  а middleware/root не должны маскировать неожиданные ошибки под 503.
- **Результат:** `apps/i18n/services/language_registry.py`; безопасный
  `language_url`; узкие `except LanguageRegistryUnavailable`; regression-тесты
  на cache read/write failure, invalid cache value, registry unavailable и
  сохранение неожиданных ошибок.
- **Статус:** **COMPLETED**; не `ACCEPTED` (техническая приёмка владельцем
  не требуется, но статус не выдаётся за owner acceptance).
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `apps/i18n/services/language_registry.py`,
  `apps/i18n/middleware.py`, `apps/i18n/views.py`,
  `apps/i18n/templatetags/portal_urls.py`,
  `tests/integration/test_language_registry.py`, `tests/integration/test_core.py`;
  `make test` — 147 passed, `make lint`/`make types` — clean.
- **Остаток/зависимости:** R-003 (TTL других языков), R-004/R-005
  (transaction/Redis evidence) остаются; R-002 — ограниченно подтверждён.

### BA-STAGE-1.2-E2E — browser/E2E публичной оболочки

- **ID:** BA-STAGE-1.2-E2E.
- **Назначение:** проверить в реальном браузере то, что integration-тесты
  проверяют через Django Client: шесть языков, root redirect, 404,
  language switcher, 360px и healthz.
- **Результат:** `tests/e2e/test_portal_shell_e2e.py`; 11 E2E passed против
  dev-стека; обычный `make test` по умолчанию skip E2E (147 passed, 1 skipped).
- **Статус:** **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; не `ACCEPTED`;
  техническая приёмка владельцем не требуется, но статус не выдаётся за неё.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `tests/e2e/test_portal_shell_e2e.py`; запуск
  `BA_E2E=1 BA_E2E_BASE_URL=https://portal.test:8443 .venv/bin/pytest
  tests/e2e -m e2e`.
- **Остаток/зависимости:** CI не запускает browser E2E; Playwright/браузер
  нужен на агенте. R-003/R-004/R-005 остаются; App F не затронут.

### BA-STAGE-2.1 — регистрация, вход и профиль (§2.10)

- **ID:** BA-STAGE-2.1.
- **Назначение:** реализовать §2.10 BA-PLAT-4.2 — аккаунты, email,
  восстановление, кабинет, удаление и rate limits — в dev, без App F.
- **Результат:** миграция `accounts.0002`; модели `UserProfile`,
  `EmailAddress`, `NicknameHistory`, `NicknameReservation`,
  `AnonymousIdentity`, `AccountToken`, `UserLegalAcceptance`; Argon2id;
  регистрация/вход/выход; email verification (24 ч); password reset
  (30 мин, нейтральный ответ, hash токена); профиль/настройки; смена
  пароля с инвалидацией прочих сессий; экспорт JSON; deletion request/
  cancel с окном 7 дней; Celery-анонимизация; HIBP-hook; rate limits;
  CSRF; safe `next`.
- **Статус:** **PARTIAL**; core реализован и проверен, но приёмка §2.10
  заблокирована отсутствием утверждённых legal texts/versions, моделей
  gameplay/leaderboards для истории/cleanup, email bounce/provider,
  подключения `AnonymousIdentity` к subject-запросам и 2FA персонала
  (2FA выделена в BA-STAGE-2.2).
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-STAGE-2.1_REPORT.md`;
  `tests/integration/test_accounts.py`; `tests/unit/test_account_services.py`;
  `apps/accounts/**`.
- **Остаток/зависимости:** решения владельца по legal/email; App F для
  subject-запросов и игровых данных; отдельный пакет 2FA/E2E.

### BA-STAGE-2.2 — 2FA персонала

- **ID:** BA-STAGE-2.2.
- **Назначение:** обязательная TOTP 2FA для персонала, recovery-коды,
  двухшаговый вход и защита staff-сессий.
- **Результат:** поля `User.totp_secret`/`totp_last_counter`; модель
  `RecoveryCode`; сервис `two_factor` (TOTP, replay-protection, 10
  одноразовых hash-кодов); `/auth/2fa/`, `/auth/2fa/recovery/`,
  `/auth/2fa/setup/`, `/auth/2fa/disable/`; staff-middleware; уведомление
  на verified email; миграция `accounts.0003`.
- **Статус:** **PARTIAL**; TOTP/enrollment/recovery/disable реализованы и
  покрыты 6 integration tests; не реализованы офлайн-код владельца,
  отдельный журнал входов/SecurityEvent, роли/CRM step-up, browser E2E.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-STAGE-2.2_REPORT.md`;
  `tests/integration/test_two_factor.py`; `apps/accounts/services/two_factor.py`.
- **Остаток/зависимости:** решения владельца по офлайн-recovery и журналу;
  CRM/роли; browser E2E.

### BA-STAGE-2.3 — browser E2E аккаунтов

- **ID:** BA-STAGE-2.3.
- **Назначение:** проверить в реальном браузере регистрацию, вход, профиль,
  смену пароля и deletion window; не заменять integration-тесты.
- **Результат:** `tests/e2e/test_accounts_e2e.py`; 2 E2E passed; полный
  E2E-набор — 13 passed (11 shell + 2 account). Сценарии: регистрация →
  профиль → export → logout/login → password change → login с новым
  паролем → deletion request/cancel; отказ формы без согласия.
- **Статус:** **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; не `ACCEPTED`;
  E2E создаёт уникального dev-пользователя и не удаляет его автоматически.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `tests/e2e/test_accounts_e2e.py`; запуск
  `BA_E2E=1 BA_E2E_BASE_URL=https://portal.test:8443 .venv/bin/pytest tests/e2e -m e2e`.
- **Остаток/зависимости:** E2E не входит в обычный CI; rate limit 3/day
  требует очистки dev-cache между повторными прогонами; 2FA E2E для staff
  требует создания staff-пользователя.

### BA-STAGE-2.4 — 2FA completion

- **ID:** BA-STAGE-2.4.
- **Назначение:** закрыть доступные без CRM/ролей пробелы 2FA: офлайн-код
  владельца, журнал входов, regeneration recovery-кодов.
- **Результат:** `OwnerRecoveryCode` (superuser, one-time, после
  использования обязателен повторный enrollment); `LoginEvent` без
  plaintext login/IP; события login/2FA/recovery/enable/disable;
  `/auth/2fa/owner-recovery/`, `/auth/2fa/regenerate/`; миграция
  `accounts.0004`.
- **Статус:** **PARTIAL**; 9 2FA integration tests; роли/CRM step-up,
  уведомления о смене ролей, шифрование TOTP-секрета и retention cleanup
  остаются.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-STAGE-2.4_REPORT.md`;
  `tests/integration/test_two_factor.py`; `apps/accounts/services/audit.py`.
- **Остаток/зависимости:** CRM/роли; retention 12 мес. для `LoginEvent`;
  encryption decision; E2E staff.

### BA-STAGE-2.5 — account retention cleanup

- **ID:** BA-STAGE-2.5.
- **Назначение:** реализовать доступные сроки §2.22 для аккаунтных
  сущностей без App F.
- **Результат:** Celery Beat `accounts.cleanup_expired_account_records`
  удаляет истёкшие `AnonymousIdentity`/`AccountToken`, `LoginEvent` старше
  365 дней и `NicknameReservation` с истёкшим сроком;
  `NICKNAME_RESERVATION_DAYS=730`; 1 integration test.
- **Статус:** **PARTIAL**; глобальные `SecurityEvent`/`GameStorage`/
  `GameSession`/mail/backup/consent сроки не покрыты.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-STAGE-2.5_REPORT.md`;
  `apps/accounts/tasks.py`; `tests/integration/test_account_retention.py`.
- **Остаток/зависимости:** App F/CRM/бэкапы/почтовые логи; retention
  consent и encryption TOTP-секрета.

### BA-QUALITY-001 — coverage и CI-порог

- **ID:** BA-QUALITY-001.
- **Назначение:** измерить coverage доменных модулей, зафиксировать порог
  §2.26 (≥70 %) и выявить пробелы.
- **Результат:** `make coverage`; `[tool.coverage.run]`/`[tool.coverage.report]`
  с `fail_under=70`; фактический общий coverage — **81.65 %** (2594
  statements, 476 missed) при 177 passed, 2 skipped. Низкие модули:
  `hibp.py` 39 %, `health.py` 59 %, `ba_i18n.py` 63 %, `coverage.py` 36 %,
  `theme/views.py` 40 %, `storage.py` 0 %.
- **Статус:** **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; порог по
  совокупности выполнен, отдельные модули ниже 70 %.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-QUALITY-001_REPORT.md`;
  `pyproject.toml`; `Makefile`; `pytest --cov=apps`.
- **Остаток/зависимости:** повысить покрытие `hibp/health/i18n coverage/
  storage/theme views`; CI уже использует `--cov=apps`.

### BA-CATALOG-001 — публичный каталог

- **ID:** BA-CATALOG-001.
- **Назначение:** заменить stub каталога реальным published-only списком,
  фильтрами, поиском и detail на существующих моделях.
- **Результат:** `apps/catalog/services/catalog.py`; list с
  genre/mobile/duration/q/sort; detail по game/translation slug с fallback
  `en`; genre page; HTMX partial; карточки на home; 5 integration tests.
- **Статус:** **PARTIAL**; нет M2M дополнительных жанров/тегов,
  FTS/`pg_trgm`, рейтингов/популярности/голосов, бейджа покрытия и
  play runtime (App F).
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-CATALOG-001_REPORT.md`;
  `tests/integration/test_catalog_public.py`; `apps/catalog/**`.
- **Остаток/зависимости:** BA-CATALOG-002 (жанры/теги); ratings/App F;
  FTS-конфигурация и индексы.

### BA-CATALOG-002 — дополнительные жанры и теги

- **ID:** BA-CATALOG-002.
- **Назначение:** добавить отсутствующие M2M-связи и фильтры §2.8.
- **Результат:** `GameGenre`/`GameTag` через-модели; `Game.additional_genres`
  и `Game.tags`; фильтры по дополнительному жанру и мультивыбору тегов;
  tag options; миграция `catalog.0003`; 6 integration tests (включая
  published-only).
- **Статус:** **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; FTS/ratings/
  popularity/play остаются.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-CATALOG-002_REPORT.md`;
  `tests/integration/test_catalog_public.py`.
- **Остаток/зависимости:** FTS/`pg_trgm`; ratings/App F; индексы поиска.

### BA-CATALOG-003 — FTS и pg_trgm

- **ID:** BA-CATALOG-003.
- **Назначение:** заменить `icontains` нормативным FTS-поиском с
  конфигурацией языка и триграммной устойчивостью к опечаткам.
- **Результат:** `SearchVector`/`SearchQuery` по name/short_description/
  description, `TrigramSimilarity`, fallback `icontains`; config из
  `Language.fts_config` или `simple`; 7 integration tests.
- **Статус:** **PARTIAL**; `GameTranslation.search_vector` не заполняется,
  GIN по выражению не создан, `unaccent`/ранжирование не применены.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-CATALOG-003_REPORT.md`;
  `apps/catalog/services/catalog.py`; `tests/integration/test_catalog_public.py`.
- **Остаток/зависимости:** BA-CATALOG-004 (persisted vector/GIN/unaccent).

### BA-CATALOG-004 — persisted search vector

- **ID:** BA-CATALOG-004.
- **Назначение:** заполнять `GameTranslation.search_vector` и использовать
  существующий GIN-индекс, сохранив query-time fallback.
- **Результат:** post_save signal с SearchVector A/B/C (simple); data-
  migration `catalog.0004_backfill_search_vector`; stored vector + GIN в
  поиске; тест на заполнение.
- **Статус:** **PARTIAL**; нет `unaccent`, `SearchRank`, обновления при
  bulk/import и проверки плана на объёме.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-CATALOG-004_REPORT.md`;
  `apps/catalog/signals.py`; `catalog/0004`.
- **Остаток/зависимости:** BA-CATALOG-005 (unaccent/ranking/bulk).

### BA-CATALOG-005 — unaccent, ranking, bulk refresh

- **ID:** BA-CATALOG-005.
- **Назначение:** закрыть диакритику, ранжирование и обновление вектора
  после bulk/import.
- **Результат:** `Unaccent` Func в persisted vector и query; `SearchRank`
  при поиске; Celery Beat `catalog.refresh_catalog_search_vectors`;
  backfill `catalog.0005`; 8 integration tests.
- **Статус:** **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; benchmark/
  EXPLAIN на объёме и ratings/popularity/play не входят.
- **Дата:** 2026-11-19.
- **Отчёт/источник:** `docs/foundation/BA-CATALOG-005_REPORT.md`;
  `apps/catalog/services/search.py`; `catalog/0005`.
- **Остаток/зависимости:** BA-QUALITY-002 (benchmark); ratings/App F.

## Принятые решения владельца, отражённые в истории

| ID | Решение | Связанная работа |
|---|---|---|
| OD-STATUS-001 | BA-FIX-003 **ACCEPTED** с некритичными замечаниями | BA-FIX-003 |
| OD-STATUS-002 | BA-FIX-001 **NOT_ACCEPTED** / остаётся открытым | BA-FIX-001 |
| OD-STATUS-003 | BA-STAGE-1.1 **NOT_ACCEPTED** | BA-STAGE-1.1 |
| OD-STATUS-005 | Documentation Block 1 **ACCEPTED** | BA-DOC-001 + FIX-01/02/03 |
| OD-FOUND-001 | Внешний `sessionId`, внутренний `session_id` | BA-FOUNDATION-002 |
| OD-FOUND-002 | BA-SDK-1.1/BA-ENV-1.1 подготовлены как DRAFT, не нормативны | BA-FOUNDATION-002 |
| OD-FOUND-003 | Сравнить BA-GAME-2.2 до выбора канонического варианта | BA-FOUNDATION-002 |
| OD-FOUND-004 | Подготовить полную проектную SQL-схему/App J без немедленных Django-моделей | BA-FOUNDATION-002 |
| A.2–A.4 | Accept-Language/fallback `en` и HTTP-семантика `406/503/404` | BA-DOC-001, BA-FIX-003 |

Эти записи являются решениями владельца; `APPF-DEC-*` из BA-APPF-001 к ним
не относятся.

## 2. Исторический артефакт с коллизией имени BA-FIX-001

`reports/BA_AUDIT_20261118_162920.zip` содержит `REPORT.md` с заголовком
`BA AUDIT REPORT — BA-FIX-001` и описывает **настройку project-local
AI-среды**, `.claude/`, report generator и проверку окружения. Это **не**
отчёт о i18n-исправлениях, которые в постоянных реестрах обозначены как
BA-FIX-001. Артефакт сохранён как исторический (`SUPERSEDED` как снимок
состояния), но не используется как доказательство i18n-фиксов, BA-FIX-002/003
или приёмки BA-STAGE-1.1. Отдельный отчёт i18n BA-FIX-001 не найден.

## 3. Хронология

```text
BA-AUDIT-001 (COMPLETED, первичный файл не найден)
  -> BA-STAGE-1.1 (NOT_ACCEPTED)
  -> BA-FIX-001 (NOT_ACCEPTED / открыт)
  -> BA-AUDIT-002 (COMPLETED)
  -> BA-FIX-002 (PARTIAL)
  -> BA-FIX-003 (ACCEPTED с замечаниями)
  -> BA-AUDIT-003 (COMPLETED)
  -> BA-DOC-AUDIT-001 (COMPLETED)
  -> BA-DOC-001 + FIX-01/02/03 (COMPLETED)
  -> Documentation Block 1 (ACCEPTED)
  -> BA-FOUNDATION-001 (COMPLETED, не принят; Partial/Blocked)
  -> BA-FOUNDATION-002 (PARTIAL/BLOCKED)
  -> BA-AUDIT-APP-F (COMPLETED; App F не реализован)
  -> BA-APPF-001 (COMPLETED; PREP, не принят)
  -> BA-APPF-002 (NOT_STARTED)
  -> BA-DOC-002 (COMPLETED; не принят)
  -> BA-I18N-002 (COMPLETED; R-006/R-007 fixed)
  -> BA-STAGE-1.2-E2E (IMPLEMENTED / AWAITING INDEPENDENT REVIEW; 11 E2E passed)
  -> BA-STAGE-2.1 (PARTIAL; core §2.10 implemented; blockers recorded)
  -> BA-STAGE-2.2 (PARTIAL; TOTP 2FA implemented; journal/owner recovery remaining)
  -> BA-STAGE-2.3 (IMPLEMENTED / AWAITING INDEPENDENT REVIEW; 13 E2E passed)
  -> BA-STAGE-2.4 (PARTIAL; owner recovery, LoginEvent, regeneration)
  -> BA-STAGE-2.5 (PARTIAL; account retention cleanup)
  -> BA-QUALITY-001 (IMPLEMENTED / AWAITING INDEPENDENT REVIEW; coverage 81.65 %)
  -> BA-CATALOG-001 (PARTIAL; published list/filters/search/detail)
  -> BA-CATALOG-002 (IMPLEMENTED / AWAITING INDEPENDENT REVIEW; genres/tags M2M)
  -> BA-CATALOG-003 (PARTIAL; FTS/trigram; no persisted vector)
  -> BA-CATALOG-004 (PARTIAL; persisted vector/GIN/backfill)
  -> BA-CATALOG-005 (IMPLEMENTED / AWAITING INDEPENDENT REVIEW; unaccent/rank/bulk)
  -> BA-AUTONOMY-003 (IMPLEMENTED / AWAITING OWNER ACCEPTANCE; AI infrastructure)
```

### BA-AUTONOMY-003 — AI infrastructure

- **ID:** BA-AUTONOMY-003.
- **Назначение:** привести AI-инфраструктуру в рабочее состояние:
  Pro text-only план/review, Flash-исполнение, Bash-guard, изоляция
  `ba`/`ai-dev`, NOW/контекст, исправление указателей.
- **Результат:** `ba-plan`; обновлены skills/agents; `bash_guard.py`;
  `ai-dev/.claude` guard; `docs/handoff/NOW.md`; `CLAUDE.md`/README/
  `CONTEXT_RECOVERY` указывают на `technical_specification/`;
  `ANTHROPIC_DEFAULT_OPUS_MODEL=deepseek-v4-pro`; тесты 185 passed,
  2 skipped; lint 333; mypy 316.
- **Модели:** план — `architect`/`deepseek-v4-pro` text-only; реализация —
  Flash; review — `code-reviewer`/`security-auditor`/v4-pro text-only.
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; независимый
  Pro security-review — **accept** (2026-11-20); findings 1–8 исправлены;
  остаточный R-027 принят; приёмка владельцем pending.
- **Отчёт:** `docs/foundation/BA-AUTONOMY-003_REPORT.md`;
  план — `docs/tasks/BA-AUTONOMY-003_PLAN.md`.
- **Остаток/зависимости:** приёмка владельцем.

### APPF-SESSION-001 — серверный session/ticket срез App F

- **ID:** APPF-SESSION-001.
- **Назначение:** `GameSession`, одноразовый launch ticket, активация и
  heartbeat по BA-PLAT-4.2 §2.12.1–2.12.4 / §2.23 без SDK/ENV/BA-GAME.
- **Результат:** модель `GameSession` + миграции 0001/0002; сервисы
  `create_session`/`activate_session`/`heartbeat`; `POST /api/v1/sessions`,
  `/sessions/{id}/activate`, `/sessions/{id}/heartbeat`; CSRF для
  анонимных; throttle по живой guest-identity (IP fallback); лимит ≤3
  активных под advisory-lock при создании и активации; 24 integration
  tests, включая 3 конкурентных.
- **Дополнительно:** исправлен обход лимита активных через активацию и
  дефект миграции свежей БД (`catalog.0001` citext без зависимости от
  `core.0001_extensions`; добавлена только graph-зависимость).
- **Статус:** **ACCEPTED владельцем 2026-11-20** (OD-STATUS-007).
- **Review:** `code-reviewer` и `security-auditor` (deepseek-v4-pro,
  text-only) — **accept** (2026-11-20), после раунда исправлений
  (throttle, конкурентные тесты, None-guard); третий раунд — проверка
  полного текста тестов, accept; evidence —
  `docs/audits/APPF-SESSION-001_REVIEW_EVIDENCE.md`.
- **Дата:** 2026-11-20.
- **Отчёт:** `docs/foundation/APPF-SESSION-001_REPORT.md`; план —
  `docs/tasks/APPF-SESSION-001_PLAN.md`.
- **Остаток/зависимости:** приёмка владельцем; result/leaderboard/storage,
  SDK/iframe, GamePlaytime, preview/autotest и ZIP pipeline вне среза;
  DB-001, BA-SDK-1.1/BA-ENV-1.1, BA-GAME-2.2 остаются.

### APPF-SESSION-002 — throttle hardening

- **ID:** APPF-SESSION-002.
- **Назначение:** привести лимиты к Приложению E и закрыть мульти-identity
  обход после APPF-SESSION-001 (OD-APPF-020…026).
- **Результат:** subject 30/час + IP 600/час (/64), heartbeat 3/мин на
  сессию, structured 429, `ClientIPMiddleware` (XFF только от доверенных
  прокси), отдельный `redis-throttle` (noeviction), fail-open с
  rate-limited логом; +13 тестов.
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; review
  code-reviewer/security-auditor — блокеров нет.
- **Отчёт:** `docs/foundation/APPF-SESSION-002_REPORT.md`.

### APPF-RESULT-001 — результат и таблица рекордов

- **ID:** APPF-RESULT-001.
- **Назначение:** `POST /api/v1/sessions/{id}/result` с `Idempotency-Key`,
  `GameResult` + `LeaderboardEntry`, DB-001/002/003.
- **Результат:** миграции gameplay.0003–0005 (модели, триггеры, PROTECT);
  гость 403 без записи; preview/autotest `is_test` без лидерборда;
  идемпотентность; advisory-lock; 100-параллельный тест; 19 tests.
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; review
  code-reviewer/security-auditor — **accept**, блокеров нет.
- **Отчёт:** `docs/foundation/APPF-RESULT-001_REPORT.md`.

### APPF-LEADERBOARD-001 — публичный API рекордов

- **ID:** APPF-LEADERBOARD-001.
- **Результат:** `GET games/{id}/leaderboard?limit=10|100` и `/me/best`;
  порядок direction → achieved_at → user_id; `me`; published-only;
  read-throttle 120/min; 7 tests.
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; review — accept.
- **Отчёт:** `docs/foundation/APPF-LEADERBOARD-001_REPORT.md`.

### APPF-STORAGE-001 — хранилище игры

- **ID:** APPF-STORAGE-001.
- **Результат:** `GET/PUT games/{id}/storage`, 64 КиБ, revision/If-Match,
  TTL гостя 90 дней, активная сессия обязательна, per-session 60/min,
  DB-008 trigger `pg_column_size`; 12 tests (гонка create, cleanup).
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; review — accept.
- **Отчёт:** `docs/foundation/APPF-STORAGE-001_REPORT.md`.

### APPF-PLAYTIME-001 — подтверждённое игровое время

- **ID:** APPF-PLAYTIME-001.
- **Результат:** `UserGamePlaytime` + зачёт приращения credited_ms в
  heartbeat только для mode=user; гости/preview/autotest исключены;
  удаление при анонимизации; 40 session tests.
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; review — accept.
- **Отчёт:** `docs/foundation/APPF-PLAYTIME-001_REPORT.md`.

### APPF-RATINGS-001 — оценки игр

- **ID:** APPF-RATINGS-001.
- **Результат:** `GameRatingVote`/`GameRatingAggregate`, порог playtime,
  возраст 1 ч, 1/24 ч, 5/30 дней, 20/сутки, транзакционный агрегат,
  публичный summary; 10 tests (включая гонки).
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; review — accept;
  антифрод §2.9.6 — owner-gap.
- **Отчёт:** `docs/foundation/APPF-RATINGS-001_REPORT.md`.

### APPF-POPULARITY-001 — популярность и close

- **ID:** APPF-POPULARITY-001.
- **Результат:** `GamePlayCredit`/`GameDailyStats`, зачёт при завершении
  (≥15 с, mode user/guest, окно 30 мин), `POST /sessions/{id}/close`,
  серверная длительность для гейта; 8 tests.
- **Статус:** **IMPLEMENTED / AWAITING OWNER ACCEPTANCE**; review — accept;
  R-032 (guest identity inflation) — owner-gap.
- **Отчёт:** `docs/foundation/APPF-POPULARITY-001_REPORT.md`.

### BA-ZIP-PREFLIGHT-001 — безопасная metadata-only проверка ZIP

- **ID:** BA-ZIP-PREFLIGHT-001.
- **Результат:** `apps/pipeline/validation/codes.py` (стабильные коды,
  severity, лимиты), `structure.py` (`preflight_zip`), 16 unit tests.
  Проверяются: ZIP ≤25 МБ, распакованный ≤100 МБ, ratio ≤100:1, ≤2000
  файлов, файл ≤20 МБ; абсолютные пути/`..`/backslash/управляющие и
  bidi-символы; NFKC и канонизация путей; symlink/спецфайлы/шифрование;
  подмена размеров local vs central; дубликаты и регистро-коллизии;
  Windows-reserved/trailing dot/space/>255 байт; allowlist расширений;
  `.git`/`.DS_Store`/`__MACOSX`/`node_modules`/`*.map`; SHA-256.
  Распаковка и исполнение не выполняются (тест запрещает `extract`/
  `extractall`).
- **Проверки:** full suite — 297 passed, 2 skipped, 1 warning; ruff check/
  format, mypy — зелёные; code-reviewer/security-auditor — **accept**;
  M-1/M-2/m-1/m-3/m-6 исправлены; остаток O-1…O-5/m-4…m-7 — R-034
  (non-blocking); extraction sandbox — следующая стадия.
- **Статус:** **TECHNICALLY ACCEPTED** (agent, OD-TECH-001); продуктовая
  приёмка — владелец; не зависит от BA-SDK-1.1/BA-ENV-1.1/BA-GAME-2.2.
- **Отчёт:** `docs/foundation/BA-ZIP-PREFLIGHT-001_REPORT.md`.

### BA-ZIP-EXTRACT-001 — безопасная потоковая распаковка ZIP

- **ID:** BA-ZIP-EXTRACT-001.
- **Результат:** `apps/pipeline/services/unpack.py` (`extract_zip`),
  11 unit tests. Повторный preflight; чанки 64 КиБ; независимый счётчик
  фактических байт; лимиты 20 МБ/файл, 100 МБ/итог, 2000 файлов; CRC;
  канонические пути; запрет symlink/спецфайлов; file-vs-dir и prefix-
  конфликты; `O_EXCL|O_NOFOLLOW`; staging 0700; атомарный rename;
  очистка при ошибке. Содержимое не исполняется.
- **Проверки:** full suite — 308 passed, 2 skipped; ruff/mypy — зелёные;
  независимый security-review — **accept** (MINOR-1…6, A/B и nit
  исправлены; R-035 — durability/error taxonomy).
- **Статус:** **TECHNICALLY ACCEPTED** (agent, OD-TECH-001); продуктовая
  приёмка — владелец; OS-level CPU/RAM/time/disk/network sandbox —
  BA-ZIP-WORKER-001.
- **Отчёт:** `docs/foundation/BA-ZIP-EXTRACT-001_REPORT.md`.

### BA-ZIP-WORKER-001 — изолированный extraction worker

- **ID:** BA-ZIP-WORKER-001.
- **Результат:** отдельный Compose-сервис `zip-worker`: сеть `zipnet`
  только с `redis-broker`; prefork 1; `read_only`, cap_drop ALL,
  no-new-privileges, pids 64, mem 512m, cpus 1.0, tmpfs `/tmp` 64m;
  `zip_uploads` ro / `zip_artifacts` rw; source O_NOFOLLOW/O_NONBLOCK +
  fstat + `/proc/self/fd`; per-job flock; statvfs 150 МБ; ATTEMPTS/
  quarantine; CANCEL + `cancel_check`; JSON-аудит; cleanup.
  `unpack.py` — только аддитивный `cancel_check` (default None).
- **Проверки:** 22 new tests; full suite — 330 passed, 2 skipped;
  ruff/mypy — зелёные; `docker compose config` OK; E2E web → uploads →
  zip-worker → artifacts COMPLETED; db/cache/internet из zip-worker
  недоступны; code/security review — **accept**.
- **Остатки:** R-033 (нет жёсткой ФС-квоты; общий брокер), R-035
  (fsync/error taxonomy), R-036 (pre-existing глобальный acks_late),
  R-037 (retention `zip_uploads`); healthcheck под нагрузкой не
  стресс-тестирован; SIGTERM-cancel не реализован.
- **Статус:** **TECHNICALLY ACCEPTED** (agent, OD-TECH-001); продуктовая
  приёмка — владелец.
- **Отчёт:** `docs/foundation/BA-ZIP-WORKER-001_REPORT.md`.

### BA-DEVCONTROL-001 — Telegram Dev Control

- **ID:** BA-DEVCONTROL-001.
- **Результат:** отдельный stdlib-сервис `devcontrol/`: long polling,
  owner-only, `/status` `/report` `/progress` `/next` `/tasks` `/continue`
  `/pause` `/resume` `/stop` `/logs` `/ask`, кнопки; управление одной
  фоновой сессией через `claude --bg`/`agents --json`/`logs`/`stop`;
  state/events/inbox в `~/.local/state/ba-devcontrol`; токен в
  `creds/telegram.env` (0600); узкий permissions, hooks Stop/
  PermissionRequest/SessionEnd; systemd unit.
- **Проверки:** 31 unit tests (fakes) + sandbox runner; full 360/3 skipped; ruff/mypy;
  live `--bg` probe (id/sessionId/state/logs/stop); Stop hook записал
  `turn_done`; sandbox runner real run `test_plural.py` — 7 passed, exit 0,
  no leftovers; code/security review — **ACCEPT**.
- **Статус:** **TECHNICALLY ACCEPTED** (agent, 2026-11-21); live setup —
  токен/live Telegram + opt-in `--enable-autonomous`. Автономный `/continue`
  по умолчанию выключен; тесты — только в sandbox.
- **Отчёт:** `docs/foundation/BA-DEVCONTROL-001_REPORT.md`.

### BA-ZIP-HARDENING-001 (R-035) — durability/error taxonomy/method allowlist

- **ID:** BA-ZIP-HARDENING-001 (R-035).
- **Результат:** `unpack.py` — только stored/deflate (`X_METHOD_UNSUPPORTED`),
  fsync каждого файла и staging/destination dirs, read→`X_ARCHIVE_BAD`,
  write→`X_IO`; `worker.py` — fsync parent dir для COMPLETED/ATTEMPTS,
  audit flush+fsync + job dir; 4 новых теста.
- **Проверки:** 54 ZIP tests; full 369/3 skipped; ruff/mypy; benchmark
  2000 files — 7.7 с (<50 с).
- **Статус:** **TECHNICALLY ACCEPTED** (agent, 2026-11-21); code/security
  review — **ACCEPT**; остаток — directory fsync best-effort.
- **Отчёт:** `docs/foundation/BA-ZIP-HARDENING-001_REPORT.md`.

### BA-QUALITY-002 — search benchmark, GIN и покрытие

- **ID:** BA-QUALITY-002.
- **Результат:** dev-only `catalog_benchmark` (seed/rollback, EXPLAIN/
  ANALYZE, candidate DDL с DROP); существующий GIN `search_vector`
  подтверждён на 10k (FTS 2.4 мс); trigram GIN не выбран, `unaccent` STABLE;
  новый индекс не добавлен. Coverage 90.88 %, ни одного модуля <70 %;
  тесты hibp/health/storage/theme/i18n/pipeline/CRM backup.
- **Проверки:** full 397/3 skipped; ruff/mypy; coverage 90.88 %.
- **Статус:** **TECHNICALLY ACCEPTED** (agent, 2026-11-21); code/security
  review — **ACCEPT**; full OR 10k ~150 мс — residual (продуктовая форма
  запроса).
- **Отчёт:** `docs/foundation/BA-QUALITY-002_REPORT.md`.

### R-036 — анализ глобального `CELERY_TASK_ACKS_LATE`

- **ID:** R-036.
- **Результат:** analysis `docs/foundation/R-036_ACKS_LATE_ANALYSIS.md`:
  проверены Celery 5.7.0 defaults (`acks_late=True`,
  `acks_on_failure_or_timeout=True`, `reject_on_worker_lost=None`),
  `visibility_timeout` 3600, prefork/solo, идемпотентность задач.
  Рекомендация — гибрид F: Phase 1 observability/docstrings/tests без
  изменения поведения; Phase 2 idempotency guards + точечный reject только
  после решения владельца.
- **Статус:** **ANALYSIS COMPLETED; PHASE 1 IMPLEMENTED / TECHNICALLY
  ACCEPTED (agent); AWAITING OWNER DECISION FOR PHASE 2**; поведение
  доставки не изменялось.
- **Отчёт:** `docs/foundation/R-036_ACKS_LATE_ANALYSIS.md`.

### R-036 Phase 1 — delivery observability/docstrings/contract tests

- **ID:** R-036 Phase 1 (non-behavioral).
- **Результат:** `apps/core/celery_observability.py` — события
  `task_received`/`task_failure`/`task_retry`/`worker_process_shutdown`/
  `worker_shutdown` только с безопасными полями; `JsonFormatter` расширен;
  R-036 docstrings у CRM/accounts/catalog/pipeline задач; 5 контрактных
  тестов (матрица acks, поля, fallback `task_name`, JSON, отсутствие args).
  Живая проверка выявила и исправила `Consumer.name`-объект и потерю
  handler после `dictConfig` (fd-2 JSON handler).
- **Проверки:** full **402 passed, 3 skipped**; ruff/format/mypy clean;
  live `crm.backup_status_alert` → `celery.task.received`.
- **Review:** code-reviewer — **ACCEPT**; security-auditor — **ACCEPT**;
  minor (lock attach, partial fd write, string hostname) исправлены,
  отсутствие throttling fd-2 — принято как residual.
- **Статус:** **TECHNICALLY ACCEPTED** (agent); Phase 2 — **AWAITING OWNER
  DECISION**. Поведение доставки не изменялось.
- **Отчёт:** `docs/foundation/R-036_PHASE1_REPORT.md`.

### BA-APPF-002 / DB-001 — tombstone-анонимизация сессий при удалении

- **ID:** BA-APPF-002 / DB-001 (approved OD-DB-001; owner chose tombstone).
- **Результат:** `GameSession.SUBJECT_DELETED`; migration `gameplay.0011`
  расширяет check constraint; `anonymize_user` блокирует все сессии
  пользователя, ставит `subject_type=deleted` и случайный per-session UUID,
  created/active закрывает и очищает ticket/binding; finished/expired
  сохраняют состояние.
- **Проверки:** full **403 passed, 3 skipped**; ruff/format/mypy clean;
  migration applied, `makemigrations --check`/`migrate --plan` clean.
- **Статус:** **TECHNICALLY ACCEPTED** (agent); first review — reject,
  re-review after tombstone/lock — **ACCEPT** (blockers/majors нет);
  retention APPF-OD-030 остаётся.
- **Отчёт:** `docs/foundation/BA-APPF-002_DB001_SESSION_CLEANUP_REPORT.md`.

### BA-APPF-002 / DB-006 — immutable GameVersion

- **ID:** BA-APPF-002 / DB-006 (approved OD-DB-006).
- **Результат:** model `save()` guard + PostgreSQL trigger; content/hash/
  version immutable; `created_by`/`manual_review_by` только unchanged/→NULL;
  `ON DELETE SET NULL` проходит. Migrations `catalog.0006`/`0007`; 14 tests.
- **Проверки:** targeted 16 passed; full **419 passed, 3 skipped**; ruff/
  format/mypy clean; `makemigrations --check`/`migrate --plan` clean.
- **Статус:** **TECHNICALLY ACCEPTED** (agent; code/security review ACCEPT);
  остатки — 0006/0007 intermediate, strict `manual_review_at`, `game`
  CASCADE/DB-004 вне scope.
- **Отчёт:** `docs/foundation/BA-APPF-002_DB006_REPORT.md`.

### BA-APPF-002 / DB-005 + DB-007 — public name и mode↔subject

- **ID:** BA-APPF-002 / DB-005, DB-007 (approved OD-DB-005/007).
- **Результат:** `GameTranslation.name` 128→60 (`catalog.0008`, с precheck);
  `GameSession` CHECK `ck_gameplay_session_mode_subject` user→user,
  guest→anon, preview→user/anon, autotest→user; `deleted` tombstone allowed
  (`gameplay.0012` — единый финальный migration); 14 tests.
- **Проверки:** full **433 passed, 3 skipped**; ruff/format/mypy clean;
  migrations applied/check/plan clean.
- **Статус:** **TECHNICALLY ACCEPTED** (agent; code/security review —
  ACCEPT); остатки — tombstone в aggregates и mode immutability — отдельные
  срезы.
- **Отчёт:** `docs/foundation/BA-APPF-002_DB005_DB007_REPORT.md`.

### BA-APPF-002 / DB-004 + DB-001/DB-007 residuals

- **ID:** BA-APPF-002 / DB-004 + residual fixes.
- **Результат:** `Game` identity immutable после публикации + DELETE trigger;
  `GamePlayCredit` удаляется при удалении аккаунта; `GameSession.mode`
  immutable через model guard и trigger. Migrations `catalog.0009`/`0010`,
  `gameplay.0013`; 7 tests.
- **Проверки:** full **441 passed, 3 skipped**; ruff/format/mypy clean;
  migration checks clean.
- **Статус:** **TECHNICALLY ACCEPTED** (agent; code/security review ACCEPT).
- **Отчёт:** `docs/foundation/BA-APPF-002_DB004_RESIDUALS_REPORT.md`.

### BA-APPF-002 — App F runtime/SDK/player (срез A+B)

- **ID:** BA-APPF-002 runtime first slice.
- **Результат:** официальный `sdk/1.1.0/ba-sdk.js`, host-протокол,
  player host, `game_play` с серверным create+activate, точный runtime
  origin/full `runtime_hash`, CSRF relay, guest normalization, no-store,
  Play/Leaderboard links, eventLog validation, heuristic verifier.
  3 play + 2 leaderboard tests, 4 static SDK checks, 4 JS host tests,
  2 runtime E2E.
- **Проверки:** full **456 passed, 4 skipped**; ruff/format/mypy clean;
  `npm run check:js`/`test:js` clean.
- **Статус:** **IMPLEMENTED / TECHNICAL REVIEW** (code/security review
  incomplete: diff evidence/parentOrigin residual; probe/E2E 2 passed; BA-SDK-1.1 не утверждён).
- **Отчёт:** `docs/foundation/BA-APPF-002_RUNTIME_SDK_REPORT.md`.

### AUTONOMY-AUDIT-2026-11-23 — проверка AI Headquarters

- **ID:** AUTONOMY-AUDIT-2026-11-23.
- **Результат:** фактическая проверка `autonomy/`, `devcontrol/`, state,
  systemd/timers, background sessions и Telegram. A — PASS (код), D —
  PASS (код)/NOT TESTED live; B/C/E — FAIL/NOT TESTED; `.autonomy` и
  user units/timers отсутствуют; Telegram API timeout.
- **Проверки:** autonomy/devcontrol tests **94 passed, 1 skipped**; full
  suite 981/12; `claude agents --json` — только текущая interactive-сессия.
- **Остаток:** `AUTONOMY-CONTINUATION-001` (timer) — **BLOCKED, owner**;
  план `docs/tasks/AUTONOMY-CONTINUATION-001_PLAN.md`. Параллельная
  оркестрация не создавалась.
- **Статус:** **COMPLETED / AUDIT ONLY**; не приёмка AI HQ.

### APPF-RUNTIME-REVIEW-001 — независимое ревью App F Runtime

- **ID:** APPF-RUNTIME-REVIEW-001.
- **Результат:** проверены SDK/host/player/play, sessions/results/verifier/
  storage, leaderboards и негативные сценарии. Исправлены stale-response
  guard, best-effort close старой сессии перед newSession, per-session
  Idempotency-Key, host validation (`safe integer`, duration, eventLog
  null/array, limit 10/100), no-retry activate/close. Добавлены
  `tests/js/player.test.mjs` и negative host tests.
- **Проверки:** targeted pytest 79 passed; `npm test:js` 7 passed;
  `npm run check:js` clean; полный suite — см. отчёт.
- **Review:** code-reviewer и security-auditor (deepseek-v4-pro, text-only)
  — **ACCEPT** после delta; F1/F2/F3/F4/F5/F6 закрыты или residual.
- **Статус:** **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**; product/staging/
  production — владелец; R-036 Phase 2 не менялся; R-043/44/45 residual.
- **Отчёт:** `docs/foundation/APPF-RUNTIME-REVIEW-001_REPORT.md`.

### BA-TOKEN-OBSERVABILITY-001 — metadata-only учёт invocations

- **ID:** BA-TOKEN-OBSERVABILITY-001.
- **Результат:** `autonomy/observability.py` (InvocationMetrics,
  record/read/summarize), `RunResult` optional invocation/timestamps/
  request_count/num_turns, runner evidence fields, orchestrator `_account`
  append-only `invocations.jsonl`; 8 unit tests.
- **Проверки:** observability 8 passed; autonomy/devcontrol/vps subset
  **100 passed, 1 skipped**; ruff/format/mypy clean; full suite exit 0.
- **Review:** code-reviewer **ACCEPT**; minor fixes (corrupt marker,
  first-wins dedup, request_count_known, zero cost); `propose` concurrent
  append documented as residual.
- **Статус:** **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**; execution
  behavior не менялся. `request_count` exact provider value недоступен из
  CLI; provider fields reserved.
- **Отчёт:** `docs/audits/BA_TOKEN_OBSERVABILITY_IMPLEMENTATION_REPORT.md`.

## 4. Источники и пробелы

- `PROJECT_STATUS.md`, `OWNER_DECISIONS.md`, `AUDIT_REGISTER.md`,
  `RISK_REGISTER.md`, `CONTEXT_RECOVERY.md`;
- `BA-FOUNDATION-001_REPORT.md` (корень);
- `docs/foundation/BA-FOUNDATION-002_REPORT.md`;
- `docs/foundation/BA-AUDIT-APP-F-REPORT.md`;
- `docs/foundation/BA-APPF-001_DESIGN_DECISIONS.md`;
- `tests/e2e/test_portal_shell_e2e.py`;
- `tests/integration/test_accounts.py`, `tests/unit/test_account_services.py`;
- `docs/foundation/BA-STAGE-2.1_REPORT.md`;
- `docs/foundation/BA-STAGE-2.2_REPORT.md`;
- `tests/integration/test_two_factor.py`;
- `tests/e2e/test_accounts_e2e.py`;
- `docs/foundation/BA-STAGE-2.3_REPORT.md`;
- `docs/foundation/BA-STAGE-2.4_REPORT.md`;
- `docs/foundation/BA-STAGE-2.5_REPORT.md`;
- `tests/integration/test_account_retention.py`;
- `docs/foundation/BA-QUALITY-001_REPORT.md`;
- `docs/foundation/BA-CATALOG-001_REPORT.md`;
- `docs/foundation/BA-CATALOG-002_REPORT.md`;
- `docs/foundation/BA-CATALOG-003_REPORT.md`;
- `docs/foundation/BA-CATALOG-004_REPORT.md`;
- `docs/foundation/BA-CATALOG-005_REPORT.md`;
- `docs/foundation/APPF-SESSION-001_REPORT.md`;
- `docs/foundation/BA-ZIP-PREFLIGHT-001_REPORT.md`;
- `docs/foundation/BA-ZIP-EXTRACT-001_REPORT.md`;
- `docs/foundation/BA-ZIP-WORKER-001_REPORT.md`;
- `docs/foundation/BA-DEVCONTROL-001_REPORT.md`;
- `docs/foundation/BA-ZIP-HARDENING-001_REPORT.md`;
- `docs/foundation/BA-QUALITY-002_REPORT.md`;
- `docs/foundation/R-036_ACKS_LATE_ANALYSIS.md`;
- `docs/foundation/R-036_PHASE1_REPORT.md`;
- `docs/foundation/BA-APPF-002_DB001_SESSION_CLEANUP_REPORT.md`;
- `docs/foundation/BA-APPF-002_DB006_REPORT.md`;
- `docs/foundation/BA-APPF-002_DB005_DB007_REPORT.md`;
- `docs/foundation/BA-APPF-002_DB004_RESIDUALS_REPORT.md`;
- `docs/foundation/BA-APPF-002_RUNTIME_SDK_REPORT.md`;
- `tests/integration/test_game_play.py`;
- `tests/unit/test_sdk_runtime_contract.py`;
- `tests/integration/test_game_identity_immutability.py`;
- `tests/integration/test_game_version_immutability.py`;
- `tests/integration/test_game_session_mode_subject.py`;
- `tests/integration/test_catalog_translation_name.py`;
- `tests/unit/test_celery_delivery_contract.py`;
- `tests/integration/test_catalog_public.py`;
- `tests/integration/test_game_sessions.py`;
- `reports/BA_AUDIT_20261118_162920.zip` (исторический generated-отчёт).
- **Не найдены:** отдельные первичные отчёты BA-FIX-001 (i18n),
  BA-FIX-002, BA-FIX-003, BA-AUDIT-002, BA-AUDIT-003 и BA-STAGE-1.1;
  `docs/foundation/BA-FOUNDATION-001_REPORT.md`; отчёт независимой проверки
  BA-FOUNDATION-001; отчёт BA-APPF-002 (работа не запускалась).

Исторические отчёты не считать автоматически актуальными; «реализовано»,
«COMPLETED» и «ACCEPTED» — разные статусы.

### BA-AUTONOMY-004 — durable AI task control plane

- **Результат:** `autonomy/state.py`, `runner.py`, `orchestrator.py`;
  провайдерные Pro/Flash-вызовы с проверкой `modelUsage`; очередь, attempts,
  dependencies, recovery, COMPLETED-dedup, single-run lock, commit после QA.
- **Live evidence:** Pro Architect session `79aef134...` modelUsage Pro;
  Flash Developer/QA sessions; Pro Reviewer `36f8fac4...` accepted after
  initial reject; task `AUTONOMY-GUARD-TESTS-001` COMPLETED; next task
  `AUTONOMY-CONFIG-CONTRACT-001` claimed automatically.
- **Проверки:** `make check` 670 passed, 4 skipped; autonomy unit tests 13;
  guard tests 193; ruff/format/mypy clean.
- **Статус:** **IMPLEMENTED / TECHNICAL REVIEW**; no game/App F changes.
- **Отчёт:** `docs/foundation/AI_AUTONOMY_AUDIT.md`,
  `docs/foundation/AI_AUTONOMY_EVIDENCE.md`.


### BA-AUTONOMY-005 — bounded AI control-plane hardening package

- **Результат:** пять крупных задач: worktree lifecycle/recovery, hard budgets,
  env isolation, Telegram notifier, VPS transfer package. Все приняты
  независимым Pro review; security task прошёл через reject→fix→accept.
- **Проверки:** final `make check` **720 passed, 11 skipped**; retry limit and
  five-task package cap enforced.
- **Остатки:** OS-sandbox gap R-040; live Telegram/VPS systemd not exercised;
  worktree full-check gap documented.


### ARCADE-RATING-DETAIL-001 / ARCADE-RATING-LIST-001 — Browser Arcade rating summaries

- **Результат:** публичная карточка игры показывает агрегат рейтинга и count;
  каталог показывает compact summary без N+1; zero state явный.
- **Проверки:** полный цикл Flash Developer → Flash QA → Pro Reviewer →
  commit/merge; full **776 passed, 11 skipped**.
- **Коммиты:** `63b6137`, `3c58dcb`.
- **Статус:** **TECHNICALLY ACCEPTED** (agent review); product acceptance owner.


### ARCADE-POPULARITY-001 — catalog popularity

- 30-day popularity read with cache/DB fallback, cards/detail indicator and
  `sort=popular`; Flash Developer → Flash QA → Pro Reviewer → `f211161`.
- Full **776 passed, 11 skipped**.
- Review: accepted; minor: secondary sort should be reconciled with §2.8
  (`WR ↓, id ↑`) and UI strings need i18n. Product follow-up, not infra.


### ARCADE-CATALOG-SORTS-001 / ARCADE-POPULARITY-ORDER-001 / ARCADE-I18N-UI-001

- `ARCADE-CATALOG-SORTS-001` (`3f5b16a`) — Bayesian WR, rating/votes sorts;
  accepted with minor edge-case debt.
- `ARCADE-POPULARITY-ORDER-001` (`670923f`) — exact §2.8 secondary sort
  (`WR ↓, id ↑`); accepted.
- `ARCADE-I18N-UI-001` — initially stopped by the old TOKEN_BUDGET limit;
  owner changed policy on 2026-11-21: token/cost are accounting only and no
  longer stop work. Task resumed under the new policy.
- Full gate **776 passed, 11 skipped**.


### Browser Arcade product wave — home, i18n, profile, locale badge

- `ARCADE-I18N-UI-001` (`0c56116`) — catalog UI localization through
  `ba_t`/TranslationEntry; DE/RU coverage tests; minor plural-form debt remains.
- `ARCADE-HOME-BLOCKS-001` (`f7634b7`) — real Popular/High-rated home blocks.
- `ARCADE-PROFILE-RECORDS-001` (`d330ee0`) — personal records/playtime in profile.
- `ARCADE-LOCALE-BADGE-001` (`d3aa9f9`) — localization coverage badge.
- QA/Pro Reviewer cycles completed; full gate **776 passed, 11 skipped**.
- Token/cost are now analytics only; wall-clock, task cap, retry/fingerprint and
  worktree gates remain.


### ARCADE-SEO-SITEMAP-001 — public SEO surface

- Per-language sitemap index and robots.txt; published games/genres only,
  active-language DB enumeration, localized slugs, tests; Pro Reviewer accept.
- Commit `64f1fd9`; full gate **776 passed, 11 skipped**.


### ARCADE-CATALOG-PAGINATION-001 — public catalog pagination

- 24-card pages, filter/sort-preserving links, canonical, noindex beyond page 5,
  HTMX fragment and constant query count; `824eb28`; Pro Reviewer accept.
- Full gate **776 passed, 11 skipped**.


### ARCADE-CRM-DASHBOARD-001 — CRM operational dashboard

- Replaced the CRM stub with published games, accounts, active-30d, sessions
  today, top-popular games, rating aggregate, new votes and latest backup.
- QA caught a formatting gate; retry fixed it; `4242a98`; full gate
  **776 passed, 11 skipped**.

### BA-PRODUCT-ROADMAP-001 — сверка Browser Arcade с ТЗ

- Проведена сверка кода с BA-PLAT-4.2/BA-GAME-2.2 и реестрами.
- Текущая реализация разделена на A (можно делать), B (внешние решения) и C
  (реализовано, нужна продуктовая приёмка); NOW/PROJECT_STATUS/BACKLOG
  отмечены без изменения требований.
- STOP установлен; новых задач автоматически не запускалось.
- Отчёт: `docs/foundation/BA_PRODUCT_ROADMAP_AUDIT.md`.

### ARCADE-P0/P1/P2 — implementation wave

- `ARCADE-P0-CONTRACT-CLOSURE-001` (`7c56f93`) — ADR-APPF-001: BA-GAME A,
  BA-SDK/ENV, 64 КиБ/strict unknown/`sessionId`, DB-001…008, App F,
  retention, roles/2FA/step-up, email adapter, production requirements.
- `ARCADE-P1-RATINGS-LEADERBOARD-001` (`51a08d0`) — rating UI, TOP-100,
  pagination/current-user row; `ARCADE-P1-SEO-I18N-A11Y-001` (`a167a47`) —
  JSON-LD, CLDR plural, accessibility.
- `ARCADE-P2-PIPELINE-001` (`059b7fa`) — ZIP intake/validation/import,
  SDK runtime bundle/hashes, reports/conflicts, autotest, publish/rollback.
- `ARCADE-P2-CRM-GAMES-001` (`f938315`) — staff login/2FA, inventory,
  card/version history.
- `ARCADE-P2-CRM-WIZARD-001` (`de1c975`) — upload wizard/reports/diff,
  password+TOTP step-up.
- `ARCADE-P2-CRM-ROLES-001` (`6dd54d7`) — TZ roles, least privilege, audit,
  self/last-owner lockout.
- `ARCADE-P2-MODERATION-001` (`03061c0`) — rating hide/restore, complaints,
  aggregate recalc, audit.
- `ARCADE-P2-CONTENT-ANALYTICS-001` (`11c9805`) — translations/content,
  local analytics, safe exports.
- Models: Developer/QA `deepseek-flash[1m]`; Architect/Reviewer
  `deepseek-v4-pro`; QA/Pro review per package; full fresh gate
  **917 passed, 12 skipped**.
- Product acceptance remains owner-level; external actions not performed.

### ARCADE-P3-ZIP-WORKER-INTEGRATION-001 — isolated extraction

- `021a36c` — durable `ZipExtractionJob`, worker-only extraction, source/hash
  verification, no in-process fallback.
- `270f224`, `e9f66e2`, `9017254` — Pro-review findings: abandoned-upload
  cleanup moved to writable default worker, actual-deletion accounting,
  worker mounts preserved, base runtime volume/init for staging/prod.
- Live CRM upload → `ZipExtractionJob completed`, zip-worker log
  `zip.extract`/`zip.complete`, source removed; cleanup task live.
- Full fresh gate **930 passed, 12 skipped**; Browser E2E 18 passed.
- Pro reviewer: **accept** after delta review; product acceptance external
  blockers remain. Staging live runtime NOT TESTED (missing `.env.staging`).

### BA-TOKEN-OBSERVABILITY-002 — invocation lifecycle

- **ID:** BA-TOKEN-OBSERVABILITY-002.
- **Результат:** schema v2 `invocation_started`/`invocation_finished` в
  `.autonomy/invocations.jsonl`; runner — единственный писатель lifecycle;
  `_account` сохраняет success-only state/budget; reconciliation по owner
  pid/PID reuse/boot_id; ручной `python -m autonomy.observability reconcile`;
  unknown usage — `null` + `usage_known=false`.
- **Проверки:** observability **30 passed**; autonomy subset; ruff/format/
  mypy clean; full suite **1019 tests: 1011 passed, 8 skipped, exit 0**. Реальный control
  run: success/timeout/SIGINT/invalid-model/SIGKILL+reconcile, 5 started +
  5 finished, без двойного учёта; API-error usage сохраняется.
- **Review:** `code-reviewer` **ACCEPT** после delta; исправлены by_status
  zeros, abandoned start, SIGINT pre-spawn window, manual CLI, недостающие
  тесты, ERROR_TYPES/reasoning.
- **Остаток:** usage при timeout/cancel/interrupted неизвестен; provider
  request_count/cache/invoice не коррелируются; SIGKILL child; нет ротации.
- **Отчёт:** `docs/audits/BA_TOKEN_OBSERVABILITY_002_IMPLEMENTATION_REPORT.md`.

### BA-TOKEN-EFFICIENCY-OPTIMIZATION-001 — practical context reduction

- **ID:** BA-TOKEN-EFFICIENCY-OPTIMIZATION-001.
- **Результат:** `docs/handoff/ARCHITECT_BRIEF.md`; architect читает brief +
  точечные разделы; context discipline в autonomy developer/QA/reviewer;
  `docs/runbook/ai_session_policy.md` для интерактивных/`--bg` сессий.
- **Измерение:** обязательный bundle 168 145 → 5 011 chars (−97.0 %);
  реальная пара planning calls — input 132 148 → 59 430 (−55.0 %), cost
  1.617336 → 1.205210 USD (−25.5 %), output +48.8 %, num_turns 32→39; оба
  proposal валидны (4/3 задачи). Один запуск на фазу — индикативно.
- **Ограничения:** модели/маршрутизация/budget/stop-политика не менялись;
  интерактивные сессии по-прежнему вне journal.
- **Отчёт:** `docs/audits/BA_TOKEN_EFFICIENCY_OPTIMIZATION_REPORT.md`.


### APPF-RUNTIME-REVIEW-001 delta — stale/idempotency tests

- **Результат:** `tests/js/player_race.test.mjs` — stale submit success/error,
  leaderboard/storage responses после `newSession` не пересекают границу
  сессии; same-session `Idempotency-Key` reuse и fresh key проверены;
  `tests/integration/test_migrations_check.py` — постоянный
  `makemigrations --check` guard.
- **Проверки:** `npm run test:js` 8 entries/0 failed; `npm run check:js`
  clean; migration guard 1 passed; production-код не менялся.
- **Review:** `code-reviewer` ACCEPT после reject-итерации: deferred-ответы
  были raw payload и success-guard'ы не достигались; исправлено
  Response-shaped helper'ом.
- **Остаток:** live browser E2E/staging/prod NOT TESTED; server cross-check
  strictness NOT TESTED.
- **Отчёт:** `docs/foundation/APPF-RUNTIME-REVIEW-001_DELTA_TESTS.md`.

### ARCADE-RETENTION-001 — App F retention cleanup (AI HQ)

- **Результат:** `8e42426`; daily Celery beat: GameSession finished/expired/
  aborted >30d excluding result-linked, GamePlayCredit >90d, GameImportDraft
  >7d, guest GameStorage `expires_at < now`; idempotent per-type counts.
- **Проверки:** 8 integration tests; migration guard; targeted ruff/mypy;
  QA exit 0; independent AI HQ reviewer **accept**; full suite **1028 tests:
  1020 passed, 8 skipped, exit 0**.
- **Процесс:** attempt 1 QA fail (mypy/makemigrations NOT TESTED); добавлены
  host mypy и постоянный `tests/integration/test_migrations_check.py`,
  QA-инструкция обновлена; attempt 2 pass.
- **Остаток:** no indexes on purge timestamps; concurrent result insert →
  ProtectedError/retry; live beat NOT TESTED.
- **Commit:** `8e42426`.


### ARCADE-CATALOG-SLUG-301-001 — slug history + 301 (AI HQ)

- **Результат:** `cf0936c`; `GameSlugHistory` (catalog.0011), запись старого
  slug на save Game/GameTranslation; старый URL → 301 canonical, неизвестный
  → 404; multi-change chain разрешается в текущий slug.
- **Проверки:** 5 slug tests; migration guard; catalog public/SEO 16 tests;
  ruff/mypy clean; full suite **1033 tests: 1025 passed, 8 skipped, exit 0**;
  AI HQ reviewer accept.
- **Стоимость AI HQ (journal):** developer 2.763 + QA 0.723 + reviewer 1.362
  ≈ 4.848 USD (attempt 1).
- **Остаток:** cross-language negative redirect test absent; shared fallback
  constant duplication; concurrent get_or_create race not tested.
- **Commit:** `cf0936c`.


### ARCADE-CRM-SEO-DIAGNOSTICS-001 — CRM SEO diagnostics (AI HQ)

- **Результат:** `f5474d8`; экран `/crm/seo/` + сервис диагностики:
  пустые локализованные описания, дубли title по языкам, missing alt,
  неполное покрытие переводов; per-language summary и ссылки; `GAMES_VIEW`.
- **Проверки:** 11 tests (queries/summary/screen/roles/anonymous); ruff/mypy
  clean; full suite **1044 tests: 1036 passed, 8 skipped, exit 0**;
  AI HQ reviewer accept без findings.
- **Стоимость AI HQ (journal):** $4.075 (developer+QA+reviewer, attempt 1).
- **Остаток:** large-catalog performance NOT TESTED; staging/prod NOT TESTED.
- **Commit:** `f5474d8`.


### ARCADE-SLUG-HISTORY-HARDENING-001 — slug residuals (AI HQ)

- **Результат:** `bf33191`; race-safe `get_or_create` re-fetch; общий
  `apps/catalog/constants.FALLBACK_LANGUAGE_CODE` для slug/SEO;
  cross-language negative test и concurrent-insert test.
- **Проверки:** 7 slug tests + migration guard; ruff/mypy clean; AI HQ
  reviewer accept; full suite **1046 tests: 1038 passed, 8 skipped, exit 0**.
- **Стоимость AI HQ (journal):** $1.702 (developer+QA+reviewer, attempt 1).
- **Остаток:** concurrent test мокает `get_or_create`, реальная DB-гонка
  не воспроизводилась.
- **Commit:** `bf33191`.


### ARCADE-CRM-USERS-001 — CRM customer accounts (AI HQ)

- **Результат:** `4095ed8` + security fixes; `/crm/users/` list/detail,
  search/filters, block/unblock с аудитом, delete по 7-дневному окну с
  confirm, export через `export_account_data`.
- **Security hardening:** customer scope (no staff/owner/tombstone), step-up
  для export/delete (§2.16.1), tombstone guard, current-epoch leaderboard,
  pagination 50, nosniff, CSRF-negative test.
- **Проверки:** 19 targeted tests; ruff/format/mypy clean; AI HQ code review
  accept; security-auditor conditional → delta **resolved**; full suite **1064
tests: 1056 passed, 8 skipped, exit 0**.
- **Остаток:** R-049 block не отзывает game SDK sessions; tombstone хранит
  password hash/TOTP; live HTTP/CSRF not tested.
- **Commits:** `4095ed8` + security fix commit (см. git log).


### ARCADE-CRM-TAXONOMY-001 — CRM genre/tag CRUD (AI HQ)

- **Результат:** `98b848c` + minor fixes; `/crm/genres/`, `/crm/tags/` CRUD,
  translations, delete guards, requires-translation queue, audit;
  `crm.0006` choices-only migration for new audit actions.
- **Проверки:** 9 taxonomy tests; ruff/mypy clean; AI HQ reviewer accept;
  full suite **1072 tests: 1064 passed, 8 skipped, exit 0**.
- **Minors fixed:** queue filter lowercase, genre image cleanup after commit,
  slug format validation.
- **Остаток:** rollback new image upload may orphan file; staging/prod NOT
  TESTED.
- **Commit:** `98b848c` + minor-fix commit.

### ARCADE-CRM-RATINGS-001 — ratings moderation filters (AI HQ)

- **Результат:** `c577416` + minor fixes; фильтры game/value/visibility,
  overall average и per-value distribution, hide/restore/audit сохранены.
- **Проверки:** 25 targeted tests; ruff/mypy clean; AI HQ reviewer accept;
  full suite **1075 tests: 1067 passed, 8 skipped, exit 0**.
- **Minors fixed:** пояснение области действия сводки; убрано silent
  усечение game-фильтра.
- **Остаток:** строки сверх 100 не пагинируются; staging/prod NOT TESTED.
- **Commit:** `c577416` + minor-fix commit.

### ARCADE-R049-SESSION-REVOCATION-001 — block revokes SDK sessions (AI HQ)

- **Результат:** `a9e7d2b`; `toggle_user_active` в существующей atomic-транзакции
  переводит `created`/`active` GameSession пользователя в `aborted`, обнуляет
  `ticket_hash`/`ticket_expires_at`/`binding_nonce_hash`; unblock не
  переиздаёт; audit `user.blocked`/`user.unblocked` не изменён.
- **Проверки:** 17 targeted tests (revocation, SDK activate/heartbeat/submit
  `E_SESSION_EXPIRED`, unblock no-op, concurrent submit race); migration guard;
  ruff clean; mypy — только pre-existing `referencing` stub; AI HQ reviewer
  accept; full suite **1079/1071/8**.
- **Остаток:** inverse ordering (submit до block) намеренно сохраняет finished
  result; узкая гонка create_session (advisory-lock) с revoke-сканом;
  live SDK/staging NOT TESTED.
- **Commit:** `a9e7d2b`.

### ARCADE-R049-TOMBSTONE-CREDENTIALS-001 — tombstone credential cleanup (AI HQ)

- **Результат:** `08ab9c7`; `anonymize_user` удаляет RecoveryCode/
  OwnerRecoveryCode, ставит unusable password, очищает TOTP secret/confirmed/
  counter; export payload не изменён.
- **Проверки:** 18 targeted tests, tombstone auth failures по password/TOTP/
  recovery; DB-001 session tombstone и CRM delete window; migration guard;
  ruff clean; mypy — только pre-existing stub; AI HQ reviewer accept; full
  suite **1079/1071/8**.
- **Остаток:** live HTTP/staging NOT TESTED.
- **Commit:** `08ab9c7`.

### ARCADE-ARTIFACTS-DOWNLOAD-001 — CRM artifact downloads (AI HQ)

- **Результат:** `f8c3a52` + docstring fix `91c9c0f`; staff-only скачивание
  original ZIP, runtime tree как zip, validation/autotest/import reports
  JSON/Markdown; step-up для ZIP/runtime; hash-derived пути, containment/
  symlink guards, attachment/nosniff/no-store.
- **Проверки:** 6 targeted tests (byte-exact ZIP, runtime zip, reports, 404,
  role/step-up, traversal), CRM games/wizard tests; ruff clean; mypy clean для
  нового модуля; AI HQ reviewer accept; full suite **1085/1077/8**.
- **Остаток:** R-050 TOCTOU при write-доступе к artifact root; runtime zip
  bytes не стабильны между деревьями; real nginx/volume E2E NOT TESTED.
- **Commit:** `f8c3a52`, `91c9c0f`.

### ARCADE-CRM-GAME-RECORDS-001 — CRM records/epochs tab (AI HQ)

- **Результат:** `db8a835` + docstring fix `551e73e`; read-only текущая и
  архивные таблицы рекордов в карточке игры (rank, nickname, value,
  achieved_at, trust_level), селектор эпох, пагинация 25, empty state,
  `GAMES_VIEW` guard; порядок/rank — общие с публичным leaderboard.
- **Review:** первая попытка **reject** (blocker): `achieved_at` был ISO-
  строкой, `|date` давал пустую колонку, тест проверял только context;
  retry исправил тип на datetime и добавил HTML-assert.
- **Проверки:** 5 targeted tests; ruff/mypy для изменённых модулей; AI HQ
  reviewer accept; full suite **1090/1082/8**.
- **Остаток:** live browser/staging NOT TESTED; показываются только
  `is_public=True` (осознанно).
- **Commit:** `db8a835`, `551e73e`.

### ARCADE-CATALOG-GENRE-PAGINATION-001 — genre page pagination (AI HQ)

- **Результат:** `0c4e64d`; `genre_detail` использует общий `paginate_games`/
  `pagination_query`/`canonical_url`/`should_noindex`, сохраняет sort/filters
  в ссылках, deep pages `noindex,follow`, single-page без chrome.
- **Проверки:** 5 targeted tests + catalog pagination/public regressions;
  ruff/mypy clean; AI HQ reviewer accept; full suite **1095/1087/8**.
- **Остаток:** live HTTP/nginx/staging NOT TESTED; context-key `games`
  сохранён для обратной совместимости (informational).
- **Commit:** `0c4e64d`.

### ARCADE-APPF-RACE-TESTS-001 — App F race/idempotency tests (AI HQ)

- **Результат:** `7af18bb`, test-only; 8 тестов на параллельные результаты
  (один лучший LeaderboardEntry без дублей), рейтинговые лимиты
  ≤1/24h/≤5/30d + UNIQUE(game,user), storage stale If-Match/ETag и
  конкурентный JSONB, повтор Idempotency-Key.
- **Проверки:** targeted 8/8 на main; ruff clean; миграций нет; AI HQ
  reviewer accept; full suite **1103/1095/8**.
- **Остаток:** service-level scope; HTTP/CSRF/throttle/ETag round-trip
  покрыт существующими integration-тестами; live browser/staging NOT TESTED.
- **Commit:** `7af18bb`.

### ARCADE-SESSION-RACE-001 — create_session race with block/anonymise (AI HQ)

- **Результат:** `2ac43e1`; `create_session` берёт `select_for_update` на User
  и перепроверяет `is_active` внутри транзакции; `anonymize_user` держит тот
  же User row lock. Сессия не создаётся для блокируемого/анонимизируемого
  аккаунта; R-049 закрыт в коде.
- **Review:** первая попытка вернула невалидный JSON (лишняя `]`), control
  plane корректно не принял вердикт; retry — **accept**. Reviewer отметил
  pre-existing lock-order inversion (`create_session` advisory→rows,
  `activate_session` row→advisory) — R-051, не введён этим изменением.
- **Проверки:** 2 concurrency tests (block и anonymise), 19 CRM users tests;
  full suite **1105/1097/8**.
- **Остаток:** R-051; live SDK/staging NOT TESTED.
- **Commit:** `2ac43e1`.

### ARCADE-ARTIFACTS-TOCTOU-001 — artifact download TOCTOU (AI HQ)

- **Результат:** `75d0159`; original ZIP и runtime tree открываются через
  `O_NOFOLLOW` + fstat/inode-проверку, дочерние entries — через `dir_fd`;
  symlink/path swap → `ArtifactUnavailable`; writing/reading из одного
  verified handle.
- **Проверки:** 4 новых TOCTOU-теста + 6 прежних; ruff/mypy; AI HQ reviewer
  accept; full suite **1109/1101/8**.
- **Остаток:** R-050 memory peak (файлы читаются целиком), runtime zip не
  hash-verified, real nginx/volume E2E NOT TESTED.
- **Commit:** `75d0159`.

### ARCADE-RUNTIME-JSONSCHEMA-001 — schema-driven host/SDK validation (AI HQ)

- **Результат:** `855caa1` + tooling fix `3e037c4`; per-message schema-таблицы
  и JSON-Schema-subset валидатор в `host_protocol.js`/`ba-sdk.js`,
  `E_MESSAGE_INVALID` для trusted payload-нарушений, синхронизированные
  vendored SDK; negative JS tests.
- **QA:** первая попытка fail — QA не мог запустить `npm run test:js`
  (tooling allowlist); добавлены `Bash(npm run test:js:*)` для developer/QA
  и тесты allowlist; retry — 19/19 JS tests, reviewer accept.
- **Проверки:** 19 JS tests на main; SDK contract/package tests; full suite
  **1109/1101/8**.
- **Остаток:** R-052 `myBest` mismatch, R-053 ручное зеркалирование схем,
  browser/staging E2E NOT TESTED.
- **Commit:** `855caa1`, `3e037c4`.

### ARCADE-SDK-MYBEST-001 — myBest contract fix (AI HQ)

- **Результат:** `20f379c`; host `bestOnly` отдаёт `{entries,myRank}` по
  `ba_leaderboard_data`, SDK `myBest` извлекает `{value,achievedAt}` из
  единственной entry (null при отсутствии, value=0 корректен); vendored SDK
  синхронизированы.
- **Проверки:** JS **23/23** на main (новые empty/non-empty bestOnly tests);
  full Python suite **1109/1101/8**; reviewer accept.
- **Остаток:** nickname в bestOnly entry = null (schema-legal); browser E2E
  NOT TESTED.
- **Commit:** `20f379c`.

### ARCADE-SESSION-API-CAMELCASE-001 — sessionId create response (AI HQ)

- **Результат:** `16068f4`; POST `/api/v1/sessions` отдаёт exact
  `{sessionId, ticket, expires_at}`; player.js читает только `sessionId`,
  snake_case mocks/assertions удалены; SDK уже camelCase.
- **QA/review:** QA pass после явной фиксации, что probe/Playwright E2E
  недоступен (NOT TESTED); две попытки reviewer вернули невалидный JSON
  (лишняя/пропущенная `]`), prompt ужесточён `3a91997`, задача requeued с
  attempts=0; финальный reviewer — **accept**.
- **Проверки:** JS 23/23; targeted sessions 41/41; full suite **1109/1101/8**.
- **Остаток:** probe/Playwright E2E NOT TESTED; `expires_at` snake_case и
  отсутствие alias — R-054 (осознанно).
- **Commit:** `16068f4`; tooling `3a91997`.

### ARCADE-AI-HQ-OS-SANDBOX-001 — OS-изоляция model-children

- **Первопричина:** внешний аудит P1: дочерние агенты работали под host user
  и могли читать host files/secrets, main checkout, Docker/SSH sockets.
- **Результат:** `preexec` создаёт private user+mount namespace (uid/gid map,
  tmpfs на `/run` и `/dev/shm`), затем Landlock ruleset: rw только task
  worktree + private HOME/TMPDIR; ro system paths и Node/Claude; host HOME,
  `.env`, SSH keys, чужие `/proc` и Docker socket недоступны; setup failure
  → exit 125. Runner отказывает при отсутствии Landlock (вне pytest).
  Parent orchestrator выполняет фиксированные sandbox-проверки на committed
  candidate; non-zero/timeout → retry/blocked до QA. Developer/QA не имеют
  Bash; `.git` worktree проверяется до git-операций; task id санитизируется.
- **Проверки:** autonomy/control-plane 37 passed, 1 skip (web-container без
  user namespaces); ruff/format/mypy clean (390). Host live: `claude -p` под
  sandbox rc 0; `.env` PermissionError; Docker socket FileNotFoundError.
  Security-auditor: ACCEPT f303b01, delta ACCEPT 86b21d6.
- **Остатки:** abstract AF_UNIX/netns не ограничены; собственный gitdir
  worktree не выдан ro; cross-task gitdir допускается; live unattended
  autonomy run NOT TESTED. `devcontrol` bot (`claude --bg`) вне scope.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `f303b01`, `86b21d6`, `b3f42ce`.

### ARCADE-EXTERNAL-AUDIT-2026-11-25 — ответ на P1/P2 аудит

- **Первопричина:** внешний аудит выявил: импорт мутирует live-карточку до
  publish; статический autotest проходит publish gate; `events=[]` при
  verification profile даёт heuristic_validated; pagehide может закрыть
  сессию во время in-flight submit.
- **Результат:** `V_PUBLISHED_UPDATE_BLOCKED` для
  `Game.PUBLISHED_STATUSES` + re-check под row lock; production-гейт
  `playwright=true` (rollback ранее опубликованных версий освобождён);
  `empty_event_log` → quarantine; pagehide пропускает close при pending
  submit. Draft isolation §4.1, browser runner/override, AI HQ OS sandbox и
  Redis broker isolation зафиксированы как owner-gated.
- **Проверки:** pipeline 40; pipeline+wizard 50; result 30; JS 31; полный
  suite **1250 tests: 1237 passed, 13 skipped, exit 0** (на `e136af8`);
  ruff/format/mypy clean (388). Независимые review: ACCEPT по всем фиксам;
  для import guard был reject → delta accept (hidden/archived, TOCTOU),
  для browser gate — accept → delta accept (rollback/UI). Дополнительно:
  probe_seed guard, validation-gate schedule_publish, exact eventLog
  boundary.
- **Остатки:** browser E2E не в CI; production publish без browser runner
  намеренно заблокирован; гостевой active-session cap до 30 мин при
  submit+pagehide; PB `is_public`; staging/prod live NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `1763554`, `cc9923b`, `50f9135`, `d8c5d9f`, `154de78`,
  `64d7149`, `8756e8c`, `541280a`, `4bd039c`, `e136af8`.

### ARCADE-LEADERBOARD-RANK-UNIFY-001 — общий расчёт rank

- **Первопричина:** review `ARCADE-RANK-NONPB-001` нашёл две идентичные
  реализации `_rank` — в submit-пути и в read-side queries; при будущем
  изменении tie-break они могли разойтись.
- **Результат:** формула §2.11 п.3 вынесена в
  `apps/gameplay/services/ranking.py::entry_rank`; `results.py` и
  `leaderboards/queries.py` импортируют её. Bulk `rank_annotation` оставлен
  отдельным (single-query profile/CRM). Поведение и query shape не менялись;
  циклических импортов нет.
- **Проверки:** 50 rank/leaderboard/profile/CRM-record tests; 8 leaderboard
  tests на дельте, включая полный tie-break (value + achieved_at равны →
  `user_id ASC`) и сверку `entry_rank` ↔ `annotate_rank`; полный suite
  **1236 tests: 1223 passed, 13 skipped, exit 0**; ruff/format clean (478),
  mypy clean (388). Code-reviewer: **ACCEPT**, delta **ACCEPT**.
- **Остатки:** `previous` в submit-пути не фильтруется по `is_public`
  (модерационного скрытия строк пока нет); browser E2E/staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `c7bc92e`, `40264c2`.

### ARCADE-RANK-NONPB-001 — rank при non-personal-best результате

- **Первопричина:** owner-аудит §6.7. При non-PB сабмите возвращалась
  гипотетическая позиция более слабого прогона, причём собственный лучший
  результат пользователя учитывался как «лучше». Best 100 + прогон 50 давал
  rank 2, хотя в leaderboard пользователь оставался #1.
- **Результат:** при `is_personal_best=False` rank считается по существующей
  лучшей строке пользователя (`previous.value`/`achieved_at`); при PB — по
  новому результату, как раньше. `is_record = is_personal_best and rank == 1`,
  поэтому NEW HIGH SCORE не показывается за более слабый прогон. Семантика
  совпадает с read-side `me.rank`/`myBest`.
- **Проверки:** 29 result tests; добавлены PB-not-first (rank 2, is_record
  false) и lower-is-better non-PB (rank лучшей строки); 19
  leaderboard/profile/race tests; полный suite **1236 tests: 1223 passed,
  13 skipped, exit 0**; ruff/format/mypy clean (387). Code-reviewer:
  **ACCEPT**, delta **ACCEPT**. Follow-up: `ARCADE-LEADERBOARD-RANK-UNIFY-001`
  (дублирование `_rank`, is_public-фильтр).
- **Остатки:** tie-с-собственным-лучшим тест не добавлен; дублирование
  `_rank`; `previous` без фильтра `is_public`; browser E2E/staging NOT
  TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `df8cad6`, `910f268`.

### ARCADE-EVENTLOG-BYTES-001 — байтовый лимит eventLog

- **Первопричина:** §2.12.7 требует лимит eventLog в байтах, а сериализатор
  сравнивал `len(json.dumps(...))` — длину в Python-символах. Многобайтовый
  payload мог пройти лимит по символам, превысив 2 MiB на проводе, и
  отклонялся schema-ошибкой вместо size-ошибки.
- **Результат:** сериализованный payload кодируется в UTF-8 перед проверкой.
  Дополнительно закрыт найденный review crash-path: `json.loads` принимает
  lone surrogate, а `.encode("utf-8")` бросал `UnicodeEncodeError` → 500;
  теперь serializer отдаёт структурированную ошибку `eventLog contains
  invalid Unicode`, а `validate_eventlog_semantics` возвращает её в списке
  ошибок. Тестовый payload сделан schema-валидным; добавлены surrogate-тесты
  для обеих веток.
- **Проверки:** 3 eventLog tests, foundation contracts + game results 38
  passed; полный suite **1234 tests: 1221 passed, 13 skipped, exit 0**;
  ruff/format/mypy clean (387). Code-reviewer: **ACCEPT**, delta **ACCEPT**
  (major исправлен в `0a0dbfb`).
- **Остатки:** нет тестов «ровно на границе 2 MiB» и дублирование константы
  2 MiB в serializers/contracts; HTTP-уровень lone-surrogate не
  воспроизводился E2E.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `ea47229`, `0a0dbfb`.

### ARCADE-SUBMIT-RESTART-001 — гонка submit и перезапуска игры

- **Первопричина:** игра могла запросить новую сессию, пока результат
  предыдущей ещё отправлялся. `newSession` сразу закрывал старую сессию,
  поэтому поздний результат получал `E_SESSION_EXPIRED` и очки терялись;
  два быстрых перезапуска могли дважды закрыть одну сессию.
- **Результат:** сабмиты одной сессии сериализуются через promise-chain с
  общим `Idempotency-Key`; `newSession`/`exit` ждут завершения всех
  сабмитов (с перепроверкой chain, если новый submit пришёл во время
  ожидания) и только затем закрывают сессию/создают новую; перезапуски
  сериализуются через `sessionSwitch`. Каждая API-попытка ограничена
  `AbortSignal.timeout(10s)`, чтобы зависшая сеть не блокировала restart
  навсегда. Старые leaderboard/storage-ответы по-прежнему не пересекают
  границу сессии.
- **Проверки:** обновлённый `player_race` пиннит: второй submit ждёт первый;
  `newSession` не закрывает старую и не создаёт новую сессию до settle
  обоих сабмитов; ключ идемпотентности переиспользуется; stale
  leaderboard/storage не публикуются. JS **31/31**, `check:js` clean,
  player contract 4 passed. Code-reviewer: **ACCEPT**; minor-1 (timeout)
  исправлен в `a81ec48`.
- **Остатки:** `ARCADE-SUBMIT-RESTART-HARDENING-001` — exit во время
  pending newSession (лишняя сессия), нет тестов на exit/два restart/
  поздний submit, молчаливый дроп граничного submit, `exited` state
  недостижим; реальный browser E2E и staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `24d9979`, `a81ec48`.

### ARCADE-RATINGS-NIGHTLY-001 — ночной пересчёт агрегатов оценок

- **Первопричина:** ТЗ §2.9 требует пересчёта агрегатов по изменению голосов
  и ночной задачей; transition-хуки лечили только свои пути, а прямые
  изменения `is_valid`/`is_active` (admin/queryset) оставляли дрейф.
- **Результат:** `recalculate_all` пересчитывает union голосов и
  существующих агрегатов, по возрастанию pk, одной транзакцией и одним
  advisory lock на игру; при совпадении всех пяти полей запись не делается
  (`recalculated_at` не двигается). Dry-run не берёт локов и ничего не
  пишет; ошибка одной игры логируется с `game_id` и не прерывает остальные,
  `SoftTimeLimitExceeded` пробрасывается. Добавлены дневная beat-задача
  `ratings-nightly-recalc` (acks_late, 2400/3000) и команда
  `recalculate_ratings --dry-run --limit N`; при `failed>0` — ненулевой
  exit.
- **Проверки:** 12 nightly tests (direct is_valid/is_active drift, zeroing,
  union, failure isolation, pk order, beat/annotations, dry-run без
  lock/записи, soft limit, команда); полный suite **1230 tests: 1217
  passed, 13 skipped, exit 0**; ruff/format/mypy clean (387);
  `makemigrations --check` — no changes. Code-reviewer: **ACCEPT**, delta
  **ACCEPT**; nit N1 исправлен отдельным тестом.
- **Остатки:** `--limit` без offset (M1), 6 запросов на игру (M3), при
  soft-timeout остаток ждёт следующего beat через 24 ч (M4), нет теста
  границы батча 200 (M5); live beat/worker NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; plan — `architect`,
  review — `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `006aaca`, `b24ff78`, `4c5dd02`.

### ARCADE-ZIP-WORKER-SECRETS-001 — минимальный env для zip-worker

- **Первопричина:** изолированный zip-worker, разбирающий недоверенные
  архивы, получал полный `.env`: БД, почту, S3, backup- и signing-секреты.
- **Результат:** `env_file` удалён из base/staging; воркеру передаются ровно
  13 не-секретных переменных: `DJANGO_SETTINGS_MODULE`,
  `CELERY_BROKER_URL`, `RUN_MIGRATIONS`, `RUN_COLLECTSTATIC`, 4 переменные
  квоты и 5 worker-side лимитов/TTL. Значения интерполируются из
  `.env`/`.env.staging`, поэтому web и worker используют один брокер и
  одинаковые лимиты; staging-оверлей больше не монтирует `.env.staging` в
  воркер. Пустой `SECRET_KEY` в воркере fail-loud при будущем обращении, но
  zip-задачи его не читают.
- **Проверки:** 11 compose tests (exact allowlist, отсутствие secret-имён,
  паритет квоты, defaults vs `base.py`, overlay non-widening, prod-пин);
  полный suite **1218 tests: 1205 passed, 13 skipped, exit 0**; ruff/format/
  mypy clean (384). Security-auditor: **ACCEPT**, M2 закрыт отдельным
  ассертом. Live dev: worker healthy, env — только allowlist + системные
  переменные, broker URL hash совпал с web, benign probe ZIP прошёл
  web→Redis→zip-worker→COMPLETED.json, db/cache DNS недоступны; артефакты
  удалены.
- **Остатки:** M1 dev-lite монтирует весь репозиторий `.:/app:ro` (dev-only;
  режимы файлов не проверены из-за guard'а, по генераторам 600/640);
  M3 `SECRET_KEY=""`; M4 пароль брокера при будущем requirepass; M5 Sentry
  из zip-worker не отправляется; live staging/prod NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; plan — `architect`,
  review — `security-auditor` (`deepseek-v4-pro`, text-only).
- **Commit:** `1c19af5`, `d90af22`, `1cbbec3`.

### ARCADE-TEST-DB-SEED-001 — reseed всех i18n seed-миграций

- **Первопричина:** после `django_db(transaction=True)` pytest-django делает
  flush; fixture `tests/conftest.py` восстанавливал только i18n 0002/0003,
  поэтому строки 0004-0012 отсутствовали в reuse-DB прогоне и публичные
  страницы падали (воспроизведено в `test_home_blocks.py`).
- **Результат:** seed-модули собираются динамически из
  `apps/i18n/migrations/[0-9]*_seed_*.py` в порядке миграций; вызывается
  `seed_languages`/`seed_strings`; reseed перед transaction-тестом и после
  teardown. Пустой glob или модуль без известной функции теперь даёт
  RuntimeError (fail-loud), а не тихий no-op.
- **Проверки:** полный suite **1214 tests: 1201 passed, 13 skipped, exit 0**
  на reuse-DB (13:00) без `--create-db`; targeted transaction+home — 4
  passed; ruff/format/mypy clean. Code-reviewer: **ACCEPT**, delta
  **ACCEPT**. Один редкий step-up флейк в moderation наблюдался однократно,
  не воспроизвёлся (10 одиночных, 3 файловых, 2 полных прогона).
- **Остатки:** прерывание сразу после flush до teardown-reseed оставляет
  reuse-DB пустой до следующего transaction-прогона; step-up флейк не
  доказан и не исправлялся; test-only.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `8e5f507`, `995f5d2`.

### ARCADE-RUNTIME-ORPHAN-001 — TTL-очистка runtime без ссылок

- **Первопричина:** опубликованные runtime-каталоги не удалялись никогда;
  неудачные импорты и заменённые версии накапливались на `runtime_data`
  без ссылки `GameVersion`.
- **Результат:** `cleanup_orphan_runtimes` сканирует `<hash>/` и
  `host_label/<hash>/`, пропускает symlink, не-hash имена, каталоги моложе
  `ZIP_RUNTIME_ORPHAN_TTL_SECONDS` (default 24 ч), ошибки stat/rmtree и
  хэши, на которые ссылается `GameVersion`; логирует
  `pipeline.runtime_orphan_removed`. Beat-задача раз в сутки (acks_late,
  reject_on_worker_lost, limits 240/300). Default worker получил rw
  `runtime_data` и `ZIP_PUBLIC_RUNTIME_ROOT=/app/runtime` — без этого
  cleanup был no-op; compose-тест это фиксирует.
- **Проверки:** 4 теста (referenced/expired/fresh/symlink/flat,
  идемпотентность, beat/task, missing/symlink root); полный suite
  **1214 tests: 1201 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean (383). Code-reviewer: **reject → delta accept**.
  Live: worker пересоздан, aged orphan удалён, событие в логе.
- **Остатки:** live beat/staging NOT TESTED; referenced-protection только
  unit-тестами (dev-БД без `GameVersion`); TTL не per-game. §5.5 закрыт.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `34f237f`.

### ARCADE-ZIP-CONCURRENT-IMPORT-001 — гонка импорта одной игры

- **Первопричина:** два одновременных импорта нового `technical_id` оба
  создавали карточку; проигравший получал `IntegrityError`, который
  ошибочно классифицировался как конфликт semver; параллельная публикация
  идентичного runtime могла проиграть rename-гонку и отклонить импорт.
- **Результат:** `_persist` первым делом берёт
  `pg_advisory_xact_lock` по lowercased `technical_id`, затем повторно
  читает `Game` под `select_for_update` и при необходимости усыновляет
  карточку, созданную параллельным импортом (`created`/`updated`
  пересчитываются). `IntegrityError` с constraint
  `catalog_game_technical_id_key` репортится как `V_ID_CONFLICT`, остальные
  — `V_VERSION_DUP`. `store_runtime` при проигранной rename-гонке проверяет
  хэш существующего target и возвращает идентичный бандл, иначе оставляет
  ошибку.
- **Проверки:** реальный двухпоточный импорт (ровно одна Game/Version,
  статусы created+duplicate), spy на вызов lock, adoption-тест,
  constraint-классификация, forced rename-race и tampered-target тесты;
  полный suite **1210 tests: 1197 passed, 13 skipped, exit 0** на свежей
  БД; ruff/format/mypy clean (383). Code-reviewer: **reject → delta
  accept** после добавления реальных race-тестов.
- **Остатки:** orphan runtime закрыт в `ARCADE-RUNTIME-ORPHAN-001`
  (`34f237f`); error-code
  асимметрия rename-ветки (X_ARTIFACT_IO vs UNSAFE/CONFLICT); отчёт может
  содержать I_IMPORT_CREATED после rollback (cosmetic); threaded-тест без
  barrier (совпадает с принятым App F harness); `manifest["id"]` vs get;
  live staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `03aaf0f`.

### ARCADE-ZIP-JOB-REAPER-001 — reaper зависших extraction jobs

- **Первопричина:** падение web/worker оставляло `ZipExtractionJob` в
  RUNNING навсегда: CRM показывал вечный активный импорт, а cleanup
  продолжал защищать его файлы.
- **Результат:** `reap_stale_extraction_jobs` идемпотентно переводит
  RUNNING-задания старше `ZIP_JOB_STALE_SECONDS` (по умолчанию 600 s;
  fallback на `created_at` при пустом `started_at`) в TIMEOUT с
  `X_JOB_STALE`, `finished_at`/`updated_at`; UPDATE защищён
  `status=RUNNING`. Beat-задача `reap_stale_zip_jobs` каждые 5 минут с
  time limits 240/300; позднее завершение web-импорта остаётся
  авторитетным и перезаписывает timeout.
- **Проверки:** 3 reaper tests (stale/recent/exact-TTL/null-started,
  terminal/queued не трогаются, идемпотентность, task body, beat entry);
  полный suite **1203 tests: 1190 passed, 13 skipped, exit 0** на свежей
  БД; ruff/format/mypy clean (383). Code-reviewer: **accept** после delta.
- **Остатки:** beat работает только при включённом profile `beat`
  (операционно); нет CANCEL-маркера (bounded deadline/hard limit/cleanup);
  draft остаётся `uploaded` до 7-дневного purge; инвариант
  `ZIP_JOB_STALE_SECONDS > wait+deadline` не проверяется на старте; запрос
  использует status-индекс (OR не идеален, но RUNNING-набор мал); новый env
  не внесён в BA-ENV (owner-контракт); live beat NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `code-reviewer` (`deepseek-v4-pro`, text-only).
- **Commit:** `1687517`.

### ARCADE-EMAIL-RESET-INVALIDATION-001 — reset-токены при смене email

- **Первопричина:** password-reset токен, выданный на старый адрес, оставался
  действительным после смены/удаления email; confirm не сверял текущий
  адрес с email токена, а неактивный аккаунт мог использовать токен.
- **Результат:** смена email инвалидирует `PASSWORD_RESET` и
  `EMAIL_VERIFY` в той же транзакции, что и запись `EmailAddress`; удаление
  email делает delete+invalidate атомарно. Confirm после consume проверяет,
  что у пользователя есть verified-адрес, совпадающий с email токена
  (casefold), и что аккаунт активен; иначе нейтральный redirect без смены
  пароля. `password_reset_token_valid/user` требуют `is_active`.
- **Проверки:** 25 `test_accounts` (смена/удаление инвалидируют токен,
  старый пароль остаётся; confirm-mismatch с живым токеном; полный reset
  flow); полный suite **1200 tests: 1187 passed, 13 skipped, exit 0** на
  свежей БД; ruff/format/mypy clean (382). Security-auditor: **accept**
  после delta; submission-order race признан линеаризуемым и не
  блокирующим.
- **Остатки:** `ARCADE-EMAIL-RESET-RACE-001` (строгий submission-order
  race; фикс требует единого lock order, риск AB-BA); timing-oracle
  `password_reset_request` (pre-existing); single-address assumption;
  inactive-token остаётся unused и оживает после reactivation (consistent
  runtime gate); live staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `security-auditor` (`deepseek-v4-pro`, text-only).
- **Commit:** `26d8075`.

### ARCADE-RESTORE-CHECK-001 — проверка восстановления дампа

- **Первопричина:** restore-check считал только число таблиц в `public` и
  мог объявить SUCCESS для пустого/повреждённого/неполного дампа; SHA-256
  дампа и обязательные таблицы не проверялись.
- **Результат:** отклоняются отсутствующий, пустой (0 байт) и недоступный
  дамп; SHA-256 сверяется с успешным `BackupRun` до любых операций с БД и
  повторно после `pg_restore`; DROP выполняется с `WITH (FORCE)`; после
  restore проверяются непустой `public`, наличие всех `REQUIRED_TABLES`
  (`django_migrations`, accounts/catalog/gameplay/crm core) и непустая
  `django_migrations`. В `BackupRun.meta` сохраняются путь, id полного
  прогона, SHA-256, `table_count`, `required_tables`, `migration_count`;
  нечисловой ответ SQL — ошибка. Pre-flight OSError завершает run как
  failed, а не оставляет RUNNING.
- **Проверки:** 22 unit restore-check (success metadata, default selection,
  missing/mismatched hash, empty dump, missing tables/migrations,
  unparseable SQL, pre-flight OSError, dump changed during restore); полный
  suite **1197 tests: 1184 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean (382). **Реальный restore на dev** с текущим кодом:
  `OK verified_at=2026-11-25 01:42:13`, meta 44 таблицы / 42 миграции /
  10 обязательных, temp DB удалена. Security-auditor: **accept** после
  delta (SHA before/after, OSError, DROP FORCE, runbook).
- **Остатки:** swap A→B→A вокруг pg_restore всё ещё обходит post-hash
  (staff-level FS; закрытие — передать `/proc/self/fd/N`); нет
  advisory-lock между одновременными restore-check (видимый spurious
  failure, не false SUCCESS); проверка структурная, не построчная;
  приложение работает ролью-суперюзером — owner-gated по §5.4; file-level
  noqa S608; staging/production restore NOT TESTED; cron/restore-check
  использует baked image, для нового кода нужен rebuild образа (ops).
- **Модели:** реализация — `deepseek-flash[1m]`; review —
  `security-auditor` (`deepseek-v4-pro`, text-only).
- **Commit:** `cdb567a`.

### ARCADE-CONTENT-LENGTH-001 — malformed Content-Length → 400

- **Первопричина:** `SessionResultView` парсил `CONTENT_LENGTH` через
  незащищённый `int()`, поэтому нечисловое/отрицательное значение давало
  500 вместо клиентской ошибки.
- **Результат:** `_content_length` трактует отсутствующий/пустой заголовок
  как 0, нечисловой/отрицательный — `None` → 400 `E_INVALID_REQUEST`;
  превышение лимита остаётся 413 `E_PAYLOAD_TOO_LARGE`. Except-кортеж
  parenthesized с `# fmt: skip`, чтобы форматтер не переписал его в
  PEP 758-форму.
- **Проверки:** unit-тесты границ (missing/empty/0/MAX/5000 digits,
  non-numeric, negative, oversized 413) + dispatch-level интеграционный
  тест с authenticated/CSRF запросом к реальному result-маршруту;
  полный suite **1188 tests: 1175 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean (382). Code-reviewer: **reject → delta accept**
  (ложная syntax-находка опровергнута, dispatch-тест добавлен).
- **Остатки:** `int()` остаётся лояльным к пробелам/`+`/подчёркиваниям/
  unicode-цифрам (как Django/DRF), не 500; chunked/без Content-Length
  отклоняется DRF (pre-existing); 413 через dispatch не тестировался
  (CSRF парсит body; 413 покрыт view-level).
- **Модели:** реализация — `deepseek-flash[1m]`; review — `code-reviewer`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `ab62a7d`; test-flake fix `116efbd`.

### ARCADE-RATINGS-BLOCK-001 — оценки заблокированных исключаются сразу

- **Первопричина:** агрегаты оценок фильтруют `user__is_active=True` при
  пересчёте, но block/unblock не пересчитывали затронутые игры; голос
  заблокированного оставался в денормализованном агрегате до следующего
  голоса/ночной задачи. `vote()` проверял `is_active` только вне транзакции.
- **Результат:** `recalculate_user_ratings(user)` пересчитывает все игры
  пользователя в детерминированном порядке `game_id` (advisory locks
  берутся по возрастанию, multi-game deadlock исключён); helper вызывается
  при block/unblock, staff activation/deactivation и удалении аккаунта.
  `vote()` внутри транзакции берёт User row lock и повторно проверяет
  `is_active` до advisory lock, поэтому block, закоммиченный после быстрой
  проверки, всё равно отклоняет голос. Голоса остаются в БД и возвращаются
  при unblock.
- **Проверки:** 5 `test_ratings_block` (немедленное исключение/восстановление,
  детерминированный порядок на non-monotonic UUID, stale-active отказ,
  unblock не-голосовавшего, recalculate-фильтр); 30 related CRM/ratings;
  полный suite **1183 tests: 1170 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean (382). Security-auditor: **accept** после delta;
  ordering-тест усилен non-monotonic UUIDv4.
- **Остатки:** thread-based block-vs-vote race test отложен из-за
  `ARCADE-TEST-DB-SEED-001`; ночная задача/backfill для уже существующих
  заблокированных и дрейфа — `ARCADE-RATINGS-NIGHTLY-001`; тяжёлый
  multi-game block делает O(votes) запросов под lock (редкая staff-
  операция); session-domain `activate_session`/`heartbeat` is_active
  остаётся отдельным residual; live staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `766029e`.

### ARCADE-CRM-BLOCK-IDEMPOTENT-001 — явные block/unblock

- **Первопричина:** маршруты `/block/` и `/unblock/` вызывали один toggle;
  повторный block разблокировал аккаунт, а устаревшая форма могла изменить
  состояние в противоположную сторону.
- **Результат:** `_set_user_active` под `select_for_update` User выставляет
  запрошенное состояние; повторный block/unblock — no-op (`changed=False`,
  без audit и без повторного отзыва сессий), реальный переход пишет прежний
  `USER_BLOCKED`/`USER_UNBLOCKED` audit, отзывает SDK-сессии/билеты при
  block и сохраняет tombstone/self guards. Detail POST принимает только
  явные `block`/`unblock`/`delete`; маршруты `toggle/` и `toggle-block/`
  удалены.
- **Проверки:** 27 `test_crm_users` (идемпотентность, ровно один audit,
  authentication flip, tombstone, block-vs-submit/anonymise/storage/
  create-session races); полный suite **1178 tests: 1165 passed, 13 skipped,
  exit 0** на свежей БД (прогон занял ~65 мин из-за нагрузки); ruff/format/
  mypy clean (382). Security-auditor **accept**, только informational/minor.
- **Остатки:** оценки заблокированных не исключаются из денормализованного
  агрегата немедленно (только фильтр чтения/ночной пересчёт) — следующая
  задача `ARCADE-RATINGS-BLOCK-001`; no-op block не повторяет revoke
  (теоретическое legacy-окно); `activate_session`/`heartbeat` не
  перепроверяют `is_active` под lock (legacy-окно, отдельный срез);
  сообщение tombstone для block сформулировано как «разблокировать»;
  unblock не входит в 403/CSRF матрицу тестов; step-up не требуется по
  §2.16.1. Live staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `88c2a64`.

### ARCADE-ROLLBACK-SAFE-001 — безопасный rollback и история публикаций

- **Первопричина:** `rollback_version` переключал `current_version` на
  произвольную версию и выставлял статус `published`, обходя validation,
  autotest и проверку score rules; история фактических публикаций
  отсутствовала (audit писал только CRM-view).
- **Результат:** `publish_version` и `rollback_version` пишут append-only
  `AdminAuditLog` в той же транзакции, что и переключение, с actor/IP и
  before/after; повторных audit-записей из CRM больше нет. Rollback требует:
  target ранее публиковался (история), validation blockers = 0,
  autotest passed, score direction/schemaVersion совпадают с фактической
  текущей опубликованной версией (manifest, не import-time поля `Game`);
  статус игры — published/hidden/archived, причём статус не меняется
  (hidden/archived не перепубликуются), draft/review отклоняются. Ошибки —
  `V_NOT_PUBLISHED`, `V_GAME_NOT_PUBLISHED`, `V_SCORE_RULES_CHANGED`,
  `V_VALIDATION_BLOCKED`, `V_AUTOTEST_FAILED`.
- **Проверки:** 12 rollback tests (never-published, blockers, autotest,
  score rules включая import-time mutation, hidden/archived, draft/review,
  foreign game, string schemaVersion) + обновлённые CRM audit/step-up тесты;
  полный suite **1177 tests: 1164 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean (382). Security-auditor: **reject → delta accept**;
  ложная syntax-находка (PEP 758) опровергнута `ast.parse` и реальным
  импортом на Python 3.14.10.
- **Остатки:** concurrency publish-vs-rollback test заблокирован
  `ARCADE-TEST-DB-SEED-001` (row locking корректен, static review); аудит
  публикаций до появления CRM-аудита (и dev `probe_seed`) не даёт истории —
  rollback консервативно блокируется; будущий scheduled-publish task обязан
  вызывать `publish_version`; смена score rules требует owner-решения об
  эпохе (сейчас блокируется); live staging NOT TESTED. Один полный прогон
  упал 1165 errors из-за `DuplicateDatabase`/`ObjectInUse` после
  остановленного предыдущего прогона — после очистки сессий gate зелёный.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only), reject + delta accept.
- **Commit:** `ecfb419`.

### ARCADE-REGISTRATION-LIMITS-001 — device + IP registration limits

- **Первопричина:** регистрация ограничивалась 3/сутки только по IP: это
  блокировало общий NAT/CGNAT и не соответствовало Приложению E (3/сутки на
  устройство + 30/сутки на IP). Проверка не была атомарной на реальном Redis.
- **Результат:** `registration_attempt(device, ip)` резервирует device
  (3/сутки) и IP (30/сутки); device key — хэш CSRF-cookie с fallback
  `nocookie:<normalized IP>`; слоты возвращаются при невалидной форме/ошибке
  сохранения и сохраняются при успехе. IPv6 /64 и IPv4-mapped collapse
  применяются к device/IP ключам.
- **Находка review (блокирующая, исправлена):** throttle-кэш использовал
  pickle-сериализатор django-redis, поэтому INCR на реальном Redis падал в
  неатомарный GET/SET и конкурентный burst превышал IP-лимит. Добавлен
  `SERIALIZER: django_redis.serializers.json.JSONSerializer`; это также
  закрывает real-Redis неатомарность пакета `de08292`. `ConnectionInterrupted`
  включён в fail-closed; добавлен real-Redis тест (29 seed + 20 потоков →
  ровно один allowed) и view-lifecycle тесты reserve/release.
- **Проверки:** 49 targeted (device/IP, IPv6 /64, IPv4-mapped, release/keep,
  fail-closed с реальным типом исключения, real-Redis atomicity); полный
  suite **1166 tests: 1153 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean (382). Security-auditor: **reject → delta accept**.
- **Остатки / owner:** device key через CSRF ротируется при login —
  фактический device-лимит ~1/token-cycle, cookie clearing обходится;
  binding-контроль — атомарный IP 30/сутки. Appendix E требует challenge
  после 3 и жёсткий блок 100 — не реализованы (owner O4), сейчас hard 30;
  denied attempts сохраняют слоты, поэтому burst может временно блокировать
  NAT; release get/decr TOCTOU; production trusted-proxy allowlist;
  signed device cookie требует cookie-policy/legal — **OWNER APPROVAL
  REQUIRED**. Live load/staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only), reject + delta accept.
- **Commit:** `bbfdcaf`.

### ARCADE-AUTH-THROTTLE-001 — атомарные account limits, fail-closed

- **Первопричина:** счётчики входа/2FA/восстановления жили в общем
  allkeys-lru cache; проверка лимита выполнялась до записи неудачи, поэтому
  параллельные попытки могли превысить лимит; при отказе Redis счётчики
  fail-open. Регистрация ограничивалась только IP, IPv6 не агрегировался.
- **Результат:** счётчики переведены в выделенный `throttle` (noeviction) с
  socket timeouts 1 s. `login_attempt`/`two_factor_attempt` атомарно
  резервируют попытку до Argon2 (5/15 мин, 10/15 мин на аккаунт); успех
  очищает аккаунтный счётчик; IP считает только неудачи (60/15, 30/15).
  Password reset — 3/ч на аккаунт + 20/ч на IP, каждый запрос. Регистрация
  резервирует слот 3/сутки на IP и возвращает его при невалидной форме или
  ошибке сохранения. Auth и complaints fail-closed (нейтральный 503 / 429
  `E_RATE_LIMIT`), публичные игровые лимиты остаются fail-open. IPv6 /64
  вынесен в `apps/core/net.py`; reset-бакет использует `casefold`; неудачный
  owner-recovery пишет `EVENT_2FA_FAILED`.
- **Проверки:** 43 targeted (20-поточный login cap, IPv6 /64, 2FA/reset
  IP-лимиты, release, fail-closed формы/complaints); полный suite
  **1159 tests: 1146 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean (382 файла). Security-auditor: initial **accept**,
  delta **accept**, новых обходов нет.
- **Остатки:** account-lockout DoS — свойство выбранной политики (5 попыток
  могут временно заблокировать известный логин); IP-failure счётчики
  неатомарны (кратковременный overshoot при burst); TTL-repair через
  best-effort delete, без Lua; malformed 2FA не увеличивает IP-failures;
  shared unknown-IP bucket только при misconfigured deployment; device key
  регистрации — `ARCADE-REGISTRATION-LIMITS-001`; challenge O4; live
  Redis/load/staging NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only), два прохода.
- **Commit:** `de08292`.

### ARCADE-THROTTLE-001 — отдельные session scopes и IP-лимиты

- **Первопричина:** create, activate и close использовали общий scope
  `sessions` (30/час), поэтому активация и закрытие расходовали лимит
  создания; results не имел вторичного IP-лимита; complaints ограничивались
  20/сутки на субъект, что не соответствовало Приложению E и допускало
  rotation гостевых identity.
- **Результат:** create — `sessions` 30/ч + guest IP 600/ч; activate/close —
  отдельные subject-бакеты 30/ч (ставка Приложения E для создания, 1:1 к
  созданным сессиям); results — subject 60/ч + IP 1200/ч; complaints —
  5/сутки subject + 30/сутки IP. IP-ключи используют `_client_ip` (IPv6 /64
  и IPv4-mapped).
- **Проверки:** 9 targeted (separate buckets в обе стороны, results IP,
  report subject/IP); полный suite **1147 tests: 1134 passed, 13 skipped,
  exit 0** на свежей БД; ruff/format/mypy clean. Security-auditor review
  **accept**, блокирующих замечаний нет.
- **Остатки:** authenticated users освобождены от `sessions_ip`
  (pre-existing, решение владельца/challenge); heartbeat bucket по URL
  session_id (pre-existing, invalid-id flood); reports fail-open при отказе
  throttle-Redis (закрыть в ARCADE-AUTH-THROTTLE-001); нет socket timeouts
  у throttle cache; challenge в Приложении E не реализован (owner O4);
  DRF list-счётчики неатомарны (небольшой overshoot). Live Redis/NAT/staging
  NOT TESTED.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `b953419`.

### ARCADE-RESULT-VERIFICATION-001 — missing eventLog/seed quarantine

- **Результат:** при непустом verification profile отсутствие `eventLog`
  (flag `missing_event_log`) или непустого `seed` (`missing_seed`) даёт
  quarantined verdict и исключает LeaderboardEntry; пустой seed больше не
  превращается в seed mismatch, а идёт в quarantine. `_profile` игнорирует
  пустой manifest-profile, не маскируя game-level profile.
- **Проверки:** 25 result tests (missing log/seed, blank seed, valid path);
  полный suite **1144 tests: 1131 passed, 13 skipped, exit 0** на свежей БД;
  ruff/format/mypy clean; security-auditor accept с minor, minor и delta
  (blank seed, empty-profile precedence) подтверждены повторным review.
- **Остаток:** heuristic baseline допускает пустой `events` при совпадающем
  seed; live staging NOT TESTED. Первый reuse-DB прогон дал 20
  translation-seed failures — тестовая БД, не код (см. PROJECT_STATUS §0.37).
- **Модели:** реализация — `deepseek-flash[1m]`; review — `security-auditor`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `1fc0e97`.

### ARCADE-SESSION-LIFECYCLE-001 — abandoned ACTIVE sessions

- **Результат:** `7da168a`; `_is_stale`/`_expire_locked`; lazy expiry in
  create/activate under advisory lock; two-phase session-row locks before
  play-credit; 5-min beat task `expire_stale_sessions`; popularity credit
  idempotent.
- **Проверки:** 46 session tests incl. create-sweep vs beat-task race with
  `credited_ms=20_000`; ruff/mypy clean; reviewer accept after lock-cycle fix;
  full suite **1137/1129/8**.
- **Остаток:** live beat/Redis, staging NOT TESTED; fixed `current` midnight
  bucketing negligible.

### ARCADE-SESSION-PLAY-001 — no session on GET /play

- **Результат:** `35ae98f`; GET renders shell only (CSRF/runtime base, no
  session/`ba_anon`/context/ticket); player.js creates+activates via existing
  API, then creates HostBridge and sets iframe src with `&s=`; create error
  visible in `player-status`; e2e waits for async src.
- **Проверки:** play tests 3/3; JS 31/31; native reviewer reject → e2e fix →
  accept; full suite **1137/1129/8**.
- **Остаток:** real Playwright E2E/staging NOT TESTED.

### ARCADE-SESSION-HEARTBEAT-SUBMIT-001 — final heartbeat

- **Результат:** `f7a3779`; final heartbeat awaited before result; 410
  surfaces immediately; transient failure still attempts result; Idempotency-
  Key unchanged.
- **Проверки:** JS 31/31 incl. transient/expired branches; reviewer accept.

### ARCADE-SESSION-PAGEHIDE-001 — close on pagehide

- **Результат:** pagehide `fetch(..., keepalive:true)` с `X-CSRFToken`;
  sendBeacon оставлен fallback без fetch (form CSRF не принимается close API);
  close идемпотентен.
- **Проверки:** JS 31/31; reviewer delta accept; full suite **1137/1129/8**.
- **Остаток:** browser may kill page without pagehide; live E2E NOT TESTED.
- **Commit:** `cb92702`.

### AI-HQ-CI-001 — CI quality gate restoration

- **Результат:** `a0aa34b`; добавлен `redis-throttle` service и
  `REDIS_THROTTLE_URL`, ruff/mypy охватывают `autonomy/` и `scripts/`,
  FakeRunner возвращает обязательный `self_check`, sandbox-copy тест
  соответствует allowlist, добавлен отдельный diagnostic coverage step с
  `COVERAGE_FILE=.coverage.autonomy`.
- **Проверки:** 38 affected tests; mypy 381 файл; ruff clean; autonomy/
  devcontrol coverage 73 %.
- **Review:** code-reviewer **accept** + delta accept.
- **Остаток:** фактический GitHub Actions run **NOT VERIFIED** — в среде нет
  `gh`/токена; YAML разобран, локальные эквивалентные проверки зелёные.
- **Commit:** `a0aa34b`.

### AI-HQ-A1 — trusted sandbox-only agent checks

- **Результат:** `1f46062`; удалены host pytest/mypy/ruff/npm из allowlist
  developer/QA, оставлены пять точных команд trusted main-checkout
  sandbox runner (без `:*`); `--source-root` принимает только linked
  worktree, привязан к `BA_TASK_WORKTREE`, проверяет `.git`-файл/gitdir;
  JS — node-only read-only sandbox; `_changed_files` берёт коммитимый набор
  из Git; `PROTECTED_PARTS` закрывает контрольную плоскость и host-exec
  поверхности; reviewer лишён Bash.
- **Security review:** три раунда; blocker wildcard-чейнинга, host-exec
  поверхности и SyntaxError устранены; финальный verdict — **accept**.
- **Проверки:** 69 affected tests; JS 26/26; source-root smoke 41/41; full
  suite **1130/1122/8, exit 0**.
- **Остаток:** R-040 (OS-sandbox), полный suite вместо targeted,
  продуктовый `apps/` в web-контейнере, динамическая exact-match семантика
  CLI не проверена.
- **Commit:** `1f46062`.

### AI-HQ-A2 — immutable candidate QA and strict verdicts

- **Результат:** `45a69f1`; candidate commit создаётся до QA и записывается в
  state; QA — в отдельном чистом worktree на точном SHA, без права
  редактирования; reviewer получает полный diff; `_reviewer_verdict`/
  `_qa_passed` строгие (malformed/prose/truncated → reject); коммитимый набор
  из Git, каждый путь через `_safe_file`; merge только после QA pass и
  reviewer accept; все failure-пути удаляют оба worktree.
- **Проверки:** 23 affected tests; QA SHA/clean/separate, malformed reviewer
  never merges; full suite **1132/1124/8**; security-auditor accept.
- **Остаток:** QA/reviewer model trust, очень большой diff может исчерпать
  argv/context (fail-closed), R-040.
- **Commit:** `45a69f1`.

### ARCADE-ARTIFACTS-STREAMING-001 — artifact streaming + ZIP hash (AI HQ)

- **Результат:** `8d22aee` + fixes `167ece6`; original ZIP SHA-256 проверяется
  до отдачи и стримится bounded-chunk из verified fd; runtime zip — temp-file
  spool и FileResponse; corrupted package → 404 без частичного тела; spool
  закрывается на любом исключении; удалён неиспользуемый буферный helper.
- **Проверки:** 13 targeted artifact tests (chunked read, corrupted package,
  spool, symlink/path-swap); ruff/mypy clean; reviewer accept; full suite
  **1112/1104/8**.
- **Остаток:** R-050 double-read in-place swap, runtime zip не hash-verified,
  real nginx/volume E2E NOT TESTED.
- **Commit:** `8d22aee`, `167ece6`.

### ARCADE-RUNTIME-SCHEMA-SINGLE-SOURCE-001 — generated host schemas (AI HQ)

- **Результат:** `f9a75d4` + `d1c4e6f`; host registry генерируется из
  `schemas/messages/*.json` с flatten `$ref`/`allOf`; parity test ловит drift;
  generator падает на неподдерживаемых keywords. DRAFT-схемы уточнены
  (limit enum, maxLength) — R-055.
- **Проверки:** JS 23/23; registry tests 4/4; `generate_host_schemas.py
  --check`; full suite **1113/1105/8**.
- **Остаток:** `npm run build` не вызывает генерацию (drift ловится тестом);
  browser/staging E2E NOT TESTED; R-055 требует contract/owner подтверждения.
- **Commit:** `f9a75d4`, `d1c4e6f`.

### ARCADE-SESSION-LOCK-ORDER-001 — App F User-before-GameSession locks (AI HQ)

- **Результат:** `92ef3b1` + comment fix `f871f06`; `submit_result` и
  `heartbeat` берут User row lock до GameSession, `submit_result` проверяет
  `is_active` под локом; порядок совместим с create_session/anonymize_user.
- **Проверки:** 3 concurrency-теста (submit vs anonymize/block, heartbeat);
  targeted 22/22, race suite 8/8; full suite **1116/1108/8**; reviewer accept.
- **Остаток:** R-056 `put_storage`; live load/staging E2E NOT TESTED.
- **Commit:** `92ef3b1`, `f871f06`.

### ARCADE-CRM-MODERATION-PAGINATION-001 — moderation queues pagination (AI HQ)

- **Результат:** `07a287a` + fix `380cd11`; rating/complaint queues по 50,
  rating summary по полному filtered set, фильтры и обе page-позиции
  сохраняются при пагинации любой очереди.
- **Проверки:** 13 targeted tests (120 votes + 120 complaints, page 2,
  summary complete); ruff clean; reviewer accept; full suite **1117/1109/8**.
- **Остаток:** browser/staging NOT TESTED.
- **Commit:** `07a287a`, `380cd11`.

### ARCADE-STORAGE-LOCK-ORDER-001 — storage write lock order (AI HQ)

- **Результат:** `bcd99a7`; `put_storage` для user subject берёт User row
  lock до storage advisory/row и перепроверяет `is_active`; guest-ветка не
  изменена.
- **Проверки:** 4 parametrized race-теста с anonymize/block; targeted 26/26;
  ruff/mypy целевого модуля; reviewer accept; full suite **1121/1113/8**.
- **Остаток:** live load/staging E2E NOT TESTED.
- **Commit:** `bcd99a7`.

### ARCADE-ARTIFACTS-SINGLE-PASS-001 — single-pass ZIP hash (AI HQ)

- **Результат:** `ee9e9c4`; original ZIP читается один раз в temp spool с
  одновременным SHA-256, отдаётся только проверенный spool; mismatch → 404
  без тела; double-read/in-place-swap устранён.
- **Проверки:** 15 targeted artifact tests (byte-exact, in-place mutation,
  chunked, symlink/path-swap); ruff/mypy clean; reviewer accept; full suite
  **1123/1115/8**.
- **Остаток:** runtime zip не hash-verified; real nginx/volume E2E NOT TESTED.
- **Commit:** `ee9e9c4`.

### ARCADE-RUNTIME-HASH-VERIFY-001 — runtime tree digest (AI HQ)

- **Результат:** `8f9f7ac`; runtime zip собирается verified-descriptor walk с
  per-file SHA-256 по arcname; канонический `runtime_hash_for` digest
  сверяется с `version.runtime_hash` до отдачи; mismatch → 404 без тела.
- **Проверки:** 17 targeted artifact tests (valid + mismatch); ruff/mypy
  clean; reviewer accept без findings; full suite **1125/1117/8**.
- **Остаток:** real nginx/volume E2E и нагрузка больших runtime NOT TESTED.
- **Commit:** `8f9f7ac`.

### ARCADE-SDK-ABORT-PENDING-001 — SDK pending-request abort (AI HQ)

- **Результат:** `ebe7d30` + test cleanup `b34a288`; при `exit()`/`newSession`
  SDK немедленно settle-ит pending-запросы (`E_TIMEOUT`/cancelled), удаляет
  таймеры, игнорирует late responses; newSession не отменяет сам себя.
- **Проверки:** 3 JS-теста; JS **26/26**; SDK contract/package tests; reviewer
  accept; full Python suite **1125/1117/8**.
- **Остаток:** browser/staging E2E NOT TESTED.
- **Commit:** `ebe7d30`, `b34a288`.

### ARCADE-RUNTIME-BUILD-SCHEMAS-001 — BLOCKED

- QA обнаружил blocker: `npm run build` исполняется в Docker assets stage, где
  нет `scripts/`/`schemas/` (исключены `.dockerignore`) и нет python3; вызов
  schema-генерации сломал бы `docker build`.
- Изменение Dockerfile/infra вне согласованного scope. Drift уже ловится
  parity-тестом `tests/unit/test_host_schemas_registry.py` и
  `npm run check:schemas`; задача остановлена без merge.

### ARCADE-BROWSER-AUTOTEST-RUNNER-001 — изолированный browser publish gate

- **Первопричина:** production publish требовал `playwright=true`, но
  реального runner не было; первая реализация запускала untrusted game JS в
  web-контейнере с секретами и сетью БД/Redis, а prod-образ не собирался
  (playwright только в dev-группе).
- **Результат:** `pyproject.toml`/`uv.lock` перенесли playwright в runtime;
  Dockerfile ставит `libatomic1` и Chromium до COPY исходников. Импортёр
  после `store_runtime` вызывает отдельный `browser-autotest` service:
  stdlib HTTP, без Django/env_file/секретов, только `autotestnet` (nginx+web),
  `cap_drop ALL`, read-only, tmpfs/shm, лимиты. `browser_client` шлёт payload
  и превращает transport/HTTP-ошибки в failed report; сервис валидирует
  hash/host/origin/timeout и ограничивает concurrency. Один deadline
  покрывает launch/goto/handshake; pageerror собирается после портала;
  `ignore_https_errors` включается только dev. Staging browser gate явно
  выключен до browser-testable topology; production остаётся fail-closed.
- **Проверки:** live positive 3/3 (portal 200, `ba:hello`, 0 errors) и
  negative page error `boom`; env сервиса без секретов, db/redis DNS
  недоступны, nginx доступен; client→service PASS; targeted 99; полный suite
  **1256 passed, 14 skipped, exit 0**; ruff/format clean (484), mypy clean
  (392), JS 31/31; prod-style image build OK (Playwright 1.65.1, pytest
  отсутствует). Первый полный прогон дал известный moderation step-up flake,
  который прошёл 5/5 отдельно и 45/45 файлом.
- **Review:** code-reviewer reject → fixes → delta **ACCEPT**; minors
  `command: []` и docstring исправлены.
- **Остаток:** prod nginx game hosts/TLS — deploy prerequisite; CI browser
  E2E; `entry_path` hardcoded; live importer→service не прогонялся отдельно;
  staging browser service запущен, но gate выключен.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `code-reviewer`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `a1388da`, `16dba6d`.

### ARCADE-REDIS-BROKER-ISOLATION-001 — отдельный broker для ZIP-очереди

- **Первопричина:** zip-worker и остальной Celery делили `redis-broker` без
  auth/ACL; скомпрометированный worker мог читать/удалять default-задачи или
  опубликовать задачу для обычного worker с доступом к БД.
- **Результат:** добавлен `redis-zip` (`internal`+`zipnet`, AOF/noeviction,
  64mb/96m); `redis-broker` убран из `zipnet`; zip-worker жёстко на
  `redis://redis-zip:6379/0` и не резолвит default broker/БД/кеш.
  Publisher-only Celery app с явным Kombu `Connection` обходит приоритет
  env `CELERY_BROKER_URL`; beat планирует dispatcher очистки в default, а
  dispatcher публикует cleanup в zip broker. Стоимость/варианты —
  `docs/tasks/REDIS-ZIP-ISOLATION-001.md`.
- **Проверки:** targeted 66; live: dispatcher→cleanup и
  enqueue_extraction→extract_zip_task доставлены zip-worker; DNS
  redis-broker/db/redis-cache из zip-worker недоступен; ruff/format clean
  (485), mypy clean (393); полный suite **1259 passed, 14 skipped, exit 0**.
- **Review:** code-reviewer ACCEPT; minors (комментарии, route warning,
  retry-семантика) закрыты/задокументированы.
- **Остаток:** auth внутри zipnet нет (граница — сеть); staging/prod live
  NOT TESTED; web/worker остаются доверенными publisher-сетями.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `code-reviewer`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `9fc9096`.

### ARCADE-CI-BROWSER-E2E-001 — обязательный browser E2E в CI

- **Первопричина:** CI запускал только Python/JS; браузерные сценарии
  проверялись вручную, а `probe-seed` под root не мог писать в app-owned
  runtime volume после `cap_drop: ALL`.
- **Результат:** job `e2e` в `.github/workflows/ci.yml`: uv/Python 3.14,
  openssl self-signed сертификаты, Playwright Chromium, `make
  env/build/up`, ожидание шести сервисов (fail-closed), `make probe-seed`,
  `make e2e`, всегда `make down`. `verify_stack.sh` ждёт
  `redis-throttle`/`redis-zip` и падает по таймауту; `probe-seed` публикует
  runtime от UID 10001. Quality job получил `redis-zip` и
  `CELERY_ZIP_BROKER_URL`.
- **Проверки:** локально `make e2e` — **22 passed** за 34.5 с;
  `./verify_stack.sh` — все healthy; `make probe-seed` PASS; YAML/shell
  syntax clean; полный Python suite не менялся (1259/14).
  GitHub-hosted run **NOT EXECUTED**.
- **Review:** code-reviewer ACCEPT; minor (verify wait не падал) исправлен
  `331a1a6`; required-check настраивается в GitHub UI.
- **Остаток:** первый hosted run; branch protection required check.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `code-reviewer`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `dba59fb`, `3c997d6`, `331a1a6`.

### ARCADE-GAME-E2E-CRITICAL-001 — критические игровые сценарии

- **Результат:** `tests/e2e/test_game_runtime_e2e.py` покрывает guest
  submit (`E_GUEST_FORBIDDEN`, leaderboard продолжает отвечать),
  authenticated submit/PB/leaderboard/return, restart (probe Restart
  button открывает новую сессию) и exit; `games-src/probe` получил кнопку
  Restart.
- **Проверки:** локальный `make e2e` **22 passed**; ruff clean.
- **Статус:** COMPLETED / CODE-REVIEW ACCEPT (delta accept).
- **Commit:** `f17d239`, `c1e3940`, `71a7274`.

### ARCADE-PLAYER-HEADER-001 — название игры в шапке плеера

- **Результат:** ссылка «назад» показывает локализованный `title` (fallback
  `technical_id`), ограничена `max-w-[75%]`, шапка переносится на мобильном.
- **Проверки:** `test_game_play` 3 passed; JS 31/31; полный suite
  **1259 passed, 14 skipped, exit 0** (8:08); browser E2E **22 passed**
  (44.6 с); ruff/format/mypy clean; production-style image build PASS.
- **Остаток:** локализация ошибок старта и продуктовая restart-кнопка —
  отдельная UX-задача; product acceptance owner.
- **Commit:** `ef242eb`.

### ARCADE-UNDERCOVER-PASSPLAY-001 — Who's Undercover? Pass & Play

- **Результат:** новый картридж `games-src/whos_undercover` 1.0.1:
  4–12 игроков, 1–3 Undercover, Mr. White, 10 колод en/ru, приватное
  раскрытие ролей, подсказки с таймером, тайное голосование, ничьи, все
  победы (включая Mr. White guess), replay, звук, projector view,
  мобильный 360 px; ZIP импортируется/публикуется через реальный pipeline.
  Dev seed: `seed_dev_game`, `make undercover-seed`, CI e2e step.
- **Проверки:** JS core **12/12**; browser E2E **3/3** (full browser 25/25);
  полный Python suite **1261 passed, 15 skipped, exit 0** (12:13);
  ruff/format/mypy clean.
- **Review:** code-review ACCEPT; minors закрыты (html lang, touch target,
  aria-live, sanitize, category fallback, max session, undercover-win test),
  delta ACCEPT.
- **Остаток:** local published game остаётся 1.0.0 (published-update guard
  блокирует reimport 1.0.1); CI fresh импортирует 1.0.1. Live Room требует
  platform room API; product acceptance/playtests/6 locales — owner.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `code-reviewer`
  (`deepseek-v4-pro`, text-only).
- **Commit:** `776d87c`.

### ARCADE-GAME-LANGUAGE-COOKIE-001 — язык игры = язык сайта

- **Первопричина:** session API без языкового префикса возвращал
  `context.language=en` на `/ru/` play page; ru E2E поймал английский UI.
- **Результат:** play view фиксирует `django_language` на странице игры;
  API LocaleMiddleware отдаёт контекст с языком сайта.
- **Проверки:** play page 4/4, ru game E2E PASS, full E2E 25/25.
- **Commit:** `16af4f9`.

### ARCADE-GENRE-DISCOVERY-STAGE-001 — home/genre discovery closeout

- **Статус:** PARTIAL — code/test closeout и E2E/review/QA выполнены; full
  fresh-DB gate не зелёный из-за двух разных unrelated time/order-флейков.
- **Результат:** home genre block, genre landing description/count/sort/
  breadcrumb/image/SEO, cross-language genre-slug 301, data-only i18n
  migration; acceptance closeout adds the full EN/RU browser journey
  home → genre → card → detail → play/runtime, query-preserving redirect and
  ambiguous-slug regressions, and page-specific language-switcher paths.
- **Проверки:** genre browser E2E **2 passed (en, ru), ~46 s**, nginx runtime
  200 and script executed, fixture cleanup verified; full local E2E
  **37 passed / 1 failed** (pre-existing LR-3 host-loss `#claim-host` timeout,
  R-060); QA six-file targeted fresh DB
  **97 passed** (wider nine-file selection 108 passed); two full fresh-DB runs
  each **1405 passed / 19 skipped / 1 failed** with different unrelated
  time/order-sensitive tests, both pass in isolation and modules (70 passed),
  so the full gate is **not green**; ruff **497 formatted / checks pass**, mypy
  **371**, Django check and makemigrations/migrate-plan clean.
- **Review/QA:** reviewer **ACCEPT** (non-blocking minors retained) / QA
  **PASS WITH RESERVATIONS**; product acceptance owner.
- **Остаток:** minimal fixture runtime, archived fixture Game rows, theoretical
  genre-code/translation-slug collision; no PR/CI.
- **Модели:** реализация — `deepseek-flash[1m]`; review — `code-reviewer`
  (text-only); QA — `qa-engineer`.
- **Commit:** `b2309a7`; docs-only record follows.

### ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001 — production runtime foundation

- **Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.
- **Результат:** production overlay `compose.prod.yml` с отдельным project,
  `.env.production` override, immutable `sha-<git SHA>` tag, digest-пинами,
  nginx-only публичными портами и одним migration/static путём; production
  Nginx template + allowlist renderer; `.env.production.example`; защищённая
  история релизов; release/rollback скрипты и runbook. Rollback — только
  приложение, без volumes/DB/schema; PR #4 файлы не изменялись.
- **Проверки:** targeted production tests **25 passed** на host (реальные
  `docker compose config`, `nginx -t`, live routing и re-resolution после
  пересоздания web), **21 passed + 4 Docker-dependent skips** в контейнере,
  existing compose **13 passed**, JS **47/47**;
  full fresh-DB **1533 tests: 1508 passed, 25 skipped, 0 failed/errors,
  exit 0**; ruff **pass**, mypy **414 files success**,
  Django check **no issues**, makemigrations **no changes**; reviews **code
  ACCEPT + security ACCEPT (2nd pass; N1 fixed)**; CI/PR not created/
  verified (no gh/API token).
- **Остаток:** нет реального сервера/доменов/TLS/SMTP/S3 и production
  deployment; owner inputs обязательны; поддерживается только прямой nginx
  для XFF.
- **Модели:** plan — `architect` (Pro); implementation — `deepseek-flash[1m]`;
  review — `code-reviewer`, `security-auditor` (Pro, text-only).
- **Commit:** `040f5db`; docs-only record follows.

### ARCADE-PRODUCTION-RUNTIME-FOUNDATION-002 — failed release recovery state

- **Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.
- **Результат:** защищённый `pending-release` (candidate tag/SHA,
  last-known-good, timestamp, phase); release отказывает при неразрешённом
  pending; неуспешный выпуск не попадает в successful history; rollback при
  pending выбирает last-known-good, очищает marker только после health и не
  меняет successful history; успешный commit сначала пишет history, затем
  помечает pending committed и удаляет его; прерванный commit
  восстанавливается по tag/SHA/timestamp. Автоматического DB/schema/
  application rollback нет. PR #4 файлы не изменялись.
- **Проверки:** targeted production **42 passed** host (real compose/nginx/
  routing/re-resolution), **38 passed + 4 Docker-dependent skips** в
  контейнере, existing compose **13 passed**, JS **47/47**; full fresh-DB
  **1550 tests: 1525 passed, 25 skipped, 0 failed/errors, exit 0**; ruff **pass**, mypy **414 files success**,
  Django check **no issues**, makemigrations **no changes**;
  reviews **code ACCEPT + security ACCEPT (no blockers/majors; M1/M2
  addressed)**; PR #6 head updated by push, Actions run triggered; PR
  description not editable (no gh/write token).
- **Остаток:** нет production server/доменов/TLS/SMTP/S3 и реального
  deployment; owner inputs обязательны; rollback application-only, миграции
  могут быть несовместимы.
- **Модели:** implementation — `deepseek-flash[1m]`; review —
  `code-reviewer`, `security-auditor` (Pro, text-only).
- **Commit:** `3ed4f6e` (docs-only record follows).

### ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-001 — backup preflight and rollback profile consistency

- **Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.
- **Результат:** `release.sh`/`rollback.sh`/`profile.sh` проверяют полный
  production backup contract PR #4 (target s3 URI, passphrase/file, forced
  encryption/upload/restore flags, key ID, HTTPS endpoint, optional credential
  pair) до build/mutation; `.env.production.example` содержит контракт.
  Rollback fail-closed до collectstatic/recreate/pending/history при
  running/restarting/paused backup/restore-check, не останавливает job и не
  запускает профили. `profile.sh` использует текущий immutable tag из
  successful history. `release.sh --bootstrap` — явный первый deployment при
  backup-degraded `/readyz`; обычный release по-прежнему требует `/readyz`.
  PR #4 не изменялась.
- **Проверки:** targeted **62 production + 13 ZIP** host passed; merged PR4
  tree: production/ZIP **75 passed**, backup **92 passed**, Ruff/mypy/Django/
  makemigrations clean; full merged fresh-DB **1633 tests: 1608 passed, 25 skipped, 0 failed/errors, exit 0**; reviews
  **code ACCEPT + security ACCEPT**.
- **Остаток:** real backup target/passphrase/credentials/restore drill,
  domains/TLS/server/SMTP/S3/CDN; три docs-конфликта PR4/PR6 требуют ручного
  разрешения; no production deployment.
- **Модели:** implementation — `deepseek-flash[1m]`; review —
  `code-reviewer`, `security-auditor` (Pro, text-only).
- **Commit:** `568bf80` (docs-only record follows).

### ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-002 — passphrase file transport and real Compose job detection

- **Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.
- **Результат:** file-mode passphrase передаётся через Compose secret и
  root-only `backup-secret-init`, который копирует его в named volume как
  regular 0600 файл UID/GID 10001. Read-only volume монтируется только
  `web`/`worker`/`beat`/`backup`/`restore-check`; `zip-worker`,
  `browser-autotest`, `nginx` не получают secret/volume/env. `web`/`worker`/
  `beat`/`backup`/`restore-check` читают
  `/run/backup-secret/backup_passphrase`; inline `BACKUP_PASSPHRASE` и пустой
  secret source для Compose config сохранены. Rollback выполняет read-only
  `compose ps` с явными профилями и fail-closed на running/restarting/paused
  job до collectstatic, image inspect, init, recreate, pending/history; job не
  останавливается, профили не запускаются. PR #4 не изменялась.
- **Проверки:** PR #6 production-runtime **83 passed** + ZIP **13 passed**;
  merged drill-004 production + ZIP **83 + 13**, backup/restore subset
  **92 passed**; real merged container file-mode `manage.py check` — success,
  secret `600 10001:10001 regular file`; inline container check also success;
  real Docker Compose rollback job test; full merged fresh-DB **1631 tests:
  1613 passed, 18 skipped, 0 failed/errors, exit 0**; CI in final task report.
- **Остаток:** real backup target/passphrase/credentials/restore drill,
  domains/TLS/server/SMTP/S3/CDN; три docs-конфликта PR4/PR6 остаются; no
  production deployment; file mode requires the wrapper/init step.
- **Модели:** implementation — `deepseek-flash[1m]`; review —
  `code-reviewer` (Pro, text-only; first pass rejected B1/B2, second pass
  accepted after remediation) and `security-auditor` (Pro, text-only; accepted
  with minors addressed).
- **Commit:** `a84bf88` (docs-only record follows).

### ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-003 — one-shot secret init vs normal `up --wait`

- **Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.
- **Результат:** на реальном Compose 5.7.1/Engine 29.9.3 с `compose.yml` +
  `compose.prod.yml` воспроизведено: после `prepare_backup_secret()` обычный
  `compose --profile beat up -d --wait --scale beat=1` создавал
  `backup-secret-init-1`; one-shot завершался `Exited (0)`, но `up --wait`
  возвращал **1** (`container ... exited (0)`). Исправлено: сервис получил
  профиль `backup-secret-init`, а `prepare_backup_secret()` вызывает
  `compose --profile backup-secret-init run --rm --no-deps backup-secret-init`.
  Обычный `beat` startup больше не создаёт init; controlled after-fix
  `up --wait` (zip-worker synthetic health scaled out) вернул **0**, secret
  в app-контейнере — `600 10001:10001 regular file`.
- **Проверки:** 84 production + 13 ZIP; actual compose normal-profile service
  selection; full merged fresh-DB **1636 tests: 1616 passed, 20 skipped,
  0 failed/errors, exit 0**; before/after real Compose evidence.
- **Остаток:** owner infra/target/credentials/restore drill; docs conflicts;
  no production deployment; synthetic dev image's zip-worker health is not
  production evidence.
- **Модели:** implementation — `deepseek-flash[1m]`; independent review —
  `code-reviewer` and `security-auditor` (Pro, text-only; both ACCEPT, minors
  addressed/documented).
- **Commit:** `439cae1` (docs-only record follows).

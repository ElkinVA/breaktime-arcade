# AUDIT_REGISTER — Breaktime Arcade

Реестр аудитов/проверок и их замечаний. Независимость источника указывается
в каждой записи; наличие записи не является доказательством приёмки этапов.
Результаты тестов считаются техническими доказательствами, но не заменяют
решение владельца.

Дата фиксации: 2026-12-05 (актуализация
ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001; ранее —
ARCADE-PB-HIDDEN-VISIBILITY-001,
ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001,
ARCADE-LEGAL-MINIMUM-PAGES-001, ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001).
Источник записей: отчёты аудитов в истории работ BA. Для BA-AUDIT-002/
BA-AUDIT-003 и BA-DOC-AUDIT-001 отдельные постоянные файлы в проекте не
найдены; для App F существует
`docs/foundation/BA-AUDIT-APP-F-REPORT.md`.

## BA-OFFSITE-BACKUP-PR13-REVIEW-FIX-001

| Поле | Значение |
|---|---|
| Цель | Закрыть review-замечания PR13 и получить exact-SHA CI |
| Область | `.github/workflows/ci.yml`, Dockerfile, `config/settings/{build,base,prod,backup_validation}.py`, `apps/crm/services/{backup,backup_remote}.py`, `infra/scripts/production_lib.sh`, backup tests/runbooks; branch `security/BA-OFFSITE-BACKUP-REWORK-001` |
| Итоговый статус | **IMPLEMENTED — EXACT-SHA CI PENDING; PR #13 Draft/Open; NOT PRODUCTION READY** |
| Доказательства | Backup-focused **121 passed**; MinIO **3 passed**; production runtime **93 passed / 10 skipped**; full suite **1917 passed / 39 skipped / 0 failed / exit 0**; coverage **87.89%**; Ruff/format/mypy/check/makemigrations clean; Compose/shell valid |
| Review | Independent code/security review **accept** for the review-fix diff (no blockers/majors; minors addressed) |
| Остаётся | Final exact-SHA CI jobs, provider onboarding, owner acceptance |
| Документы | `docs/runbook/{backup,restore,production_backup_offsite,production_readiness}.md`; final report in `/opt/ba-reports/BA-OFFSITE-BACKUP-PR13-REVIEW-FIX-001_FINAL_REPORT.md` |

## BA-OFFSITE-BACKUP-REWORK-001

| Поле | Значение |
|---|---|
| Цель | Завершить encrypt/off-site backup, restore в изолированную БД и fail-closed production preflight |
| Область | `apps/crm/services/{backup,backup_crypto,backup_remote,redaction}.py`, `apps/crm/management/commands/restore_backup.py`, settings/preflight, compose, backup/restore/production runbooks and tests; branch `security/BA-OFFSITE-BACKUP-REWORK-001`, base `635a355d977d633b1973a3ff8bdd6bf3609f178b`, code `e05a11d5027aa3d0569e990ffd7936c91aa2c1bc` |
| Итоговый статус | **IMPLEMENTED — TECHNICAL VERIFICATION COMPLETE; SECOND-ROUND REVIEW ACCEPT (CODE + SECURITY); OWNER ACCEPTANCE PENDING; NOT PRODUCTION READY** |
| Доказательства | Backup **121 passed**; real MinIO S3 **3 passed**; production runtime **93 passed / 10 skipped**; full suite **1917 passed / 39 skipped / 0 failed / exit 0**; Ruff/format/mypy/check/makemigrations clean; coverage **87.89%** (threshold 70%); Compose/shell syntax valid; staging 11 healthy, backups unchanged |
| Review | First-round code/security **reject** found real blockers/majors (restore completeness gate, production zip-worker role, restore cadence, stale restore retention); fixes implemented; second-round review ACCEPT (code + security; M1 documented, M2 fixed). The first-round claim that Python 3.14 `except A, B:` is a syntax error was false (PEP 758). |
| Остаётся | Owner provider/bucket/credentials/object lock/restore drill; multipart >5 GB (5 000 000 000 bytes) not implemented (fail-closed); no GitHub CI/Draft PR; no production deployment |
| Документы | `docs/runbook/{backup,restore,production_backup_offsite,production_readiness}.md`; final report in `/opt/ba-reports/BA-OFFSITE-BACKUP-REWORK-001_FINAL_REPORT.md` |

## BA-PRODUCTION-GATES-READINESS-001

| Поле | Значение |
|---|---|
| Цель | Подготовить технические ворота production: browser publish evidence, runtime gate host/path hardening, reproducible build и production docs |
| Область | `apps/core/runtime_gate.py`, `apps/pipeline/services/publishing.py`, `apps/pipeline/services/browser_autotest.py`, `config/settings/base.py`, `config/settings/staging.py`, `infra/scripts/production_lib.sh`, `Dockerfile`, integration/unit tests, production runbooks; branch `security/BA-PRODUCTION-GATES-READINESS-001`, start `8f1d7aa`, code `b08b3f56bf85f4de245c16063d34fbfe77f244d6` |
| Итоговый статус | **PARTIALLY COMPLETED — TECHNICAL GATES HARDENED; DRAFT PR/CI PENDING; NOT PRODUCTION READY** |
| Доказательства | Targeted **230 collected / 220 passed / 10 skipped / 0 failed** (134 s); Ruff/format/mypy/check/makemigrations clean; npm ci/asset build via temporary mirror; staging backup restore into temp DB and 771/771 gate measurement; staging 11 healthy, 3 published, backups preserved |
| Review | Code **ACCEPT** after fixes; security **ACCEPT** after fixes; residual minors documented (no cache, rollback static-evidence exception, protected env template, production topology) |
| Остаётся | Production browser topology/e2e, off-site backup implementation, Draft PR/CI, owner DNS/TLS/SMTP/legal/SSH inputs; no production deployment |
| Документы | `docs/runbook/production_readiness.md`, `production_build.md`, `production_backup_offsite.md`; final report in `/opt/ba-reports/BA-PRODUCTION-GATES-READINESS-001_FINAL_REPORT.md` |

## ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001

| Поле | Значение |
|---|---|
| Цель | Привести index/noindex, canonical/hreflang, sitemap и robots в соответствие с OD-SEO-001/OD-LANG-001 |
| Область | `apps/catalog/{views.py,services/pagination.py,services/seo.py}`, `apps/content/views.py`, `apps/core/{sitemap.py,middleware.py}`, `apps/i18n/services/language_registry.py`, integration/E2E tests; PR #11 Draft/open, start `bfc026f`, implementation `5207dbb` |
| Итоговый статус | **IMPLEMENTED — OWNER-APPROVED INDEX/NOINDEX POLICY; CODE/SECURITY REVIEWS ACCEPT; CI GREEN; not Production Ready** |
| Доказательства | Focused SEO/index/sitemap **58 passed**; broader catalog/genre/content/portal/home **191 passed**; account/core/legal **64 passed**; full fresh-DB **1777/1755/22/0** (CI quality `47506017229`); browser E2E passed; CI `47506017229` all five jobs success; Ruff/format/mypy/makemigrations clean; no migration; ready-locale registry = active EN + `ui_ready_at`; sitemap excludes empty genres/non-published/empty pages; account/auth/play noindex headers |
| Остаётся | `ui_ready_at` has no production management flow; game fallback in a ready locale uses English + coverage badge; leaderboard-page indexing remains owner decision; owner acceptance; no deployment |
| Документы | `docs/foundation/ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001_REPORT.md`; NOW/PROJECT_STATUS/BACKLOG/TASK_HISTORY/RISK_REGISTER |

## ARCADE-PB-HIDDEN-VISIBILITY-001

| Поле | Значение |
|---|---|
| Цель | Показать владельцу скрытый Personal Best в приватном профиле, не раскрывая его публично и не назначая публичный rank |
| Область | `apps/accounts/services/game_records.py`, `apps/accounts/templates/accounts/profile.html`, `apps/accounts/views.py`, data-only `i18n.0022`, integration/E2E tests; PR #11 Draft/open, start `ed083ab`, implementation `7e61f6d` |
| Итоговый статус | **IMPLEMENTED — OWNER-PRIVATE HIDDEN RESULT; CODE/SECURITY REVIEWS ACCEPT; OWNER ACCEPTANCE PENDING; not Production Ready** |
| Доказательства | Owner-only hidden `LeaderboardEntry`/`GameResult` display with EN/RU marker and no rank; public PB/leaderboard/`me/best` retain `is_public=True`; public/hidden coexistence kept separate; stale/unpublished/quarantined/test rows excluded; targeted profile **14 passed**; leaderboard/results **43 passed**; full fresh-DB **1768 collected/1747 passed/21 skipped/0 failed/errors** (CI quality `47496357268`); browser E2E passed; Ruff/mypy clean; CI `47496357268` all five jobs success |
| Остаётся | No production writer creates `is_public=False` rows yet; CRM staff `recent_results` would include future hidden rows on the staff-only surface; owner acceptance; no deployment |
| Документы | `docs/foundation/ARCADE-PB-HIDDEN-VISIBILITY-001_REPORT.md`; NOW/PROJECT_STATUS/BACKLOG/TASK_HISTORY/RISK_REGISTER |

## ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001

| Поле | Значение |
|---|---|
| Цель | Закрыть cookie-inventory замечание, синхронизировать реестры и зафиксировать незаполненные owner/legal inputs |
| Область | `templates/legal/privacy_en.html`, `tests/e2e/test_legal_e2e.py`, `docs/decisions/LEGAL_AND_INFRA_OWNER_INPUTS.md`, status/risk/audit registers; PR #11 Draft/open, start `601662e` |
| Итоговый статус | **IMPLEMENTED — COOKIE INVENTORY CORRECTED; OWNER/LEGAL INPUTS NOT PROVIDED; not Production Ready** |
| Доказательства | `django_language` actual setter/lifetime verified in `apps/catalog/views.py`; targeted legal/retention **69 passed**; legal browser E2E **7 passed** including actual cookie context; full fresh-DB **1739 passed/21 skipped/0 failed/exit 0** (1760 collected); owner register A–F all `NOT PROVIDED`; R-094/R-095 OPEN; CI runs `47375676794` on `b13e39b`, `47378902530` on `a592229`, `47383578633` on `136ee17` and `47386124716` on `46b766e` all five jobs success; commits after `b13e39b` are docs-only and the full suite was not re-run |
| Остаётся | All A–F owner/legal/infrastructure inputs; R-094/R-095; legal approval; staging/production; no deployment |
| Документы | `docs/foundation/ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001_REPORT.md`, `LEGAL_AND_INFRA_OWNER_INPUTS.md`, NOW/PROJECT_STATUS/BACKLOG/TASK_HISTORY/RISK_REGISTER |

## ARCADE-LEGAL-MINIMUM-PAGES-001

| Поле | Значение |
|---|---|
| Цель | Проверить минимальные legal-страницы, consent-версии, локальные URL и production fail-closed gate |
| Область | `apps/core/legal.py`, `legal_views.py`, templates, registration/footer, settings checks/WSGI/ASGI; PR #11 Draft/open, start `cce1c52`, implementation `15fd322`; legal-тексты остаются черновиками |
| Итоговый статус | **IMPLEMENTED — DRAFT TEXTS/OWNER-LEGAL APPROVAL PENDING; CODE REVIEW ACCEPT; SECURITY ACCEPT; not Production Ready** |
| Доказательства | Targeted legal/retention **69 passed**; legal E2E **5 passed**; production runtime gate E2E **1 passed**; Ruff/mypy/Django check clean; JS 47/47; `check --deploy` and WSGI/ASGI startup fail closed on draft/placeholder labels; full fresh-DB **1739 passed/21 skipped/0 failed/exit 0** (1760 collected); final CI run `47353801409` on `601662e` all five jobs success; earlier runs `47348528816`/`47351144425` historical |
| Остаётся | Owner/legal controller identity, address, contact, representative, jurisdiction, effective date, providers/safeguards, game rights and RU completeness; R-094/R-095; full-suite/CI before merge; no deployment |
| Документы | `docs/foundation/ARCADE-LEGAL-MINIMUM-PAGES-001_REPORT.md`, NOW/PROJECT_STATUS/BACKLOG/TASK_HISTORY/RISK_REGISTER |

## ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-003

| Поле | Значение |
|---|---|
| Цель | Проверить и устранить конфликт one-shot `backup-secret-init` с обычным production `compose up --wait` |
| Область | `compose.prod.yml` (profile), `infra/scripts/production_lib.sh`, tests/runbook/report; PR #4 не изменялась |
| Итоговый статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE / not Production Ready; CODE REVIEW ACCEPT; SECURITY ACCEPT** |
| Доказательства | Compose 5.7.1/Engine 29.9.3 actual files: before fix prepare 0, normal `--profile beat up --wait` created init, init Exited(0), up rc1; after fix init absent from normal profile selection, controlled up rc0 with `--scale zip-worker=0`, secret 600 10001:10001; 84 production + 13 ZIP tests; actual compose service-selection test; full merged fresh-DB **1636 tests: 1616 passed, 20 skipped, 0 failed/errors, exit 0** |
| Остаётся | Independent review/CI/final SHA; synthetic dev image zip-worker health (not production evidence); owner target/credentials/restore drill; docs conflicts; no deployment |
| Документы | `docs/foundation/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_REPORT.md`, NOW/status/history |

## ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-002

| Поле | Значение |
|---|---|
| Цель | Закрыть передачу file-mode passphrase с хоста в production-контейнеры и доказать реальным Compose отказ rollback при активных backup/restore-check |
| Область | `compose.prod.yml`, `.env.production.example`, `infra/scripts/{production_lib.sh,release.sh,rollback.sh,profile.sh}`, `infra/backup-secrets/empty`, tests/runbook/report; PR #4 не изменялась |
| Итоговый статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE / not Production Ready; CODE REVIEW ACCEPT after B1/B2 remediation; SECURITY ACCEPT with minors addressed; no blockers/majors remaining** |
| Доказательства | Host/passphrase source split; Compose secret + root `backup-secret-init` → named 0600 volume UID/GID 10001; only web/worker/beat/backup/restore-check mount it; inline mode/default empty source; preflight rejects missing/symlink/mode/empty/short/too-long before Docker; real merged container `manage.py check` passed with 0600 file; read-only profile-aware `compose ps --all` refusal before collectstatic/image inspect/init/recreate/pending/history; real Docker Compose running/paused and one-off `run` tests; targeted 83 production + 13 ZIP; merged 83 + 13 and backup 92; full merged fresh-DB **1631 tests: 1613 passed, 18 skipped, 0 failed/errors, exit 0** |
| Остаётся | CI/final SHA; owner target/passphrase/credentials/restore drill, domains/TLS/server/SMTP/S3/CDN; direct `--no-deps` bypass can use stale volume (R-081); no production deployment |
| Документы | `docs/foundation/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_REPORT.md`, runbook, NOW/status/history; R-081 |

## ARCADE-PRODUCTION-STACK-INTEGRATION-FIX-001

| Поле | Значение |
|---|---|
| Цель | Закрыть два блокера интеграции PR #4/#6: backup contract не проверялся release preflight; rollback мог оставить активные backup/restore-check на candidate image |
| Область | `infra/scripts/{production_lib.sh,release.sh,rollback.sh,profile.sh}`, `.env.production.example`, `docs/runbook/rollback.md`, tests; PR #4 не изменялась |
| Итоговый статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE / not Production Ready; CODE REVIEW ACCEPT; SECURITY ACCEPT; no blockers/majors** |
| Доказательства | Mandatory backup contract (flags/URI/passphrase/file/key/S3 endpoint/credentials) fail-closed in release/rollback/profile; incomplete `release.sh --check` rc≠0 before Docker, complete synthetic rc0; rollback active backup/restore-check fails before collectstatic/recreate/state mutation; profile wrapper pins current immutable tag; PR #4 integration drill repeated in `/tmp/ba-integration-drill-003`; targeted 62 production + 13 ZIP host tests, merged backup 92, full merged fresh-DB **1633 tests: 1608 passed, 25 skipped, 0 failed/errors, exit 0**; explicit `--bootstrap` first deployment |
| Остаётся | Owner target/passphrase/credentials/domain/TLS inputs; real production/staging not run; three docs conflicts remain for manual integration; PR #6 Draft/CI updates pending |
| Документы | `docs/foundation/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_REPORT.md`, plan/runbook, NOW/status; R-080 |

## ARCADE-PRODUCTION-RUNTIME-FOUNDATION-002

| Поле | Значение |
|---|---|
| Цель | Закрыть разрыв согласованности release/rollback: pending/failed release не должен оставлять rollback без last-known-good или подменять предыдущий успешный выпуск |
| Область | `infra/scripts/{production_lib.sh,release.sh,rollback.sh}`, `tests/unit/test_production_runtime.py`, runbook/registries; PR #4 файлы не менялись |
| Итоговый статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE / not Production Ready; CODE REVIEW ACCEPT; SECURITY ACCEPT; no blockers/majors** |
| Доказательства | Protected `pending-release` (candidate tag/SHA, last-known-good, timestamp, phases pre_migrate/migrating/post_migrate/switching/post_services/committed); release refusal; pending rollback targets last-good; clear only after health; no auto DB/app rollback; interrupted commit reconciliation; 42 production host tests + 13 compose tests passed; fake Docker asserts actual recreate IMAGE_TAG; full fresh-DB **1550 tests: 1525 passed, 25 skipped, 0 failed/errors, exit 0** |
| Остаётся | Owner inputs/deployment unchanged; migration compatibility still operator decision; pending/history durability same class as existing state (no fsync); PR #6 Draft head updated and Actions run triggered, but no write token for PR description/API edits |
| Документы | `docs/foundation/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_REPORT.md`, `docs/tasks/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_PLAN.md`, runbook, NOW/status; R-079 |

## ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001

| Поле | Значение |
|---|---|
| Цель | Production compose overlay, Nginx template/renderer, env contract, безопасный release и application-only rollback без изменения PR #4 и production deploy |
| Область | `compose.prod.yml`, `infra/nginx/prod.conf.j2`, `infra/scripts/{render_prod_nginx.py,production_lib.sh,release.sh,rollback.sh}`, `.env.production.example`, tests/runbooks/registries; `compose.yml`/`prod.py`/`Dockerfile`/`restore.sh` не менялись |
| Итоговый статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE / not Production Ready; CODE REVIEW ACCEPT; SECURITY ACCEPT (2nd pass; N1 fixed and live-tested)** |
| Доказательства | 25 production host tests + 13 existing compose tests passed; real `docker compose config`, `nginx -t`, live Host/TLS routing and nginx re-resolution after web recreation; `release.sh --check` exit 0 with real Docker/nginx/openssl/fake git; full fresh-DB **1533 tests: 1508 passed, 25 skipped, 0 failed/errors, exit 0**; ruff/mypy/Django/makemigrations/JS evidence in report; immutable `sha-*` tag, protected state, no destructive DB/volume commands |
| Остаётся | Real domains/TLS/server/bind/trusted proxy/SMTP/secrets and production deployment are owner inputs; backup/DR/monitoring out of scope (PR #4); residual N4 XFP trust, N5 profile backup/restore containers, N6 db/redis log rotation documented in report/risk; no CI/Draft PR because no GitHub token |
| Документы | `docs/foundation/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_REPORT.md`, `docs/tasks/ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_PLAN.md`, `docs/status/BACKLOG.md`, R-078 |

## ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001

| Поле | Значение |
|---|---|
| Цель | Доказать реальный CRM-путь ZIP upload → analysis/card/check → publish → public detail/play → rollback и сохранность publication guards |
| Область | `tests/integration/test_crm_wizard.py`, отчёт/status; tests/docs only |
| Итоговый статус | **COMPLETED (technical) / QA 13/13 targeted / full fresh 1487 passed, 21 skipped / REVIEWER ACCEPT / SECURITY ACCEPT (minor fixed); not owner-accepted** |
| Доказательства | Real staff + real `crm:step_up` password/TOTP; wizard publish v1; public detail/play; game-card publish v2; rollback v1; `V_PUBLISHED_UPDATE_BLOCKED`; `V_ARCHIVE_BAD`; no canonical `LIVE_ROOM_GAMES` mutation; ruff 560/mypy 414/JS 47/migrations clean; no browser E2E claim |
| Остаётся | Browser-level E2E not claimed; inline ZIP worker fixture; published-game update/draft isolation remains owner-gated; no production/staging |
| Документы | `docs/foundation/ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001_REPORT.md`, `docs/status/BACKLOG.md` |

## ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001

| Поле | Значение |
|---|---|
| Цель | Детерминированно измерить command-rate headroom одной полной комнаты за одним IP и проверить, не срабатывает ли `rooms_command_ip` раньше subject caps |
| Область | `tests/unit/test_room_command_throttle_load_replay.py`, отчёт и status-документы; product code/settings/rates не менялись |
| Итоговый статус | **COMPLETED (technical, `fe50b6c`, timer-triggered) / QA PASS / REVIEWER ACCEPT (no findings) / SECURITY AUDIT ACCEPT (4 minor/informational); not owner-accepted; R-074 OPEN** |
| Доказательства | Replay реальных `RoomSubjectRateThrottle`+`RoomCommandIpRateThrottle`, rates из settings, fake clock: `round_phase_events` 61/61/0/0, `ip_boundary_events` 1200/1200/0/0, `subject_cap_envelope` 1440/1200/0/**240**; 1200/min IP bind ранее 12×120/min subject caps; trusted full pytest/ruff/mypy/makemigrations/JS exit 0; identity-free; fail-open/rates unchanged; security minors: logical-vs-HTTP 429 clarity, module-local fixture isolation, offset token, untracked file must not be committed |
| Остаётся | Logical counts ≠ HTTP/CGNAT load test; actual HTTP 429/`Retry-After` в существующих integration tests; command-subject HTTP и multi-room replay вынесены в READY; owner decision по rates; R-074 open |
| Документы | `docs/foundation/ARCADE-ROOM-THROTTLE-COMMAND-LOAD-001_REPORT.md`, `docs/status/BACKLOG.md`, R-074 |

## ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001

| Поле | Значение |
|---|---|
| Цель | Не дать падению logging handler/formatter выйти из `allow_request` и превратить fail-open в 500; это follow-up security M1, не дубль hardening |
| Область | `apps/gameplay/api/throttling.py`, `tests/unit/test_throttle_failopen_counter.py`, отчёт/status |
| Итоговый статус | **COMPLETED (technical, `f0589512`, timer-triggered) / QA PASS / REVIEWER ACCEPT (1 minor) / SECURITY AUDIT ACCEPT (2 minor, 1 informational); not owner-accepted; R-075 OPEN** |
| Доказательства | `contextlib.suppress(Exception)` вокруг rate-limited `logger.error`; exact counter и fail-open/fail-closed решения не изменены; logging вне lock; tests с raising logger: fail-open True/delta 2, fail-closed False/delta 1, один bounded event, lock не удерживается, identity/exception text отсутствуют; trusted full pytest/ruff/mypy/makemigrations/JS exit 0; no rate/schema/permission/CSRF/CSP/alert change |
| Остаётся | Process-local/no-alert residual; R-075 open; monitoring BLOCKED; real-handler test вынесен в READY |
| Документы | `docs/foundation/ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001_REPORT.md`, `docs/status/BACKLOG.md`, R-075 |

## ARCADE-THROTTLE-FAILOPEN-HARDENING-001

| Поле | Значение |
|---|---|
| Цель | Атомарность 60s log rate-limit, OSError/конкурентное покрытие и документирование `error`-конвенции |
| Область | `apps/gameplay/api/throttling.py`, `apps/core/logging.py`, `tests/unit/test_throttle_failopen_counter.py` |
| Итоговый статус | **COMPLETED (technical, `b3b1e75`, timer-triggered) / QA PASS / REVIEWER ACCEPT / SECURITY AUDIT ACCEPT (3 minor); not owner-accepted** |
| Доказательства | Timestamp под counter lock; OSError + 32-thread tests (все failures посчитаны, один bounded log); whitelist comment; full pytest/ruff/mypy/makemigrations/JS exit 0; QA pass; reviewer accept; security accept (logger-handler guard follow-up, window/per-process and boot-window minors); no identity/secret or policy change |
| Остаётся | Follow-up `ARCADE-THROTTLE-FAILOPEN-LOG-GUARD-001` COMPLETED `f0589512` (security ACCEPT); process-local/no-alert residuals; monitoring BLOCKED; R-075 open |
| Документы | `docs/foundation/ARCADE-THROTTLE-FAILOPEN-HARDENING-001_REPORT.md`, `docs/status/BACKLOG.md`, R-075 |

## ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001

| Поле | Значение |
|---|---|
| Цель | Ограничить поток `room.throttle.rejected` логов без потери точного счётчика; identity/PII не писать |
| Область | `apps/rooms/api/throttling.py`, `apps/core/logging.py`, tests |
| Итоговый статус | **COMPLETED (technical, `1faf31c`, timer-triggered) / QA PASS / REVIEWER ACCEPT (3 minor) / SECURITY AUDIT ACCEPT (3 minor); not owner-accepted** |
| Доказательства | Exact process-local counter `(scope, layer)`; one bounded event per 60s window with `scope`/`layer`/`window`/`suppressed`; full pytest/ruff/mypy/makemigrations/JS exit 0; QA pass; reviewer accept; no identity/secrets; fail-open/rates unchanged; no external alert |
| Остаётся | Security review; process-local/window-tail limitations documented; monitoring remains BLOCKED; R-074/R-075 open |
| Документы | `docs/foundation/ARCADE-ROOM-THROTTLE-LOG-BOUNDING-001_REPORT.md`, `docs/status/BACKLOG.md`, R-075 |

## ARCADE-THROTTLE-FAILOPEN-COUNTER-001

| Поле | Значение |
|---|---|
| Цель | Счётчик fail-open событий throttle-cache с low-cardinality метками; fail-open policy и внешний alert не меняются |
| Область | `apps/gameplay/api/throttling.py`, `apps/core/logging.py`, `tests/unit/test_throttle_failopen_counter.py` |
| Итоговый статус | **COMPLETED (technical, `92f212d`, timer-triggered) / QA PASS / REVIEWER ACCEPT (3 minor) / SECURITY AUDIT ACCEPT (2 minor); not owner-accepted** |
| Доказательства | Process-local lock-protected Counter `(scope, exception class, fail_closed)`; existing 60s rate-limited `throttle.cache_failed` event with bounded fields; full pytest/ruff/mypy/makemigrations/JS exit 0; QA pass; reviewer accept; security accept (non-atomic 60s log limiter and missing OSError/concurrency test as minors; identity/secret checks passed); no raw identity/exception text; fail-open/fail-closed unchanged |
| Остаётся | External alerting/monitoring destination remains BLOCKED; R-075 open; optional OSError/concurrency test and log-whitelist convention comment |
| Документы | `docs/foundation/ARCADE-THROTTLE-FAILOPEN-COUNTER-001_REPORT.md`, `docs/status/BACKLOG.md`, R-075 |

## ARCADE-ROOM-THROTTLE-OBSERVABILITY-001

| Поле | Значение |
|---|---|
| Цель | Телеметрия subject/IP throttle, наблюдаемость 429/Retry-After и replay-данные для 1/2/3/4 полных комнат без изменения лимитов |
| Область | `apps/rooms/api/throttling.py`, `apps/rooms/api/views.py`, `apps/core/logging.py`, tests, docs |
| Итоговый статус | **COMPLETED (technical, `504cd8b`) / QA PASS / REVIEWER ACCEPT (2 minor) / SECURITY AUDIT ACCEPT (no findings); R-074 open; not owner-accepted** |
| Доказательства | Trusted sandbox: full pytest exit 0, ruff check/format exit 0 (538 files), mypy exit 0 (414 files), makemigrations No changes, JS 47/47; QA pass; reviewer accept with retry-rounding accuracy and replay-not-HTTP-load minors; security audit ACCEPT — redaction, unchanged throttle/fail-open path, guarded wait read, Retry-After and scope checked; deterministic replay 1/2/3 rooms 0 false 429, 4 rooms 600/2400 IP false 429; limits unchanged |
| Остаётся | Owner decision on rates; real target-environment sample; R-074 remains open; no production acceptance |
| Документы | `docs/foundation/ARCADE-ROOM-THROTTLE-OBSERVABILITY-001_REPORT.md`, `docs/status/BACKLOG.md`, R-074 |

## READY-QUEUE-R074-R075-001

| Поле | Значение |
|---|---|
| Цель | Превратить R-074/R-075 в проверяемые READY/BLOCKED задачи без изменения лимитов и без доступа к неподтверждённой production-инфраструктуре |
| Область | `.autonomy/state.json`, R-074/R-075, docs |
| Итоговый статус | **3 READY, 15 BLOCKED, 50 COMPLETED (queue 3/15/50); observability + counter + log-bounding + hardening + command-load + log-guard completed with QA/reviewer/security evidence** |
| Доказательства | COMPLETED: command-load `fe50b6c` (QA PASS/reviewer ACCEPT/security ACCEPT 4 minor) and log-guard `f0589512` (QA PASS/reviewer ACCEPT 1 minor/security ACCEPT 2 minor + 1 informational); READY tests/docs-only: `ARCADE-ROOM-THROTTLE-COMMAND-MULTI-ROOM-001`, `ARCADE-ROOM-THROTTLE-COMMAND-SUBJECT-HTTP-001`, `ARCADE-THROTTLE-FAILOPEN-REAL-HANDLER-001`; BLOCKED: `ARCADE-PRODUCTION-PROXY-TRUST-001` (production topology/trusted proxies/XFF/config generation/verification target absent), `ARCADE-THROTTLE-FAILOPEN-MONITORING-001` (Sentry optional, `SENTRY_DSN` empty, alert routing/owner/SLO absent); queue counts 3/15/50 |
| Остаётся | Timer re-enabled; next READY run/journal/QA/review evidence, затем решение владельца по rates/production-параметрам; R-074/R-075 open; log-guard security verdict closed ACCEPT |
| Документы | `docs/status/BACKLOG.md`, `docs/risks/RISK_REGISTER.md`, `docs/tasks/TASK_HISTORY.md` |

## AUTONOMY-WSL-UNITS-001

| Поле | Значение |
|---|---|
| Цель | Восстановить регистрацию WSL user timer/service и установить причины отсутствия timer и `failed` service |
| Область | `autonomy/vps/wsl`, `~/.config/systemd/user`, systemd user journal |
| Итоговый статус | **PARTIAL/MITIGATED — main integrated; manual run completed; timer enabled/active with OnCalendar; real timer-triggered runs at 13:20:24 and 13:39:58; temporarily stopped for final re-enable** |
| Доказательства | `install.sh` added/run (idempotent, checks unit/dir ownership and group/other-writable mode bits via `find -perm /022`, links both units, no enable/start); timer `LoadState=loaded`, `UnitFileState=linked` before enable; `is-enabled` → `linked` exit 1; journal: a manually started timer ran 06:07–10:08 every 30 min, stopped 10:17; service exit 2 cause = `orchestrator must run on main`; ExecStart/venv/claude/env/`systemd-analyze verify` clean; service reset to inactive (`Result=success`, `ExecMainStatus=0`); WSL package unit tests 13 passed, ruff clean; security audit ACCEPT with minors M2–M4 — M2 mode-bit checks implemented, M3 env 0600 documented, M4 monotonic-timer caveat documented; independent code review initially rejected the invalid `-o`/`-g` permission test, fixed and delta **ACCEPT**; after OnCalendar fix timer enabled/active and triggered service at 13:20:24/13:39:58; second run completed `ARCADE-THROTTLE-FAILOPEN-COUNTER-001` (`92f212d`). |
| Остаётся | Final re-enable after clean main/docs commit; verify `is-enabled`, `is-active`, `list-timers`, next elapse; keep actual timer-run journal evidence; autonomy is claimed only after this final check |
| Документы | `autonomy/vps/wsl/install.sh`, `docs/handoff/NOW.md`, R-076 |

## ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001

| Поле | Значение |
|---|---|
| Цель | Закрыть R-059 (IP-secondary для read/command/leave) и bool-coercion `ready` |
| Область | `apps/rooms/api/views.py`, `apps/rooms/services/rooms.py`, `config/settings/base.py`, `tests/integration/test_live_rooms.py` |
| Итоговый статус | **TECHNICALLY ACCEPTED FOR DEVELOPMENT (owner 2026-11-29) / NOT PRODUCTION READY / FINAL OWNER ACCEPTANCE OPEN; R-074/R-075 open** |
| Доказательства | 5 implementation tests + 2 R-074/R-075 verification tests (`test_live_rooms.py` 32 tests); broader live-room набор 62 passed; ruff/format/mypy/makemigrations clean; full gate **1462 tests: 1441 passed, 21 skipped, 0 failed/errors, exit 0, 1656.27 s**; isolated live-room E2E **4 passed, exit 0, 340.01 s**; code review и security audit — **ACCEPT**. R-074/R-075 check: 1799/1800 boundary pass, fail-open read+command pass; poll 1200 ms, 1800/min = 3 full rooms/IP, 4+ false 429; prod nginx template 0 bytes — both risks open (`ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001_R074_R075_VERIFICATION.md`) |
| Остаётся | Bets owner decision; GET read_room side effect; per-phase timeout; IP-rate tuning не load-tested (R-074); staging/production NOT TESTED |
| Документы | `docs/foundation/ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001_REPORT.md`, `docs/tasks/ARCADE-LIVE-ROOM-SECONDARY-THROTTLE-001_PLAN.md` |

## ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001

| Поле | Значение |
|---|---|
| Цель | Закрыть P0/P1 карточки: 16:9 cover/placeholder, Play CTA, clamp 120, duration §2.8, home hierarchy; проверить LR-3 host-loss в fresh isolated runtime |
| Область | `apps/catalog` service/templates, `apps/i18n` data migration, integration/browser tests, isolated compose/nginx/script; recovery `3dbca57`, final code `37df8d7` |
| Итоговый статус | **ACCEPTED (owner product acceptance 2026-11-29); technical evidence: independent code review + security audit ACCEPT** |
| Доказательства | Real cover/placeholder/Play at 360/768/1280; description 120/121 boundary; duration 5/6/15/16/30/31; home hero<genres<popular<rated<new<cta; canonical `whos_undercover_live` imported/published via real pipeline and host-loss test passed in `ba-e2e`; targeted integration 103 + new cases; card browser 15/15 in 189 s; full isolated E2E **59 passed, exit 0, 959.51 s**; fresh-DB gate **1454 passed, 21 skipped, exit 0, 990.25 s**; ruff/format/mypy/makemigrations clean; two canonical published games after teardown |
| Исправлено | Card experience; batched storage-checked cover; fail-safe card fixture cleanup by suffix; project-aware E2E compose helper; probe port derived from base URL |
| Остаётся | R-071 cover exists() cost/onerror race; R-072 i18n override caveat; staging/production run not performed; pre-existing dev worker/readyz |
| Документы | `docs/foundation/ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001_REPORT.md`, `docs/review/ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001/` |

## ARCADE-PUBLIC-PLATFORM-ACCEPTANCE-STAGE-001

| Поле | Значение |
|---|---|
| Цель | Подготовить публичную витрину и доказательства к owner acceptance: data hygiene, E2E fixture reliability, live SEO, visual acceptance, residuals и LR-3 decision |
| Область | dev catalog/test fixtures, `tests/e2e`, `apps/catalog` tag/reset hardening, real HTTP SEO, screenshots, docs |
| Итоговый статус | **TECHNICAL PACKAGE COMPLETE — independent QA PASS WITH RESERVATIONS; product acceptance owner** |
| Доказательства | Published catalog exactly two real games, genres `['casual']`, sitemaps 5 URLs/language; 15 e2ecrm archived, probe archived/self-cleaned, 16 test runtime dirs removed, CRM fixture genre/runtime leak fixed (`705d262`); targeted CRM 4/4, probe 6/6; independent QA 50/50 targeted unit+integration and 11/11 targeted browser E2E with clean post-run surface; two fresh-DB gates at `705d262` **1424 passed, 20 skipped, 1 warning, exit 0** each (1375.06 s, 1461.34 s); full E2E **43 passed, 1 failed (LR-3) 923.96 s — not overall PASS**; SEO live audit; visual report; LR-3 A/B package; lint/mypy/Django check clean; stack core healthy, worker unhealthy pre-existing; code reviewer ACCEPT (`705d262`), security ACCEPT WITH RESERVATIONS (dev-only) |
| Документы | `docs/foundation/ARCADE-PUBLIC-DATA-HYGIENE_REPORT.md`, `ARCADE-E2E-FIXTURE-RELIABILITY_REPORT.md`, `ARCADE-SEO-TECH-ACCEPTANCE-001_REPORT.md`, `ARCADE-PUBLIC-CATALOG-VISUAL-ACCEPTANCE_REPORT.md`, `ARCADE-QUALITY-RESIDUALS-AUDIT.md`, `ARCADE-LR3-E2E-DECISION_PACKAGE.md` |

## ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001

| Поле | Значение |
|---|---|
| Цель | Проверить reliability-фиксы, каталоговый вертикал filters/search/SEO/i18n/a11y и security-hardening языковых override |
| Область | step-up/session clock, `apps/catalog`, `apps/i18n` data migrations, `portal_urls`, E2E conftest/fixtures, 360/390/768/1280 layouts |
| Итоговый статус | **IN PROGRESS — technical closeout; product acceptance owner** (`58b6ca4`, `9deb6b4`, `e06307c`, `1d4ac64`, `8849dee`, `03e709d`); code review ACCEPT WITH RESERVATIONS (SEO reservation closed), security ACCEPT (control-char reservation closed), QA PASS WITH RESERVATIONS (168/168 targeted integration, 11/11 targeted browser) |
| Доказательства | Gates at `d074b4e`: 1409/19 exit 0 twice; integration after fixes exit 0; final gates **1418 passed, 20 skipped, exit 0** twice (1021.97 s / 867.18 s); full browser E2E 43/44 in 724.90 s (LR-3 blocker); catalog filter E2E 6/6; genre 2/2; lint/types/check/makemigrations clean; 8 screenshots |
| Исправлено | clock-skew tolerance and frozen activation clock; language filter on effective supported languages; explicit empty states; query-preserving canonical/hreflang; EN/RU public strings; 360px header; local-path traversal validation |
| Остаётся | `LIVE_ROOM_GAMES` / `V_PUBLISHED_UPDATE_BLOCKED` E2E blocker; filtered-URL SEO and empty-search product policy owner decisions; non-blocking reviewer/security/QA notes |
| Документы | `docs/foundation/ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001_REPORT.md`, screenshots `docs/review/ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001/` |

## ARCADE-P4 — hardening and first game

| Поле | Значение |
|---|---|
| Цель | Проверить R-033/R-037/R-041/R-042, resilience и первую реальную игру |
| Область | ZIP quota/retention, isolated worker, CRM import/publish, public iframe/SDK, update/rollback, mobile/console |
| Итоговый статус | **IMPLEMENTED / TECHNICAL REVIEW**; product/staging/legal — owner |
| Доказательства | fresh **966/12**, E2E **18**, live worker import 131 ms, result `saved/rank 1`, leaderboard 200, v1.1.0/rollback, bad ZIP `V_MANIFEST_SCHEMA` |
| Исправлено | media 0644/403; отсутствие cover/screenshots на detail; HTMX inline style/CSP; 360px header overflow |
| Остаётся | staging `.env.staging` NOT TESTED; hard FS quota/load NOT TESTED; original P3 reviewer JSON not persisted |
| Документы | `docs/foundation/ARCADE_P4_ACCEPTANCE_REPORT.md`, `docs/foundation/ARCADE_P4_PROGRESS.md`, `docs/audits/ZIP_WORKER_REVIEW_EVIDENCE.md`, `docs/audits/R-041_SYNC_WAIT_ANALYSIS.md` |

## ARCADE-P5 — Archer

| Поле | Значение |
|---|---|
| Цель | проверить полноценную игру Archer и интеграцию |
| Область | physics/combo/SDK/package/locales/assets/live CRM/runtime |
| Итоговый статус | **IMPLEMENTED / LIVE DEV E2E PASS / PRO REVIEW ACCEPT**; product/staging/prod owner |
| Доказательства | Node 11, package 14, import 1, fresh 981/12, E2E 18; live result 156 rank 3; 321/214/156 leaderboard; rollback/republish |
| Найдено/исправлено | HUD behind start, pause label, stage aspect, bow arc, end-event drop, RNG identity/range, idle-gap threshold, offline handling |
| Остаётся | source prototype absent; staging/production; non-Chromium; real network fault injection |
| Документы | `docs/foundation/ARCHER_ACCEPTANCE_REPORT.md`, `ARCHER_GAME_SPEC.md`, `ARCHER_PROGRESS.md` |

## BA-AUDIT-002

| Поле | Значение |
|---|---|
| Цель | Повторный независимый аудит реализации после BA-FIX-001 и утверждённых решений владельца |
| Область | Accept-Language, middleware, языковые URL, `Content-Language`, кэш активных языков, readiness, тесты |
| Итоговый статус | **COMPLETED** (аудит); на момент отчёта BA-FIX-001 **не готов к закрытию** |
| Блокирующее замечание | D-001: обход проверки активного `en` через `QuerySet.update()`/`bulk_update()` из-за TTL-кэша `i18n:active_codes` |
| Другие замечания | D-006 — транзакционная инвалидация кэша; D-002 — региональный `q=0`; D-003 — неполное покрытие тестами; D-004/A-007 — смешанный diff; D-005 — внутренний API Django |
| Что исправлено | D-001/D-006 отмечены как Fixed последующими решениями/работами; BA-FIX-001 остаётся открытым; точная хронология — в `TASK_HISTORY.md` |
| Что остаётся | BA-FIX-001 **NOT_ACCEPTED**; A-007 (разделение diff) остаётся процессным вопросом; BA-STAGE-1.1 **NOT_ACCEPTED** |
| Связанные документы | `docs/status/PROJECT_STATUS.md`, `docs/decisions/OWNER_DECISIONS.md`, `docs/risks/RISK_REGISTER.md` |
| Примечание | В `reports/BA_AUDIT_20261118_162920.zip` находится generated-отчёт BA-FIX-001, а не полный отчёт BA-AUDIT-002. Не использовать его как замену реестру. |

Критические замечания BA-AUDIT-002: D-001 (блокирующее на момент аудита).
Некритические/процессные: D-002, D-003, D-004/A-007, D-005.

## BA-AUDIT-003

| Поле | Значение |
|---|---|
| Цель | Независимая проверка BA-FIX-003 и отсутствия регрессий после последних изменений |
| Область | helper получения активных языков, middleware, root redirect, 503/406/404/302, `Vary`, тестовая изоляция, Git, остаточные риски |
| Итоговый статус | **COMPLETED** (аудит); BA-FIX-003 **ACCEPTED** с некритичными замечаниями |
| Блокирующие замечания | Не обнаружены |
| AUD3-001 | Широкие `except Exception` могут скрывать программные ошибки; некритичное замечание |
| AUD3-002 | `portal_urls.language_url` не защищён от отказа cache/DB; возможен HTTP 500; некритичное замечание/остаточный риск |
| AUD3-003 | Error-тесты используют monkeypatch, а не реальный отказ Redis/DB; ограничение доказательной базы |
| AUD3-004 | В предыдущем отчёте `views.py` был неверно обозначен `M`; фактически untracked `??` |
| AUD3-005 | Тестовая изоляция улучшена, но часть error-состояний остаётся модельной |
| Что исправлено | BA-FIX-003 **ACCEPTED** с некритичными замечаниями; AUD3-001/AUD3-002 закрыты технически в BA-I18N-002 |
| Что остаётся | AUD3-003/AUD3-005 и R-003/R-004/R-005; BA-FIX-001 **NOT_ACCEPTED**; BA-STAGE-1.1 **NOT_ACCEPTED** |
| Связанные документы | `docs/risks/RISK_REGISTER.md`, `docs/status/PROJECT_STATUS.md` |
| Примечание | «Готов с некритичными замечаниями» относится к BA-FIX-003, а не к BA-STAGE-1.1. |

## BA-DOC-AUDIT-001

| Поле | Значение |
|---|---|
| Цель | Инвентаризация документации и сохранённого контекста BA и AI Dev |
| Область | `CLAUDE.md`, `technical_specification/`, `docs/`, `reports/`, `.claude/`, AI Dev handoff/проектные документы, Git-состояние |
| Итоговый статус | **COMPLETED** (аудит); выявлены существенные документальные пробелы |
| Основные выводы | Нет постоянного реестра решений владельца, аудитов, рисков, статуса и истории задач; `docs/` в BA в основном пуст; specs в BA untracked; старый generated-отчёт устарел; AI Dev документирует AI-среду, но не текущий BA; инструкции о «замороженном BA» устарели |
| Блокирующие замечания | Нет технического блокера; документальный контекст недостаточен для надёжного восстановления |
| Что исправлено | Documentation Block 1 (BA-DOC-001 + FIX-01/02/03) **ACCEPTED**; BA-DOC-002 актуализировал шесть документов |
| Что остаётся | Устаревшие README/CLAUDE/.claude/README и AI Dev-статус; вопросы SDK/ENV, BA-GAME, Git/backup; документальная приёмка не закрывает технические этапы |
| Связанные документы | Все документы в `docs/status`, `docs/decisions`, `docs/audits`, `docs/risks`, `docs/tasks`, `docs/handoff` |

## BA-AUDIT-APP-F — предыдущий аудит App F

| Поле | Значение |
|---|---|
| Тип | Статический аудит фактической реализации App F (отчёт агента; не приёмка) |
| Цель | Проверить postMessage, origin/source, sessionId/requestId, JSON Schema, rate limit, idempotency, состояния сессии, submit/leaderboard/storage и EventLog |
| Область | `apps/gameplay`, SDK, host protocol, player/iframe, `apps/core/contracts.py`, `schemas/messages/*.json`, `schemas/eventlog.json`, `config/settings/base.py` |
| Итоговый статус | **COMPLETED** (аудит); вывод: **App F runtime не реализован**; App F не готов к приёмке |
| Фактический результат | `apps/gameplay`, `sdk/1.1.0/ba-sdk.js`, `static/src/js/host_protocol.js`, `static/src/js/player.js` и iframe-страница пусты/0 байт; существуют только draft-схемы, `apps/core/contracts.py` и contract-тесты |
| Что не подтверждено | postMessage/origin/source, sessionId/requestId, lifecycle, idempotency, rate/size, server-side trust, EventLog в runtime, leaderboard/storage, browser/E2E |
| Отчёт | `docs/foundation/BA-AUDIT-APP-F-REPORT.md` (2026-11-19) |
| Примечание | Это существующий отчёт; BA-DOC-002 повторно аудит не выполнял. Наличие схем/валидатора не является доказательством сквозной системы |

## BA-FOUNDATION-001 — статус проверки, не аудит

| Поле | Значение |
|---|---|
| Тип | Отчёт о работе над фундаментом этапа 0; не независимый аудит |
| Цель | Закрыть подтверждённые дефекты этапа 0 без новых нормативных решений |
| Результат | JSON Schema manifest/catalog/eventLog; DRF deny-by-default; nginx listener healthcheck; architecture/API/runbooks; тесты/миграции/dev-стек/backup |
| Статус | **COMPLETED** (работа); **не ACCEPTED**; отчёт Partial/Blocked; этап 0 не закрыт |
| Дата | 2026-11-19 |
| Отчёт | `BA-FOUNDATION-001_REPORT.md` в корне; запрошенный `docs/foundation/BA-FOUNDATION-001_REPORT.md` отсутствует |
| Ограничения | BA-SDK/ENV, sessionId conflict, message schemas, SQL/App J, production infra, Docker digest; независимая проверка выявила ограничения, отдельный отчёт независимой проверки в файлах не найден |
| Примечание | Не включать в AUDIT_REGISTER как независимый аудит без первичного отчёта |

## BA-APPF-001 — подготовка решений, не аудит

| Поле | Значение |
|---|---|
| Тип | DRAFT/PREP-документ; не аудит и не приёмка |
| Результат | 45 решений `APPF-DEC-001`…`045`; 29 Blocker; 17 вопросов владельцу |
| Статус | **COMPLETED** (подготовка); **не ACCEPTED**; BA-APPF-002 **NOT_STARTED** |
| Отчёт | `docs/foundation/BA-APPF-001_DESIGN_DECISIONS.md` |
| Примечание | Ни одно предложение не является решением владельца |

## BA-I18N-002 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация/self-check; не независимый аудит |
| Результат | R-006/R-007 закрыты: `language_registry` переживает cache failure, `language_url` безопасен, middleware/root ловят только `LanguageRegistryUnavailable`; regression-тесты |
| Статус | **COMPLETED** (работы); не `ACCEPTED`; 147 tests, lint/mypy clean |
| Ограничение | R-003/R-004/R-005 и R-002 с ограниченной доказательной базой не закрыты |
| Источник | `TASK_HISTORY.md`, `tests/integration/test_language_registry.py`, `tests/integration/test_core.py` |

## BA-STAGE-1.2-E2E — browser-проверка, не аудит

| Поле | Значение |
|---|---|
| Тип | Browser/E2E self-check на dev-стеке; не независимый аудит |
| Результат | 11 E2E passed: шесть языков, root redirect, 404, language switcher, 360px, healthz; обычный suite — 147 passed, 1 skipped |
| Статус | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; не `ACCEPTED`; CI browser E2E не запускает |
| Ограничение | E2E требует живого dev-стека, Playwright и TLS ignore; не заменяет приёмку |
| Источник | `tests/e2e/test_portal_shell_e2e.py` |

## BA-STAGE-2.1 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация/self-check §2.10; не независимый аудит и не приёмка |
| Результат | `accounts.0002`; модели профиля/email/nickname/token/anonymous/legal; регистрация/вход/выход; email verification; password reset; профиль; password change; export; deletion request/cancel + Celery anonymization; Argon2id/HIBP-hook/rate limits/CSRF |
| Статус | **PARTIAL** (работы); core проверен, приёмка §2.10 не выполнена |
| Доказательства | `tests/integration/test_accounts.py` (17), `tests/unit/test_account_services.py` (4); full suite — см. фактический прогон в отчёте; lint/mypy/check/migrations — фактические результаты в `docs/foundation/BA-STAGE-2.1_REPORT.md` |
| Ограничения | Нет утверждённых legal texts/versions; нет моделей истории игр/рекордов и игрового cleanup; нет bounce/provider; `AnonymousIdentity` не подключена к subject-запросам; 2FA персонала — отдельный пакет |
| Источник | `TASK_HISTORY.md`, `apps/accounts/**`, `docs/foundation/BA-STAGE-2.1_REPORT.md` |

## BA-STAGE-2.2 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация 2FA персонала; не независимый аудит и не приёмка |
| Результат | `accounts.0003`; `User.totp_secret`/`totp_last_counter`; `RecoveryCode`; TOTP enrollment/verify/recovery/disable; replay-protection; staff-middleware; email notice |
| Статус | **PARTIAL** (работы); 6 integration tests; full suite 173 passed, 1 skipped |
| Ограничения | Нет owner offline recovery, журнала входов/SecurityEvent в БД, ролей/CRM step-up и browser E2E; TOTP-секрет хранится как base32 |
| Источник | `TASK_HISTORY.md`, `apps/accounts/services/two_factor.py`, `tests/integration/test_two_factor.py`, `docs/foundation/BA-STAGE-2.2_REPORT.md` |

## BA-STAGE-2.3 — browser E2E, не аудит

| Поле | Значение |
|---|---|
| Тип | Browser/E2E self-check аккаунтов на dev-стеке; не независимый аудит |
| Результат | `tests/e2e/test_accounts_e2e.py`: 2 passed; полный E2E — 13 passed (11 shell + 2 account) |
| Статус | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; не `ACCEPTED`; CI E2E не запускает |
| Ограничение | Создаёт уникального dev-пользователя; повторный прогон зависит от rate limit 3/day; 2FA E2E staff не покрыт |
| Источник | `TASK_HISTORY.md`, `tests/e2e/test_accounts_e2e.py`, `docs/foundation/BA-STAGE-2.3_REPORT.md` |

## BA-STAGE-2.4 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация 2FA completion; не независимый аудит |
| Результат | `accounts.0004`; `OwnerRecoveryCode`; `LoginEvent`; owner recovery → обязательный re-enrollment; regeneration recovery-кодов; события login/2FA/recovery |
| Статус | **PARTIAL** (работы); 9 2FA integration tests; full suite 176 passed, 2 skipped |
| Ограничения | Роли/CRM step-up, уведомления о смене ролей, encryption TOTP-секрета и retention cleanup остаются |
| Источник | `TASK_HISTORY.md`, `apps/accounts/services/two_factor.py`, `apps/accounts/services/audit.py`, `tests/integration/test_two_factor.py`, `docs/foundation/BA-STAGE-2.4_REPORT.md` |

## BA-STAGE-2.5 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация account retention; не независимый аудит |
| Результат | Celery Beat `accounts.cleanup_expired_account_records`: expired `AnonymousIdentity`/`AccountToken`, `LoginEvent` >365 дней, expired `NicknameReservation`; `NICKNAME_RESERVATION_DAYS=730`; 1 integration test |
| Статус | **PARTIAL** (работы); full suite 177 passed, 2 skipped |
| Ограничения | `SecurityEvent`/`GameStorage`/`GameSession`/mail/backup/consent сроки не покрыты |
| Источник | `TASK_HISTORY.md`, `apps/accounts/tasks.py`, `tests/integration/test_account_retention.py`, `docs/foundation/BA-STAGE-2.5_REPORT.md` |

## BA-QUALITY-001 — coverage self-check, не аудит

| Поле | Значение |
|---|---|
| Тип | Технический замер coverage/CI-порог; не независимый аудит |
| Результат | `make coverage`; 2594 statements, 476 missed, **81.65 %**, порог 70 %; 177 passed, 2 skipped |
| Низкие модули | `hibp.py` 39 %, `health.py` 59 %, `ba_i18n.py` 63 %, `coverage.py` 36 %, `theme/views.py` 40 %, `storage.py` 0 % |
| Статус | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; не приёмка §2.26 |
| Источник | `TASK_HISTORY.md`, `pyproject.toml`, `Makefile`, `docs/foundation/BA-QUALITY-001_REPORT.md` |

## BA-CATALOG-001 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация публичного каталога; не независимый аудит |
| Результат | `apps/catalog/services/catalog.py`; published-only list; genre/mobile/duration/q/sort; localized detail с fallback `en`; genre page; HTMX partial; home cards; 5 integration tests |
| Статус | **PARTIAL** (работы); full suite 182 passed, 2 skipped |
| Ограничения | Нет tags/доп. жанров (M2M), FTS/`pg_trgm`, ratings/popularity, coverage badge, play runtime |
| Источник | `TASK_HISTORY.md`, `tests/integration/test_catalog_public.py`, `docs/foundation/BA-CATALOG-001_REPORT.md` |

## BA-CATALOG-002 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация M2M жанров/тегов; не независимый аудит |
| Результат | `catalog.0003`; `GameGenre`/`GameTag`; `Game.additional_genres`/`tags`; фильтры по доп. жанру и мультивыбору тегов; 6 integration tests |
| Статус | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; full suite 183 passed, 2 skipped |
| Ограничения | FTS/`pg_trgm`, ratings/popularity/coverage badge/play не покрыты |
| Источник | `TASK_HISTORY.md`, `tests/integration/test_catalog_public.py`, `docs/foundation/BA-CATALOG-002_REPORT.md` |

## BA-CATALOG-003 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация FTS/trigram; не независимый аудит |
| Результат | `SearchVector`/`SearchQuery` по name/short_description/description, `TrigramSimilarity`, fallback `icontains`; config из `Language.fts_config`/`simple`; 7 integration tests |
| Статус | **PARTIAL**; full suite 184 passed, 2 skipped |
| Ограничения | `search_vector` не заполняется, GIN по выражению нет, `unaccent`/ranking не применены |
| Источник | `TASK_HISTORY.md`, `apps/catalog/services/catalog.py`, `tests/integration/test_catalog_public.py`, `docs/foundation/BA-CATALOG-003_REPORT.md` |

## BA-CATALOG-004 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация persisted `search_vector`; не независимый аудит |
| Результат | post_save signal (SearchVector A/B/C, simple); `catalog.0004` backfill; stored vector + GIN в поиске; тест заполнения |
| Статус | **PARTIAL**; full suite 184 passed, 2 skipped |
| Ограничения | Нет `unaccent`, `SearchRank`, bulk/import refresh и проверки плана на объёме |
| Источник | `TASK_HISTORY.md`, `apps/catalog/signals.py`, `catalog/0004`, `docs/foundation/BA-CATALOG-004_REPORT.md` |

## BA-CATALOG-005 — техническая работа, не аудит

| Поле | Значение |
|---|---|
| Тип | Техническая реализация unaccent/ranking/bulk refresh; не независимый аудит |
| Результат | `Unaccent` Func в vector/query; `SearchRank`; Celery Beat `catalog.refresh_catalog_search_vectors`; backfill `catalog.0005`; 8 tests |
| Статус | **IMPLEMENTED / AWAITING INDEPENDENT REVIEW**; full suite 185 passed, 2 skipped |
| Ограничения | Нет benchmark/EXPLAIN на объёме, ratings/popularity/play |
| Источник | `TASK_HISTORY.md`, `apps/catalog/services/search.py`, `catalog/0005`, `docs/foundation/BA-CATALOG-005_REPORT.md` |

## Соотношение с BA-AUDIT-001

BA-AUDIT-001 (предшествующий аудит) выявил A-001–A-007 и стал основанием BA-FIX-001. Его постоянный отдельный файл в проекте отсутствует; сведения сохраняются в истории работ и в `TASK_HISTORY.md`. Он не является формальной приёмкой BA-STAGE-1.1.

## Пробелы доказательной базы

- Отдельные первичные отчёты BA-FIX-001 (i18n), BA-FIX-002, BA-FIX-003,
  BA-AUDIT-002, BA-AUDIT-003 и BA-STAGE-1.1 в файлах не найдены; записи
  реестров являются вторичными источниками и не выдаются за полный лог.
- `reports/BA_AUDIT_20261118_162920.zip` — generated-отчёт, в котором
  BA-FIX-001 обозначен как настройка AI-среды; это не отчёт об
  i18n-исправлениях и не доказательство приёмки.
- Наличие JSON Schema/валидатора App F не является доказательством работающей
  реализации; см. `BA-AUDIT-APP-F-REPORT.md`.

## BA-FOUNDATION-002 — пакет для независимого аудита

| Поле | Значение |
|---|---|
| Тип | Не аудит; подготовительный пакет BA-FOUNDATION-002 |
| Цель | Подготовить DRAFT SDK/ENV, message schemas, проектную схему БД/ERD, App J mapping, digest/CI для независимой проверки |
| Итоговый статус | Partial/Blocked; независимая проверка ещё не выполнена |
| Блокеры | отсутствие оригиналов BA-SDK-1.1/BA-ENV-1.1, неутверждённые payload-схемы, неполная production-инфраструктура, base image digest |
| Артефакты | `docs/contracts/`, `docs/foundation/`, `schemas/messages/`, `docs/foundation/BA-FOUNDATION-002_REPORT.md` (запрошенный `reports/...` заблокирован guard-хуком) |
| Примечание | Не считать этот раздел независимым аудитом или приёмкой этапа 0 |

## BA-AUTONOMY-003 — AI infrastructure (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая работа по AI-инфраструктуре; не независимый аудит этапа |
| Цель | Pro text-only планирование/review, Flash-исполнение; guards; изоляция `ba`/`ai-dev`; NOW; указатели |
| Результат | `ba-plan`; обновлены skills/agents/settings; `bash_guard.py`; `ai-dev/.claude` guard; `NOW.md`; docs pointer fixes; `ANTHROPIC_DEFAULT_OPUS_MODEL=deepseek-v4-pro` |
| Проверки | `make test` 185 passed, 2 skipped; `make lint` 333; `make types` 316; guard tests 19/19 и 16/16 |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | Независимый Pro security-review — **accept** (2026-11-20); findings 1–8 исправлены; остаточный R-027 принят; owner acceptance pending |
| Ограничения | R-026 (Pro leading-only), R-027 (guard heuristic), R-028 (ai-dev registration), R-029 (context drift) |
| Источник | `TASK_HISTORY.md`, `docs/tasks/BA-AUTONOMY-003_PLAN.md`, `docs/foundation/BA-AUTONOMY-003_REPORT.md` |

## APPF-SESSION-001 — серверный session/ticket срез App F (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация App F §2.12.1–2.12.4; не независимый аудит этапа |
| Цель | GameSession, одноразовый launch ticket, активация, heartbeat, CSRF, throttle, лимит ≤3 активных |
| Результат | Модель + миграции 0001/0002; сервисы; `POST /api/v1/sessions`, `/activate`, `/heartbeat`; 24 integration tests (3 конкурентных); исправлен обход лимита через активацию и дефект миграции свежей БД |
| Проверки | `pytest` 209 passed, 2 skipped; модуль 24 passed; `make lint` 335; `make types` 317; `makemigrations --check` — no changes; `migrate --plan` — пусто; `./verify_stack.sh` — здоров |
| Статус | **ACCEPTED владельцем 2026-11-20** (OD-STATUS-007); evidence — `APPF-SESSION-001_REVIEW_EVIDENCE.md` |
| Review | `code-reviewer` + `security-auditor` (deepseek-v4-pro, text-only) — оба **accept** после раунда исправлений (throttle по живой identity, конкурентные тесты, None-guard) |
| Ограничения | subject без FK до DB-001; [PROP]-контракт context; retention GameSession §2.22; R-030; graph-правка `catalog.0001` — осознанное исключение |
| Источник | `TASK_HISTORY.md`, `docs/tasks/APPF-SESSION-001_PLAN.md`, `docs/foundation/APPF-SESSION-001_REPORT.md` |

## APPF-SESSION-002 — throttle hardening (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация Приложения E; не аудит этапа |
| Цель | subject/IP-лимиты, heartbeat на сессию, structured 429, redis-throttle, реальный IP |
| Результат | Throttle-классы, ClientIPMiddleware, exceptions handler, redis-throttle, +13 тестов |
| Проверки | 37 session tests; полный suite 241/2 skipped; lint/types/migrations; XFF end-to-end |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | code-reviewer/security-auditor — блокеров нет; staging smoke и узкий TRUSTED_PROXY_IPS — pre-prod |
| Источник | `docs/foundation/APPF-SESSION-002_REPORT.md` |

## APPF-RESULT-001 — результат и рекорды (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.11–§2.13/§2.22–§2.23; не аудит этапа |
| Цель | `POST /sessions/{id}/result`, GameResult, LeaderboardEntry, DB-001/002/003 |
| Результат | Модели/миграции 0003–0005, API, триггеры, идемпотентность, 19 tests (100 parallel) |
| Проверки | 19 result tests; полный suite 241/2 skipped; lint/types/migrations |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | code-reviewer/security-auditor — **accept**, блокеров нет; retention JSONB — owner |
| Источник | `docs/foundation/APPF-RESULT-001_REPORT.md` |

## APPF-LEADERBOARD-001 — публичный API рекордов (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.11/§2.23; не аудит этапа |
| Результат | `GET games/{id}/leaderboard?limit=10|100`, `/me/best`; порядок/tie-break, me, published-only, read-throttle |
| Проверки | 7 tests; полный suite 260/2 skipped; lint/types |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | code-reviewer/security-auditor — **accept**; nickname-публичность — owner-верификация |
| Источник | `docs/foundation/APPF-LEADERBOARD-001_REPORT.md` |

## APPF-STORAGE-001 — хранилище игры (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.22/§2.23; DB-008 делегирован |
| Результат | `GET/PUT games/{id}/storage`; 64 КиБ, revision/If-Match, TTL гостя, активная сессия + 60/min, trigger `pg_column_size` |
| Проверки | 12 tests (гонка create, cleanup); полный suite 260/2 skipped; lint/types/migrations |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | code-reviewer/security-auditor — **accept** после устранения blockers; sliding TTL/retention — owner |
| Источник | `docs/foundation/APPF-STORAGE-001_REPORT.md` |

## APPF-PLAYTIME-001 — подтверждённое игровое время (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.12.3; не аудит этапа |
| Результат | `UserGamePlaytime`, зачёт credited_ms только mode=user, удаление при анонимизации, race-safe upsert |
| Проверки | 40 session tests (включая параллельные heartbeat); full 273/2 skipped; lint/types/migrations |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | code-reviewer/security-auditor — **accept** |
| Источник | `docs/foundation/APPF-PLAYTIME-001_REPORT.md` |

## APPF-RATINGS-001 — оценки игр (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.9; не аудит этапа |
| Результат | `GameRatingVote`/`GameRatingAggregate`, порог playtime, возраст, 1/24ч, 5/30д, 20/сутки, транзакционный агрегат, публичный summary |
| Проверки | 10 tests (включая гонки); full 273/2 skipped; lint/types/migrations |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | code-reviewer/security-auditor — **accept**; антифрод §2.9.6 — owner-gap |
| Источник | `docs/foundation/APPF-RATINGS-001_REPORT.md` |

## APPF-POPULARITY-001 — популярность и close (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.8; не аудит этапа |
| Результат | `GamePlayCredit`/`GameDailyStats`, зачёт завершения (≥15 с, user/guest, окно 30 мин), `POST /sessions/{id}/close`, серверная длительность в гейте |
| Проверки | 8 tests (гонки, UTC-границы, expired heartbeat, ownership); full 281/2 skipped; lint/types/migrations |
| Статус | **IMPLEMENTED / AWAITING OWNER ACCEPTANCE** |
| Review | code-reviewer/security-auditor — **accept**; R-032 guest identity inflation — owner-gap |
| Источник | `docs/foundation/APPF-POPULARITY-001_REPORT.md` |

## BA-ZIP-PREFLIGHT-001 — безопасная проверка ZIP (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.14.2/§2.14.7; не аудит этапа |
| Результат | Metadata-only `preflight_zip`: пути/типы/лимиты/коллизии/расширения/служебные файлы, SHA-256, стабильные diagnostics; без распаковки и исполнения |
| Проверки | 16 unit tests (path traversal, canonical/duplicate, symlink, encryption, forged sizes, NFKC, ZIP bomb, DD/ZIP64); full suite 297/2 skipped; ruff/mypy зелёные |
| Статус | **TECHNICALLY ACCEPTED** (agent, OD-TECH-001); продуктовая приёмка — владелец |
| Review | code-reviewer — **accept**; security-auditor — **ACCEPT** после исправления M-1/M-2/m-1/m-3/m-6; остаток O-1…O-5/m-4…m-7 — R-034 (non-blocking) |
| Источник | `docs/foundation/BA-ZIP-PREFLIGHT-001_REPORT.md` |

## BA-ZIP-EXTRACT-001 — безопасная распаковка ZIP (техническая работа)

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.14.2; не аудит этапа |
| Результат | Повторный preflight; streaming 64 КиБ; независимый byte count; лимиты 20/100 МБ, 2000 файлов; CRC; канонические пути; prefix-конфликты; O_EXCL/O_NOFOLLOW; atomic rename; cleanup |
| Проверки | 11 unit tests (valid/hashes, limits, CRC, prefix, deep path/dirs, mutable data, destination exists, deadline/cleanup, symlink preflight); full 308/2 skipped; ruff/mypy |
| Статус | **TECHNICALLY ACCEPTED** (agent, OD-TECH-001); продуктовая приёмка — владелец |
| Review | security-auditor — **ACCEPT** после MINOR-1…6/A/B; остаток durability/error taxonomy — R-035 |
| Источник | `docs/foundation/BA-ZIP-EXTRACT-001_REPORT.md` |

## BA-ZIP-WORKER-001 — изолированный extraction worker

| Поле | Значение |
|---|---|
| Тип | Техническая реализация §2.14.2; не аудит этапа |
| Результат | Отдельный `zip-worker` в `zipnet` только с broker; prefork 1; read_only/cap_drop/no-new-privileges/pids/mem/cpus/tmpfs; uploads ro / artifacts rw; O_NOFOLLOW/O_NONBLOCK + fstat + `/proc/self/fd`; flock; statvfs; ATTEMPTS/quarantine; CANCEL + cancel_check; JSON-аудит; cleanup |
| Проверки | 22 new tests; full 330/2 skipped; ruff/mypy; compose config; E2E web→zip-worker→COMPLETED; network probes (db/cache/internet gaierror); queue bindings zip/zip |
| Статус | **TECHNICALLY ACCEPTED** (agent, OD-TECH-001); продуктовая приёмка — владелец |
| Review | План: code/security **accept** after conditions; реализация: security **ACCEPT**, code **ACCEPT** с pre-existing R-036; остатки R-033/R-035/R-036/R-037 |
| Источник | `docs/foundation/BA-ZIP-WORKER-001_REPORT.md` |

## BA-DEVCONTROL-001 — Telegram Dev Control

| Поле | Значение |
|---|---|
| Тип | Инфраструктурный компонент; не аудит этапа |
| Результат | Отдельный stdlib-сервис: owner-only Telegram long polling, команды/кнопки, `claude --bg`/agents/logs/stop, state/events/inbox, hooks Stop/PermissionRequest/SessionEnd, systemd unit |
| Проверки | 31 unit tests; full 360/3 skipped; ruff/mypy; live `--bg` probe; Stop hook `turn_done`; sandbox test runner (real test passed, exit 0, no leftovers); hardened permissions |
| Статус | **TECHNICALLY ACCEPTED** (agent); live Telegram/token setup pending |
| Review | code-reviewer — **ACCEPT**; security-auditor — **ACCEPT** после sandbox test runner, env/permissions hardening, git history narrowing; residual R-038/R-039 non-blocking |
| Источник | `docs/foundation/BA-DEVCONTROL-001_REPORT.md` |

## BA-ZIP-HARDENING-001 (R-035) — durability/error taxonomy

| Поле | Значение |
|---|---|
| Тип | Техническая hardening-работа; не аудит этапа |
| Результат | Method allowlist stored/deflate; fsync файлов + staging/destination dirs; fsync COMPLETED/ATTEMPTS/audit; read `X_ARCHIVE_BAD` / write `X_IO` |
| Проверки | 54 ZIP tests; full 369/3 skipped; ruff/mypy; benchmark 2000 files 7.7s |
| Статус | **TECHNICALLY ACCEPTED** (agent); product — owner |
| Review | code-reviewer — **ACCEPT**; security-auditor — **ACCEPT** (local method validation, CRC/truncation split, preflight allowlist, benchmark) |
| Остаток | Directory fsync best-effort; close OSError edge; per-file fsync overhead |
| Источник | `docs/foundation/BA-ZIP-HARDENING-001_REPORT.md` |

## BA-QUALITY-002 — search benchmark/GIN/coverage

| Поле | Значение |
|---|---|
| Тип | Техническая quality-работа; не аудит этапа |
| Результат | Dev-only benchmark/EXPLAIN; existing GIN search_vector подтверждён (10k FTS 2.4 мс); trigram/unaccent GIN не обоснован; coverage 90.88 %, <70 % нет |
| Проверки | 397/3 skipped; ruff/mypy; coverage 90.88 %; benchmark 1k/10k |
| Статус | **TECHNICALLY ACCEPTED** (agent); product — owner |
| Review | code-reviewer — **ACCEPT**; security-auditor — **ACCEPT** (dev-only guard, DDL cleanup, SQL constants) |
| Остаток | Full OR 10k ~150 мс — Seq Scan; изменение формы запроса — продуктовое решение |
| Источник | `docs/foundation/BA-QUALITY-002_REPORT.md` |

## R-036 — анализ глобального `CELERY_TASK_ACKS_LATE`

| Поле | Значение |
|---|---|
| Тип | Текстовый архитектурный анализ; не аудит этапа |
| Результат | Семантика ack/redelivery Celery 5.7+Redis, матрица задач, варианты A–F, рекомендация F; проверены defaults, visibility_timeout 3600, prefork/solo, идемпотентность |
| Статус | **ANALYSIS COMPLETED / AWAITING OWNER DECISION**; поведение не изменялось |
| Решение владельца | Phase 2 (idempotency + reject для backup/restore/anonymize), задержка redelivery, отдельный worker — не принято |
| Источник | `docs/foundation/R-036_ACKS_LATE_ANALYSIS.md` |

## R-036 Phase 1 — delivery observability (non-behavioral)

| Поле | Значение |
|---|---|
| Тип | Техническая наблюдаемость; не аудит этапа |
| Результат | `celery.task.received`/`failure`/`retry`/worker shutdown только с безопасными полями; docstrings R-036; 5 контрактных тестов; live `received` в worker |
| Проверки | 402 passed, 3 skipped; ruff/format/mypy clean |
| Статус | **TECHNICALLY ACCEPTED** (agent); поведение доставки не изменялось |
| Review | code-reviewer — **ACCEPT**; security-auditor — **ACCEPT**; minor fixes: lock, partial write, string hostname; residual — нет throttling fd-2 |
| Phase 2 | **AWAITING OWNER DECISION** (idempotency guards, reject, visibility timeout, worker) |
| Источник | `docs/foundation/R-036_PHASE1_REPORT.md` |

## BA-APPF-002 / DB-001 — tombstone-анонимизация сессий при удалении

| Поле | Значение |
|---|---|
| Тип | Техническая privacy-доработка approved DB-001; owner chose tombstone |
| Результат | Все сессии пользователя получают subject_type=deleted + random UUID; created/active aborted + ticket/binding cleared; finished/expired state kept; migration gameplay.0011 |
| Проверки | 403 passed, 3 skipped; ruff/format/mypy clean; makemigrations/migrate --plan clean; 0011 applied |
| Статус | **TECHNICALLY ACCEPTED** (agent); first review reject, re-review accept |
| Review | code-reviewer — **ACCEPT** (after tombstone/lock); security-auditor — **ACCEPT** (after tombstone/lock); blockers/majors нет |
| Остаток | Retention сессий/результатов APPF-OD-030 не утверждён; строгая гарантия после удаления — за счёт порядка row-lock, без DB-trigger |
| Источник | `docs/foundation/BA-APPF-002_DB001_SESSION_CLEANUP_REPORT.md` |

## BA-APPF-002 / DB-006 — immutable GameVersion

| Поле | Значение |
|---|---|
| Тип | Техническая integrity-доработка approved DB-006 |
| Результат | model `save()` guard + PostgreSQL trigger; content/hash/version immutable; audit FKs only unchanged/→NULL; SET_NULL user deletion works |
| Проверки | 419 passed, 3 skipped; ruff/format/mypy clean; 16 targeted tests; makemigrations/migrate --plan clean; 0006/0007 applied |
| Статус | **TECHNICALLY ACCEPTED** (agent) |
| Review | security-auditor — **ACCEPT**; code-reviewer — **ACCEPT** |
| Остаток | 0006/0007 intermediate; strict `manual_review_at`; `GameVersion.game` CASCADE/DB-004 вне scope |
| Источник | `docs/foundation/BA-APPF-002_DB006_REPORT.md` |

## BA-APPF-002 / DB-005 + DB-007 — public name и mode↔subject

| Поле | Значение |
|---|---|
| Тип | Schema/integrity доработка approved DB-005/007 |
| Результат | GameTranslation.name 60; GameSession CHECK user/guest/preview/autotest + deleted tombstone |
| Проверки | 433 passed, 3 skipped; 14 targeted; ruff/format/mypy clean; migrations 0008/0012 applied; makemigrations/migrate --plan clean |
| Статус | **TECHNICALLY ACCEPTED** (agent) |
| Review | code-reviewer/security-auditor — см. итог |
| Остаток | DB-005 precheck блокирует длинные имена без truncation; tombstone aggregates/mode immutability — отдельные срезы; preview/autotest creation flow отсутствует |
| Источник | `docs/foundation/BA-APPF-002_DB005_DB007_REPORT.md` |

## BA-APPF-002 / DB-004 + DB-001/DB-007 residuals

| Поле | Значение |
|---|---|
| Тип | Integrity/privacy residual доработка |
| Результат | Game identity immutable после публикации + DELETE forbidden; GamePlayCredit cleanup; GameSession.mode immutable |
| Проверки | 441 passed, 3 skipped; 5 targeted; ruff/format/mypy clean; catalog.0009/gameplay.0013 applied; migration check/plan clean |
| Статус | **TECHNICALLY ACCEPTED** (agent) |
| Review | code-reviewer — **ACCEPT**; security-auditor — **ACCEPT** |
| Остаток | GameDailyStats не пересчитывается; DELETE всех Game запрещён (архив — статус); mode immutable |
| Источник | `docs/foundation/BA-APPF-002_DB004_RESIDUALS_REPORT.md` |

## BA-APPF-002 — App F runtime/SDK/player, срез A+B

| Поле | Значение |
|---|---|
| Тип | Runtime/SDK/iframe/player implementation |
| Результат | official SDK, host protocol, player host, play view server-side activation, exact runtime origin/full hash, CSRF relay, guest normalization |
| Проверки | 456 passed, 4 skipped; 3 play tests + 4 static SDK checks + 2 runtime E2E + 4 JS host tests + eventLog/verifier validation; ruff/format/mypy clean; node --check clean |
| Статус | **IMPLEMENTED / TECHNICAL REVIEW**; BA-SDK-1.1 submitted not approved |
| Review | code-reviewer — INCOMPLETE; security-auditor — INCOMPLETE (diff evidence, parentOrigin residual); probe/E2E 2 passed |
| Остаток | JS schema validation, snake/camel API adapter, retry policy, staging/prod origin, static collectstatic perms |
| Источник | `docs/foundation/BA-APPF-002_RUNTIME_SDK_REPORT.md` |

## AUTONOMY-AUDIT-2026-11-23 — проверка AI Headquarters

| Поле | Значение |
|---|---|
| Тип | Read-only аудит оркестрации/Dev Control; не product acceptance |
| Результат | A PASS (код), D PASS (код)/NOT TESTED live; B/C/E FAIL/NOT TESTED; `.autonomy` и systemd user units/timers отсутствуют; Telegram API timeout |
| Проверки | autonomy/devcontrol tests 94 passed, 1 skipped; full 981/12; `claude agents --json` — только текущая interactive-сессия |
| Статус | **COMPLETED / AUDIT ONLY** |
| Остаток | `AUTONOMY-CONTINUATION-001` — owner approved 2026-11-26; WSL units linked, auth verified (Pro/Flash), task blocked on ruff/mypy, timer disabled |

## AUTONOMY-CHECKPOINT-001 — owner checkpoint & notifications

| Поле | Значение |
|---|---|
| Тип | Control-plane safety policy; code-review + security review |
| Результат | OWNER_ACTION_REQUIRED gate separate from STOP; pause/checkpoint/resume/status; six statuses + additive STOPPED; no model call/task-state change while gated; Windows toast best-effort; sanitized 0600 report |
| Проверки | Focused **28 passed**; existing autonomy/control suite pass; full gate **1355 passed, 17 skipped, exit 0**; ruff/format/mypy clean (412); real pause/status/resume and toast sent; exact-commit CI **#163 success** |
| Статус | **IMPLEMENTED / CODE-REVIEW ACCEPT AFTER M1/M2 / SECURITY ACCEPT / FULL GATE GREEN / CI #163 SUCCESS**; timer OFF |
| Остаток | `enqueue`/`recover` owner exceptions; toast OS suppression; WSL shutdown; gate mid-flight boundary; runbook docs |
| Источник | `docs/foundation/AUTONOMY_CHECKPOINT_POLICY_REPORT.md`; модели: plan — `deepseek-v4-pro`, implement — `deepseek-flash[1m]`, reviews — `deepseek-v4-pro` |

## AUTONOMY-SANDBOX-CHECKS-001 — trusted ruff/mypy config

| Поле | Значение |
|---|---|
| Тип | Control-plane sandbox quality-gate repair |
| Результат | `ruff.toml`/`mypy.ini` added to sandbox copy allowlist; sandbox ruff mirrors `make lint`; regression test added |
| Проверки | devcontrol 33 passed/1 skipped; ruff 515 formatted; mypy 412; sandbox ruff/mypy on candidates clean; independent code review ACCEPT |
| Статус | **FIXED / CODE-REVIEW ACCEPT** (`71177d2`) |
| Остаток | candidate-controlled config files (same trust model as `pyproject.toml`); no direct unit assertion of the ruff command string |
| Источник | `docs/foundation/AUTONOMY_SANDBOX_CHECKS_FIX.md`; модели: implement `deepseek-flash[1m]`, review `deepseek-v4-pro` |

## ARCADE-EMAIL-RESET-RACE-001 — email change vs reset confirm

| Поле | Значение |
|---|---|
| Тип | Account security concurrency fix + race tests |
| Результат | shared `User` row lock in `_update_email` and POST `password_reset_confirm`; notice after commit; no schema change |
| Проверки | race tests **4/4**; full sandbox **1359 passed, 11 skipped, exit 0** (1370 collected); ruff 515 formatted; mypy 412; `make lint/types` clean; code review ACCEPT; security review ACCEPT |
| Статус | **COMPLETED / CODE+SECURITY REVIEW ACCEPT** (`401df05`+`11ea832`); product acceptance owner; clean end-to-end autonomy run still pending |
| Остаток | reset-request address read without lock; pre-existing verify-path AB-BA; User lock held during PBKDF2/session invalidation |
| Источник | `docs/foundation/ARCADE-EMAIL-RESET-RACE-001_REPORT.md`; модели: developer `deepseek-flash[1m]`, code/security reviews `deepseek-v4-pro` |

## ARCADE-RATINGS-OFFSET-001 — ratings backfill paging

| Поле | Значение |
|---|---|
| Тип | Backend deterministic paging + bounded autonomy run |
| Результат | `recalculate_ratings --offset N`; `recalculate_all(offset=0)`; pk-ordered offset/limit pages; invalid offset rejected |
| Проверки | Clean orchestrator run `status=completed`, service `Result=success`; QA pass; reviewer ACCEPT; full suite/ruff/mypy/js from orchestrator checks clean |
| Статус | **COMPLETED / QA+REVIEWER ACCEPT** (`cef14b5`); product acceptance owner |
| Остаток | Minor latent hardening: direct `recalculate_all(offset=-1)` slices from end; command rejects negative |
| Источник | `.autonomy/evidence/developer-a07cc441...`, `qa-23fa54b5...`, `reviewer-73ce1e27...`; модели: developer/QA `deepseek-flash[1m]`, reviewer `deepseek-v4-pro` |

## ARCADE-SUBMIT-RESTART-CLEANUP-001 — protected SDK scope

| Поле | Значение |
|---|---|
| Тип | Task blocked by protected-path policy |
| Результат | Developer proposed editing `sdk/1.1.0/ba-sdk.js`; `sdk/` is in `PROTECTED_PARTS` |
| Статус | **BLOCKED / PROTECTED_PATH_SCOPE**; no bypass |
| Остаток | Owner decision on SDK scope or split task; player/SDK residuals remain |

## ARCADE-PLAYER-ERROR-I18N-001 — player start-error i18n

| Поле | Значение |
|---|---|
| Тип | Product localization + independent QA/reviewer |
| Результат | play page `data-start-error` from `{% ba_t %}`; player.js fallback; migration 0013 en/ru with English fallback |
| Проверки | integrated `377fa6f`: pytest exit 0; makemigrations-check exit 0 (No changes detected); ruff 515 formatted; mypy 412; js 47/47; QA PASS; Reviewer ACCEPT |
| Статус | **COMPLETED / QA PASS / REVIEWER ACCEPT**; product acceptance owner |
| Остаток | three non-blocking reviewer minors: warm dictionary cache lag, reverse migration, coverage percentage; no real-browser E2E |
| Источник | `qa-independent-player-i18n-2026-11-27.json`, `reviewer-independent-player-i18n-2026-11-27.json`, `player-i18n-integration-evidence-2026-11-27.json`; candidate `e0c6230`, merge `377fa6f` |

## AUTONOMY-MAKEMIGRATIONS-EVIDENCE-001 — named migrations check

| Поле | Значение |
|---|---|
| Тип | Operational evidence fix |
| Результат | `--tool makemigrations-check` runs `python manage.py makemigrations --check --dry-run`; parent evidence includes label, command, sandbox command and result |
| Проверки | focused unit tests pass; autonomy/devcontrol suite pass; sandbox check exit 0 / No changes detected; integrated checks green |
| Статус | **FIXED** (`8d55edc`); candidate untouched |
| Остаток | unit test asserts command mapping, not a live negative migration drift |

## AUTONOMY-TIMER-001 / control cycles — 2026-11-27

| Поле | Значение |
|---|---|
| Тип | Systemd user timer activation + two autonomy cycles |
| Результат | timer enabled/active/waiting; 30-min `OnUnitActiveSec`, `Persistent=true`, one `--max-tasks 1` oneshot; RUN_LOCK, QA/Reviewer, recovery/logging retained |
| Проверки | control cycle `e84c90e` restore-check completed QA/Reviewer accept; timer-triggered `6719929` ratings completed QA/Reviewer accept; next 18:22:56 MSK |
| Статус | **ACTIVE**; queue BLOCKED 5, COMPLETED 33, READY 1 |
| Остаток | SEO candidate `b47f240` blocked on custom-404/test regression; next READY player restart |
| Источник | `systemctl status/list-timers`, `.autonomy` evidence for both cycles |

## ARCADE-CRM-E2E-001 — CRM staff browser scenarios

| Поле | Значение |
|---|---|
| Тип | Host Playwright E2E; test-only changes |
| Результат | staff login+2FA, dashboard, games list/card/versions, step-up, complaint resolve, audit log; disposable dev fixtures |
| Проверки | host CRM E2E 2/2; lint 516 formatted; mypy 412; standard 1366/17; QA PASS; Reviewer ACCEPT after PEP 758 correction |
| Статус | **COMPLETED / QA PASS / REVIEWER ACCEPT** (`0eca6a0`); product acceptance owner |
| Остаток | fixture accumulation without cleanup; full make e2e 31/1 unrelated LR-3 stale runtime; deprecated expect_navigation |
| Источник | `.autonomy/evidence/crm-e2e-001-evidence-2026-11-27.json`, `qa-independent-crm-e2e-001-2026-11-27.json`, `reviewer-independent-crm-e2e-001-2026-11-27.json`; report `docs/foundation/ARCADE-CRM-E2E-001_REPORT.md` |

## ARCADE-ACCOUNTS-E2E-002 — account browser scenarios

| Поле | Значение |
|---|---|
| Тип | Host Playwright E2E; test-only changes |
| Результат | export download, password change, deletion request/cancel, staff 2FA enroll/verify/disable; leaderboard myRank assertion for top-10 cap |
| Проверки | Accounts 5/5; baseline shell/account 13/13; standard 1366 passed/17 skipped; lint 515 formatted; mypy 412; QA PASS; Reviewer ACCEPT |
| Статус | **COMPLETED / QA PASS / REVIEWER ACCEPT** (`5442127`); product acceptance owner |
| Остаток | Full make e2e 31/1: later LR-3 host-loss due stale published whos_undercover_live runtime; reseed blocked by V_VERSION_DUP/V_PUBLISHED_UPDATE_BLOCKED; not skipped/masked |
| Источник | `.autonomy/evidence/accounts-e2e-002-evidence-2026-11-27.json`, `qa-independent-accounts-e2e-002-2026-11-27.json`, `reviewer-independent-accounts-e2e-002-2026-11-27.json`; report `docs/foundation/ARCADE-ACCOUNTS-E2E-002_REPORT.md` |

## APPF-RUNTIME-REVIEW-001 — App F Runtime

| Поле | Значение |
|---|---|
| Тип | Независимое техническое/security ревью runtime A+B/C |
| Результат | stale-response guard, newSession close, per-session Idempotency-Key, host validation; JS/negative tests |
| Проверки | targeted pytest 79 passed; npm test:js 7 passed; check:js clean; full suite — см. отчёт |
| Статус | **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**; product/staging/prod — owner |
| Review | code-reviewer + security-auditor — **ACCEPT** после delta |
| Остаток | race/idempotency tests, server cross-check, R-036 Phase 2, R-043/44/45 |
| Источник | `docs/foundation/APPF-RUNTIME-REVIEW-001_REPORT.md` |

## BA-TOKEN-OBSERVABILITY-001 — metadata-only учёт invocations

| Поле | Значение |
|---|---|
| Тип | Техническая instrumentation; execution behavior не менялся |
| Результат | `autonomy/observability.py`; `RunResult` optional fields; `invocations.jsonl`; task/attempt/agent/role/session/invocation, Claude-reported cache/cost, optional num_turns |
| Проверки | observability 8 passed; autonomy/devcontrol/vps subset 100 passed/1 skipped; full suite exit 0; ruff/format/mypy clean |
| Статус | **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT** |
| Review | code-reviewer ACCEPT; minor fixes applied; provider request_count/cache unavailable, documented |
| Источник | `docs/audits/BA_TOKEN_OBSERVABILITY_IMPLEMENTATION_REPORT.md` |

## Общие ограничения

- Аудит не закрывает BA-FIX-001 и не принимает BA-STAGE-1.1.
- Прохождение тестов не считается приёмкой.
- Статус «Fixed» в аудите означает исправление конкретного замечания, а не закрытие этапа.
- Открытые риски перечислены в `docs/risks/RISK_REGISTER.md`; не считать их исправленными.
- Нормативные ТЗ и отсутствующие BA-SDK-1.1/BA-ENV-1.1 не заменяются выводами аудита.

## BA-AUTONOMY-004 — AI task control plane

| Поле | Значение |
|---|---|
| Тип | AI infrastructure / routing / queue |
| Результат | durable queue, Pro Architect/Reviewer + Flash Developer/QA, modelUsage evidence, auto-next, recovery, completed dedup |
| Проверки | 670 passed, 4 skipped; 13 autonomy tests; 193 guard tests; ruff/format/mypy clean |
| Статус | **TECHNICALLY ACCEPTED** (independent Pro review); product acceptance owner |
| Остаток | no isolated worktree; reviewer does not rerun full suite; no OS sandbox |
| Источник | `docs/foundation/AI_AUTONOMY_EVIDENCE.md` |


## BA-AUTONOMY-005 — bounded control-plane hardening package

| Поле | Значение |
|---|---|
| Тип | Worktree reliability / limits / isolation / notifications / VPS prep |
| Результат | 5 large tasks accepted by independent Pro review; no sixth task created |
| Проверки | 720 passed, 11 skipped; ruff/format/mypy clean |
| Статус | **TECHNICALLY ACCEPTED** (agent); product/infrastructure activation owner |
| Остаток | R-040 OS sandbox; live Telegram/VPS not exercised; sandbox scripts/ copy gap |
| Источник | `docs/foundation/AI_AUTONOMY_EVIDENCE.md` |

## BA-PRODUCT-ROADMAP-001 — Browser Arcade / App F сверка с ТЗ

| Поле | Значение |
|---|---|
| Тип | Read-only product/roadmap audit |
| Результат | Фактическое состояние отделено от нормативного плана; работы разделены на A/B/C; зафиксированы внешние блокеры и крупные этапы |
| Проверки | Сверены BA-PLAT-4.2, BA-GAME-2.2, BA-SDK/ENV, NOW/PROJECT_STATUS/BACKLOG, код, маршруты, пустые модули и тесты; полный gate 792 passed, 11 skipped |
| Статус | AUDIT COMPLETE; implementation не запускалась |
| Остаток | App F/pipeline/CRM/legal/production остаются незакрытыми |
| Источник | `docs/foundation/BA_PRODUCT_ROADMAP_AUDIT.md` |

## ARCADE-P0/P1/P2 — technical acceptance 2026-11-22

| Поле | Значение |
|---|---|
| Тип | Product/App F implementation wave |
| Результат | P0 ADR-APPF-001; P1 ratings/leaderboard + SEO/i18n/a11y; P2 ZIP pipeline, CRM games/wizard/roles/moderation/content-analytics |
| Проверки | Full fresh gate 917 passed, 12 skipped; each package: Developer self-check, Flash QA, independent Pro Reviewer; evidence in `.autonomy/evidence/` |
| Статус | TECHNICALLY ACCEPTED; product acceptance owner; external actions not performed |
| Остаток | Real game/rights, legal texts, email provider, domains/TLS, S3/CDN/hosting/DR, production deploy; App F runtime product review |
| Источник | `docs/handoff/NOW.md`, `docs/status/PROJECT_STATUS.md`, commits `7c56f93`…`11c9805` |

## ARCADE-P3-ZIP-WORKER-INTEGRATION-001 — isolated extraction

| Поле | Значение |
|---|---|
| Тип | Security/architecture integration |
| Результат | Product import only enqueues isolated zip-worker; source/hash verification; cleanup task on writable default worker; runtime volume/base init for environments |
| Проверки | Pro Review accept after two findings fixed; live CRM upload → `ZipExtractionJob completed`; worker logs; source removed; cleanup task live; full gate 930 passed, 12 skipped; E2E 18 |
| Статус | TECHNICALLY ACCEPTED; product acceptance owner |
| Остаток | Staging live runtime/backup NOT TESTED (`.env.staging` absent); R-033/R-037; real game/email/legal/domains/TLS/S3/deploy external |
| Источник | `docs/foundation/PRODUCT_ACCEPTANCE_REPORT.md`, commits `021a36c`…`9017254` |

## BA-TOKEN-OBSERVABILITY-002 — invocation lifecycle

| Поле | Значение |
|---|---|
| Тип | Technical instrumentation; execution behavior не менялся |
| Результат | Schema v2 start/finish events; failed/timeout/cancelled/interrupted; reconciliation по owner pid/PID reuse/boot_id; runner — единственный писатель; `_account` — success-only state/budget; manual `python -m autonomy.observability reconcile` |
| Проверки | 30 observability tests; targeted autonomy subset; ruff/format/mypy clean; full suite exit 0 (final count — в отчёте); реальный control run: 5 scenarios, 5 started/5 finished |
| Статус | **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT** (minor fixes applied) |
| Review | `code-reviewer` ACCEPT после delta: by_status zeros, abandoned start, SIGINT window, manual CLI, недостающие тесты, ERROR_TYPES/reasoning исправлены |
| Остаток | Timeout/cancel/interrupted usage неизвестен; provider request_count/cache/invoice; SIGKILL child; нет ротации |
| Источник | `docs/audits/BA_TOKEN_OBSERVABILITY_002_IMPLEMENTATION_REPORT.md` |

## BA-TOKEN-EFFICIENCY-OPTIMIZATION-001 — practical context reduction

| Поле | Значение |
|---|---|
| Тип | Prompt/documentation optimization; no model/routing/budget changes |
| Результат | Architect brief + targeted reads; context discipline developer/QA/reviewer; session hygiene runbook |
| Проверки | Обязательный bundle 168 145→5 011 chars (−97.0 %); реальная пара planning calls: input 132 148→59 430 (−55.0 %), cost 1.617→1.205 USD (−25.5 %), output +48.8 %, num_turns 32→39; оба proposal валидны (4/3 задачи) |
| Статус | **IMPLEMENTED; effect measured (single pair, indicative)** |
| Остаток | Интерактивные сессии вне journal; tool-loop не ограничен hard cap; один запуск на фазу |
| Источник | `docs/audits/BA_TOKEN_EFFICIENCY_OPTIMIZATION_REPORT.md` |


## APPF-RUNTIME-REVIEW-001 — stale/idempotency delta tests

| Поле | Значение |
|---|---|
| Тип | Test-only delta; production code не менялся |
| Результат | `tests/js/player_race.test.mjs`: stale submit success/error, leaderboard, storage после newSession; same-session Idempotency-Key reuse; fresh key для новой сессии; `tests/integration/test_migrations_check.py` guard |
| Проверки | `npm run test:js` 8 entries / 0 failed; `npm run check:js` clean; migration guard 1 passed |
| Review | `code-reviewer` ACCEPT после исправления vacuous deferred-ответов |
| Статус | **IMPLEMENTED / INDEPENDENT REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | Live browser E2E/staging/prod NOT TESTED; server cross-check strictness NOT TESTED |
| Источник | `docs/foundation/APPF-RUNTIME-REVIEW-001_DELTA_TESTS.md` |

## ARCADE-RETENTION-001 — App F retention cleanup

| Поле | Значение |
|---|---|
| Тип | Product/ops implementation via AI HQ; no schema change |
| Результат | `8e42426`: gameplay/pipeline retention services + Celery tasks + daily beat; sessions 30d excluding result-linked, credits 90d, drafts 7d, guest storage TTL |
| Проверки | 8 retention tests; `test_migrations_check.py` pass; targeted ruff/mypy clean; AI HQ QA exit 0; independent reviewer accept; full suite 1028 tests / 1020 passed / 8 skipped / exit 0 |
| Статус | **COMPLETED / AI HQ REVIEWER ACCEPT**; product/staging/prod не заявляются |
| Остаток | no index on purge timestamps; concurrent result insert → ProtectedError/retry; live beat NOT TESTED |
| Источник | commit `8e42426`; QA/reviewer evidence в `.autonomy/evidence/` |


## ARCADE-CATALOG-SLUG-301-001 — slug history / 301

| Поле | Значение |
|---|---|
| Тип | Product/SEO implementation via AI HQ; migration added |
| Результат | `cf0936c`: `GameSlugHistory` + запись старого slug при изменении Game/GameTranslation; game_detail 301 на canonical, unknown 404 |
| Проверки | 5 slug tests; migration guard; catalog public/SEO 16 tests; ruff/mypy clean; full suite 1033/1025/8 exit 0; AI HQ reviewer accept |
| Статус | **COMPLETED / AI HQ REVIEWER ACCEPT**; product/staging/prod не заявляются |
| Остаток | cross-language negative redirect test absent; `FALLBACK_LANGUAGE_CODE` duplicated with SEO/sitemap; concurrent get_or_create race not tested |
| Источник | commit `cf0936c`; `.autonomy/evidence/qa-26588089-*.json`, reviewer evidence |


## ARCADE-CRM-SEO-DIAGNOSTICS-001 — CRM SEO diagnostics

| Поле | Значение |
|---|---|
| Тип | Product/CRM implementation via AI HQ; no schema/contract change |
| Результат | `f5474d8`: read-only `/crm/seo/` screen + `seo_diagnostics` service; empty descriptions, duplicate titles, missing alt, incomplete translations; per-language summary; links; `GAMES_VIEW` gating |
| Проверки | 11 tests (queries, summary, screen links, role matrix, anonymous redirect); ruff/mypy clean; full suite 1044/1036/8 exit 0; AI HQ reviewer accept без findings |
| Статус | **COMPLETED / AI HQ REVIEWER ACCEPT**; product/staging/prod не заявляются |
| Остаток | large-catalog performance NOT TESTED; staging/prod NOT TESTED |
| Источник | commit `f5474d8`; QA/reviewer evidence в `.autonomy/evidence/` |


## ARCADE-SLUG-HISTORY-HARDENING-001 — slug residuals

| Поле | Значение |
|---|---|
| Тип | Minor hardening via AI HQ; no schema/contract change |
| Результат | `bf33191`: IntegrityError re-fetch в record helpers; общий `FALLBACK_LANGUAGE_CODE`; cross-language negative + concurrent-insert tests |
| Проверки | 7 slug tests; migration guard; ruff/mypy clean; AI HQ reviewer accept (2 minor notes); full suite 1046 tests / 1038 passed / 8 skipped / exit 0 |
| Статус | **COMPLETED / AI HQ REVIEWER ACCEPT**; product/staging/prod не заявляются |
| Остаток | concurrent test использует mock, не реальную двухтранзакционную гонку |
| Источник | commit `bf33191`; QA/reviewer evidence в `.autonomy/evidence/` |


## ARCADE-CRM-USERS-001 — CRM customer accounts

| Поле | Значение |
|---|---|
| Тип | Product/CRM implementation via AI HQ; security-sensitive |
| Результат | `4095ed8` + fixes: `/crm/users/` search/filters/detail, block/unblock audit, deletion window/confirm, export via shared service; step-up export/delete; staff-target/tombstone guards; pagination; epoch filter |
| Проверки | 19 targeted tests; ruff/format/mypy clean; AI HQ code reviewer accept; security-auditor conditional → delta **resolved**; full suite 1064 tests / 1056 passed / 8 skipped / exit 0 |
| Статус | **COMPLETED / CODE REVIEW ACCEPT; SECURITY DELTA RESOLVED**; product/staging/prod не заявляются |
| Остаток | R-049: block не отзывает game SDK sessions/launch tickets; tombstone password/TOTP retention; live CSRF/HTTP not tested |
| Источник | commit `4095ed8` + security fix commit; evidence в `.autonomy/evidence/` |


## ARCADE-CRM-TAXONOMY-001 — CRM genre/tag CRUD

| Поле | Значение |
|---|---|
| Тип | Product/CRM implementation via AI HQ; choices-only audit migration |
| Результат | `98b848c` + fixes: genre/tag CRUD routes, translations, image/sort_order, delete guards, requires-translation queue, audit |
| Проверки | 9 taxonomy tests; ruff/mypy clean; AI HQ reviewer accept; full suite 1072/1064/8 exit 0; minors fixed (queue case, image cleanup, slug validation) |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | new upload rollback may leave an orphan file; staging/prod NOT TESTED |
| Источник | commit `98b848c` + minor-fix commit; evidence в `.autonomy/evidence/` |


## ARCADE-CRM-RATINGS-001 — ratings moderation filters/summary

| Поле | Значение |
|---|---|
| Тип | Product/CRM implementation via AI HQ; no schema/contract change |
| Результат | `c577416` + fixes: фильтры game/value/visibility, overall average + per-value distribution, hide/restore/audit сохранены |
| Проверки | 25 targeted tests; ruff/mypy clean; AI HQ reviewer accept; full suite 1075/1067/8 exit 0; minors fixed (summary-scope note, no filter truncation) |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | строки сверх 100 не пагинируются (disclosed); staging/prod NOT TESTED |
| Источник | commit `c577416` + minor-fix commit; evidence в `.autonomy/evidence/` |


## ARCADE-R049-SESSION-REVOCATION-001 / ARCADE-R049-TOMBSTONE-CREDENTIALS-001 — R-049 follow-ups

| Поле | Значение |
|---|---|
| Тип | Product/security implementation via AI HQ; no schema/public-contract change |
| Результат | `a9e7d2b`: block абортирует created/active SDK-сессии, сжигает tickets, unblock no-op; `08ab9c7`: tombstone удаляет password/TOTP/recovery credentials |
| Проверки | QA pass; 17 + 18 targeted tests, DB-001/CRM delete checks, migration guard clean; ruff clean; mypy — только pre-existing stub; reviewer accept; full suite 1079/1071/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-049: узкая гонка create_session с revoke-сканом; inverse ordering оставляет finished result намеренно; live SDK/staging NOT TESTED |
| Источник | commits `a9e7d2b`, `08ab9c7`; evidence в `.autonomy/evidence/` |


## ARCADE-ARTIFACTS-DOWNLOAD-001 — CRM artifact downloads

| Поле | Значение |
|---|---|
| Тип | Product/CRM implementation via AI HQ; security-sensitive download paths |
| Результат | `f8c3a52` + `91c9c0f`: original ZIP byte-exact, runtime zip, validation/autotest/import reports JSON/MD; step-up для ZIP/runtime; hash-derived paths, containment/symlink guards, nosniff/no-store |
| Проверки | 6 targeted tests; CRM games/wizard tests; ruff clean; mypy clean для нового модуля; reviewer accept; full suite 1085/1077/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-050: TOCTOU при write-доступе к artifact root; runtime zip не hash-verified; real nginx/volume E2E NOT TESTED |
| Источник | commits `f8c3a52`, `91c9c0f`; evidence в `.autonomy/evidence/` |


## ARCADE-CRM-GAME-RECORDS-001 — CRM records/epochs tab

| Поле | Значение |
|---|---|
| Тип | Product/CRM read-only implementation via AI HQ |
| Результат | `db8a835` + `551e73e`: текущая/архивная таблица рекордов в карточке игры, public ordering/rank parity, селектор эпох, пагинация 25, role guard |
| Проверки | 5 targeted tests; ruff/mypy изменённых модулей; reviewer reject → blocker fixed → accept; full suite 1090/1082/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | live browser/staging NOT TESTED; отображаются только public entries |
| Источник | commits `db8a835`, `551e73e`; evidence в `.autonomy/evidence/` |


## ARCADE-CATALOG-GENRE-PAGINATION-001 — genre page pagination

| Поле | Значение |
|---|---|
| Тип | Public catalog implementation via AI HQ; no schema/contract change |
| Результат | `0c4e64d`: shared pagination/clamping, sort/filter persistence, canonical + noindex,follow on deep pages, single-page without chrome |
| Проверки | 5 targeted tests + catalog pagination/public regressions; ruff/mypy clean; reviewer accept; full suite 1095/1087/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | live HTTP/nginx/staging NOT TESTED; unused `games` context key informational |
| Источник | commit `0c4e64d`; evidence в `.autonomy/evidence/` |


## ARCADE-APPF-RACE-TESTS-001 — App F concurrency/idempotency tests

| Поле | Значение |
|---|---|
| Тип | Test coverage via AI HQ; test-only, no migrations |
| Результат | `7af18bb`: 8 tests — concurrent result/leaderboard, rating limits + unique, storage If-Match/ETag race, Idempotency-Key replay |
| Проверки | targeted 8/8 on main; ruff clean; reviewer accept; full suite 1103/1095/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | service-level scope; HTTP round-trip and live browser/staging NOT TESTED |
| Источник | commit `7af18bb`; evidence в `.autonomy/evidence/` |


## ARCADE-SESSION-RACE-001 — create_session vs block/anonymise

| Поле | Значение |
|---|---|
| Тип | Reliability/security fix via AI HQ; no schema change |
| Результат | `2ac43e1`: User row lock + `is_active` recheck in create_session, same lock in anonymize_user; no session survives block/anonymise |
| Проверки | 2 concurrency tests; 19 CRM users tests; full suite 1105/1097/8 exit 0; reviewer accept after malformed-review retry |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-051 pre-existing lock-order inversion; live SDK/staging NOT TESTED |
| Источник | commit `2ac43e1`; evidence в `.autonomy/evidence/` |


## ARCADE-ARTIFACTS-TOCTOU-001 — artifact download TOCTOU

| Поле | Значение |
|---|---|
| Тип | Security hardening via AI HQ; no schema/contract change |
| Результат | `75d0159`: `O_NOFOLLOW` + fstat/inode verification, dir_fd tree walk, symlink/swap rejection for package and runtime |
| Проверки | 4 new TOCTOU + 6 existing artifact tests; ruff/mypy; reviewer accept; full suite 1109/1101/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-050 memory peak, runtime zip not hash-verified, real nginx/volume E2E NOT TESTED |
| Источник | commit `75d0159`; evidence в `.autonomy/evidence/` |


## ARCADE-RUNTIME-JSONSCHEMA-001 — schema-driven host/SDK validation

| Поле | Значение |
|---|---|
| Тип | Public runtime validation via AI HQ; wire contract unchanged |
| Результат | `855caa1` + tooling `3e037c4`: per-message schema tables, JSON-Schema-subset validator, `E_MESSAGE_INVALID`, sync vendored SDK, negative JS tests |
| Проверки | 19 JS tests on main; SDK contract/package tests; reviewer accept; full suite 1109/1101/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-052 myBest mismatch; R-053 hand-mirrored schemas; browser/staging E2E NOT TESTED |
| Источник | commits `855caa1`, `3e037c4`; evidence в `.autonomy/evidence/` |


## ARCADE-SDK-MYBEST-001 — myBest contract fix

| Поле | Значение |
|---|---|
| Тип | Public SDK/host conformance fix via AI HQ; no schema change |
| Результат | `20f379c`: bestOnly emits `{entries,myRank}`, SDK myBest extracts value/achievedAt; null/zero covered; vendored SDK synced |
| Проверки | JS 23/23 on main; full Python suite 1109/1101/8 exit 0; reviewer accept |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | nickname null in bestOnly entry (schema-legal); browser E2E NOT TESTED |
| Источник | commit `20f379c`; evidence в `.autonomy/evidence/` |


## ARCADE-SESSION-API-CAMELCASE-001 — sessionId create response

| Поле | Значение |
|---|---|
| Тип | Public API conformance fix via AI HQ; C-001/SESSION_ID_PROTOCOL |
| Результат | `16068f4`: POST sessions returns exact `{sessionId,ticket,expires_at}`, player.js/SDK camelCase only, tests/mocks updated |
| Проверки | JS 23/23; targeted sessions 41/41; full suite 1109/1101/8 exit 0; reviewer accept after reviewer-JSON prompt fix `3a91997` |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | probe/Playwright E2E NOT TESTED; R-054 expires_at snake_case/no alias |
| Источник | commit `16068f4`; tooling `3a91997`; evidence в `.autonomy/evidence/` |


## ARCADE-AI-HQ-OS-SANDBOX-001 — model children OS sandbox

| Поле | Значение |
|---|---|
| Тип | P1 AI HQ security; security-auditor ACCEPT (initial + delta) |
| Результат | private user+mount namespace + Landlock; host HOME/.env/SSH/Docker socket/main checkout denied; fail-closed exit 125; parent-run sandbox checks hard-gated before QA; worktree gitdir validated; dev/QA no Bash |
| Проверки | autonomy/control-plane 37 passed, 1 skip; ruff/format/mypy clean (390); host live `claude -p` rc 0, `.env` PermissionError, docker socket FileNotFoundError |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live unattended autonomy NOT TESTED |
| Остаток | abstract AF_UNIX/netns, own gitdir not ro, cross-task gitdir, devcontrol bot outside scope |
| Источник | commits `f303b01`, `86b21d6`, `b3f42ce`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-BROWSER-AUTOTEST-RUNNER-001 — isolated browser publish gate

| Поле | Значение |
|---|---|
| Тип | P1 pipeline/security; independent code review (reject → fixes → re-review) |
| Результат | отдельный secretless Chromium-service в `autotestnet` без `.env`/DB/Redis/edge; web зовёт его по HTTP, игровой JS не исполняется в web; единый дедлайн прогона; static+browser merge; prod требует `playwright=true`; staging gate выключен до browser-testable topology |
| Проверки | live service: positive 3/3 (portal 200, `ba:hello`, 0 errors), negative page error `boom`; service env без секретов, DNS db/redis недоступен, nginx доступен; client→service live PASS; targeted tests 99; ruff/format/mypy clean (392); full suite **1256 passed, 14 skipped, exit 0**; prod-style image build OK |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT** (initial reject → fixes → delta accept); minors: command `[]` добавлен, staging service idle, auth token future |
| Остаток | prod/staging image build и nginx game hosts — deploy gate; CI browser E2E; `entry_path` hardcoded; live importer→service smoke не выполнялся (client/service проверены отдельно) |
| Источник | commit `a1388da` + `16dba6d`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-REDIS-BROKER-ISOLATION-001 — isolated ZIP broker

| Поле | Значение |
|---|---|
| Тип | P1 infrastructure security; independent code review |
| Результат | отдельный `redis-zip` (internal+zipnet, AOF/noeviction); `redis-broker` убран из zipnet; zip-worker жёстко на redis-zip и не резолвит default broker/БД/кеш; publisher-only Celery app с явным Kombu Connection; beat dispatcher публикует cleanup в zip broker |
| Проверки | targeted 66; live: dispatcher→cleanup и enqueue→extract доставлены zip-worker; DNS default broker/DB/cache недоступны; ruff/format clean (485), mypy clean (393); full suite **1259 passed, 14 skipped, exit 0** |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; minors: комментарии/маршруты, retry-семантика dispatcher задокументирована |
| Остаток | нет auth внутри zipnet (граница — сеть); staging/prod live NOT TESTED; publisher-сети web/worker остаются доверенными |
| Источник | commit `9fc9096`; eval `docs/tasks/REDIS-ZIP-ISOLATION-001.md`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-CI-BROWSER-E2E-001 — GitHub Actions browser gate

| Поле | Значение |
|---|---|
| Тип | CI/quality gate; independent code review |
| Результат | job `e2e`: openssl certs, Chromium, dev compose, probe seed, `make e2e`, always cleanup; `verify_stack` fail-closed на шести сервисах; `probe-seed` UID 10001; quality job с redis-zip |
| Проверки | локально E2E **22 passed** (34.5 с), verify_stack healthy, probe-seed PASS, YAML/shell clean; полный Python suite 1259/14 |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT** (`dba59fb` + `3c997d6` + `331a1a6`); hosted run NOT EXECUTED |
| Остаток | первый hosted run; required check в branch protection |

## ARCADE-GAME-E2E-CRITICAL-001 — critical game browser scenarios

| Поле | Значение |
|---|---|
| Тип | Browser E2E coverage; independent code review |
| Результат | guest submit `E_GUEST_FORBIDDEN` + leaderboard; authenticated PB/leaderboard/return; restart opens a new session; exit leaves portal usable; probe Restart button |
| Проверки | локальный `make e2e` **22 passed** за 34.5 с; ruff clean |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT** (`f17d239` + `c1e3940` + `71a7274`) |
| Остаток | hosted CI run; restart UI только в probe, продуктовой кнопки restart нет |

## ARCADE-UNDERCOVER-PASSPLAY-001 — new game cartridge

| Поле | Значение |
|---|---|
| Тип | Product game; independent code review |
| Результат | Pass & Play 1.0.1: 4–12 игроков, 10 колод en/ru, Undercovers/Mr. White, private role reveal, secret vote, tie/all win paths, replay, timer/sound/projector, 360 px; ZIP pipeline import/publish; dev seed command |
| Проверки | JS core 12/12; browser E2E 3/3 (full E2E 25/25); full Python suite **1261 passed, 15 skipped, exit 0**; code-review ACCEPT + delta; local runtime seeded from 1.0.0 pending fresh 1.0.1 import in CI |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; product acceptance owner |
| Остаток | Live Room blocked on platform room API; 6 locales/300+ word pairs/playtests; hosted CI; local published-update guard blocks reimport of 1.0.1 in dev |

## ARCADE-LIVE-ROOM-001 — server-authoritative Live Room backend

| Поле | Значение |
|---|---|
| Тип | Platform backend; independent code review + security audit |
| Результат | ADR-LIVE-ROOM-001; `apps/rooms` Room/RoomMember/RoomCommand, migration; create/join/leave, lobby start, private roles, reveal/clues/vote/tie/Mr. White/win/restart, idempotency/version, TTL+cleanup, host transfer/stale claim, account-deletion scrub |
| Проверки | 20 targeted tests passed; accounts 25 passed; full gate **1281 passed, 15 skipped, exit 0 (617 s)**; ruff/format clean (501); mypy clean (406) |
| Статус | **IMPLEMENTED / INDEPENDENT CODE + SECURITY REVIEW ACCEPT** |
| Остаток | LR-2b UI/two-browser E2E and LR-3 load/staging not implemented; no per-phase timeout; 5-min stale forfeit product/UX sign-off; GET detail has sweep side effect; anonymize second-pass residual window; product acceptance owner |

## ARCADE-LIVE-ROOM-002 — additive SDK 1.2 room transport

| Поле | Значение |
|---|---|
| Тип | SDK/host transport; independent code review + security audit |
| Результат | `ba:room`/`ba:room:data` schemas; `sdk/1.2.0` room methods and 120/min bucket; CSRF host bridge; tested camelCase mapping (`room_api`); nested-JSON 400 guard; stable requestId/E_ROOM_STALE contract |
| Проверки | JS **40/40**; targeted Python 36 + pipeline 42; full gate **1281 passed, 15 skipped, exit 0 (617 s)**; ruff 501; mypy 406; independent reviews ACCEPT |
| Статус | **IMPLEMENTED / INDEPENDENT CODE + SECURITY REVIEW ACCEPT** (`ecd4346` + `80fbcc2`) |
| Остаток | LR-2b UI/two-browser E2E; create idempotency/IP secondary command throttle deferred to LR-3; host→game schema parity hand-maintained; names must be rendered via textContent in UI |

## ARCADE-EXTERNAL-AUDIT-2026-11-25 — P1/P2 response

| Поле | Значение |
|---|---|
| Тип | Внешний статический audit + code fixes; независимые review |
| Результат | published-import blocker и re-lock re-check (`1763554`/`cc9923b`); production browser autotest gate + rollback exemption (`50f9135`/`d8c5d9f`); empty eventLog quarantine (`154de78`); pagehide pending-submit guard (`64d7149`); probe_seed guard, schedule validation/autotest tests, exact eventLog boundary (`8756e8c`, `541280a`, `4bd039c`, `e136af8`) |
| Проверки | pipeline 40; pipeline+wizard 50; result 30; JS 31; полный suite **1250 tests: 1237 passed, 13 skipped, exit 0** (на `e136af8`); ruff/format/mypy clean (388) |
| Статус | **PARTIAL / CODE FIXES ACCEPT**; AI HQ OS sandbox, browser runner и Redis broker isolation закрыты, остаются owner-gated draft isolation и PB `is_public` |
| Остаток | browser E2E в CI, staging/prod live, server-side terminal operation для pagehide, PB `is_public` semantics |
| Источник | `docs/audits/EXTERNAL_AUDIT_2026-11-25.md`; commits above; review agents text-only |

## ARCADE-LEADERBOARD-RANK-UNIFY-001 — shared rank calculation

| Поле | Значение |
|---|---|
| Тип | Minor refactor / drift protection; code-reviewer ACCEPT + delta ACCEPT |
| Результат | shared `entry_rank` in `apps/gameplay/services/ranking.py`; submit and read-side queries import it; bulk `rank_annotation` unchanged; no query-shape or behavior change |
| Проверки | 50 rank/leaderboard/profile/CRM tests; 8 leaderboard tests on delta incl. full `user_id ASC` tie-break and `entry_rank`↔`annotate_rank` parity; full **1236 tests: 1223 passed, 13 skipped, exit 0**; ruff/format 478 clean; mypy 388 clean |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; browser E2E/staging NOT TESTED |
| Остаток | submit `previous` row not filtered by `is_public` (no hidden-row moderation exists yet) |
| Источник | commits `c7bc92e`, `40264c2`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-RANK-NONPB-001 — rank for non-personal-best results

| Поле | Значение |
|---|---|
| Тип | §6.7 leaderboard semantics; code-reviewer ACCEPT + delta ACCEPT |
| Результат | non-PB rank uses the user's existing best row; PB uses the new result; `is_record = is_personal_best and rank == 1`; aligns with read-side me.rank/myBest |
| Проверки | 29 result tests (added PB-not-first and lower-is-better non-PB), 19 leaderboard/profile/race tests; полный suite **1236 tests: 1223 passed, 13 skipped, exit 0**; ruff/format/mypy clean (387) |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; browser E2E/staging NOT TESTED |
| Остаток | tie-with-own-best test; duplicated `_rank`; previous row not filtered by `is_public` → `ARCADE-LEADERBOARD-RANK-UNIFY-001` |
| Источник | commits `df8cad6`, `910f268`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-EVENTLOG-BYTES-001 — UTF-8 eventLog limit

| Поле | Значение |
|---|---|
| Тип | §2.12.7 / §6.5 payload limit; code-reviewer ACCEPT + delta ACCEPT |
| Результат | size check after UTF-8 encode; lone-surrogate UnicodeEncodeError mapped to structured 400/error list in serializer and semantic validator; schema-valid oversized test and two surrogate tests |
| Проверки | 3 eventLog tests; foundation contracts + game results 38 passed; полный suite **1234 tests: 1221 passed, 13 skipped, exit 0**; ruff/format/mypy clean (387) |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; HTTP E2E not exercised |
| Остаток | exact-2-MiB boundary tests; duplicated 2 MiB constant |
| Источник | commits `ea47229`, `0a0dbfb`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-SUBMIT-RESTART-001 — result submission vs restart race

| Поле | Значение |
|---|---|
| Тип | §6.1 player/SDK race; code-reviewer ACCEPT |
| Результат | per-session submit chain with shared Idempotency-Key; newSession/exit await chain (with re-check for late submits) before close; restarts serialized; per-attempt 10 s AbortSignal timeout; stale leaderboard/storage still dropped |
| Проверки | JS **31/31**, `check:js` clean, player contract 4 passed; race test pins no close/create before both queued submits settle, key reuse, stale drops; full Python suite was green on previous Python commit |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; real browser E2E/staging NOT TESTED |
| Остаток | hardening follow-up: exit vs pending newSession, exit/two-restart/late-submit tests, silent boundary submit drop, unreachable `exited` state |
| Источник | commits `24d9979`, `a81ec48`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-SUBMIT-RESTART-HARDENING-001 — exit/restart boundary

| Поле | Значение |
|---|---|
| Тип | §6.1 player/SDK hardening; code-reviewer ACCEPT + delta ACCEPT |
| Результат | exit отменяет pending newSession и закрывает replacement, созданный в гонке; `exited` host state достижим и терминален (`sendResult`/`sendSession` не переоткрывают); boundary submit получает `E_SESSION_FINISHED` вместо silent drop; redundant `setSession` удалён |
| Проверки | JS **45/45**, `check:js` clean, player/SDK contracts **15 passed**; тесты: два быстрых restart, exit vs pending restart, late submit за границей close, терминальный exited state; exact-commit CI **#159 success** (quality/frontend/e2e/image/django-next) |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT + DELTA ACCEPT / CI #159 SUCCESS**; browser E2E/staging NOT TESTED |
| Остаток | duplicate close в двух interleavings (server close idempotent 204); exit-during-create тестом не покрыт; `E_SESSION_FINISHED` часто гасится SDK `cancelPending`; 30-s heartbeat после exit (pre-existing) |
| Источник | commit `80eabad`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-RATINGS-NIGHTLY-001 — nightly rating aggregate recalc

| Поле | Значение |
|---|---|
| Тип | §2.9 backend/data; code-reviewer ACCEPT + delta ACCEPT |
| Результат | `recalculate_all` union(votes, aggregates), pk order, per-game atomic + advisory lock, skip-if-unchanged, per-game error isolation; daily beat task (2400/3000, acks_late); command `recalculate_ratings --dry-run --limit`, non-zero on failures |
| Проверки | 12 nightly tests (drift is_valid/is_active, zeroing, union, error isolation, pk order, beat/annotations, dry-run no locks/writes, soft limit, command); полный suite **1230 tests: 1217 passed, 13 skipped, exit 0**; ruff/format/mypy clean (387); makemigrations clean |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; live beat/worker NOT TESTED |
| Остаток | M1 offset, M3 six queries per game, M4 next-day catch-up after timeout, M5 batch-boundary test |
| Источник | commits `006aaca`, `b24ff78`, `4c5dd02`; модели: implement — `deepseek-flash[1m]`, plan — `architect`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-ZIP-WORKER-SECRETS-001 — least-privilege env for ZIP worker

| Поле | Значение |
|---|---|
| Тип | P0/P1 ZIP security hardening; security-auditor ACCEPT |
| Результат | `env_file` удалён из base/staging zip-worker; 13-ключевой non-secret allowlist (settings, broker, run flags, quota, worker CLI/TTL limits) с интерполяцией из `.env`; staging overlay не монтирует секреты; prod overlay запинен |
| Проверки | 11 compose tests (allowlist, secret-name denylist, quota parity, defaults vs base.py, overlay non-widening, prod pin); полный suite **1218 tests: 1205 passed, 13 skipped, exit 0**; ruff/format/mypy clean (384); live worker healthy, keys-only env, broker hash = web, benign ZIP E2E completed, db/cache DNS unreachable |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live staging/prod NOT TESTED |
| Остаток | M1 dev-lite repo mount; M3 empty SECRET_KEY fail-loud; M4 broker password if requirepass; M5 no Sentry from worker |
| Источник | commits `1c19af5`, `d90af22`, `1cbbec3`; модели: implement — `deepseek-flash[1m]`, plan — `architect`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-TEST-DB-SEED-001 — complete i18n reseed after flush

| Поле | Значение |
|---|---|
| Тип | Test-infra correction; product untouched |
| Результат | dynamic discovery of all `apps/i18n/migrations/*_seed_*.py` in migration order, idempotent reseed before/after transaction tests, fail-loud on empty glob/unknown seeder |
| Проверки | full reuse-DB suite **1214 tests: 1201 passed, 13 skipped, exit 0** (13:00); targeted transaction+home 4 passed; ruff/format/mypy clean; code-reviewer ACCEPT + delta ACCEPT |
| Статус | **COMPLETED**; test-only; no product acceptance claimed |
| Остаток | interrupted run can leave reuse-DB unseeded until next transaction test; one unreproduced step-up flake noted |
| Источник | commits `8e5f507`, `995f5d2`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-RUNTIME-ORPHAN-001 — ref-aware runtime TTL cleanup

| Поле | Значение |
|---|---|
| Тип | P1 ZIP storage lifecycle (§5.5); code-reviewer reject (worker mount) → delta accept |
| Результат | ежедневный `cleanup_orphan_runtimes`: flat/host-раскладки, symlink/non-hash skip, защита `GameVersion.runtime_hash`, TTL 24 ч, идемпотентность, лог `pipeline.runtime_orphan_removed`; worker rw `runtime_data` + `ZIP_PUBLIC_RUNTIME_ROOT` |
| Проверки | 4 новых теста (referenced/expired/fresh/symlink/flat, идемпотентность, beat/task, missing/symlink root) + compose regression; полный suite **1214 tests: 1201 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (383); live worker recreation + aged orphan removal с логом |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; live beat/staging NOT TESTED; §5.5 закрыт |
| Остаток | referenced-protection только unit (dev-БД без GameVersion); default worker получил rw runtime-том (осознанно); TTL не настраивается per-game |
| Источник | commit `34f237f`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-ZIP-CONCURRENT-IMPORT-001 — same-game import race

| Поле | Значение |
|---|---|
| Тип | P1 ZIP pipeline integrity (§5.5); code-reviewer reject → delta accept |
| Результат | advisory xact lock по technical_id + adoption карточки; V_ID_CONFLICT vs V_VERSION_DUP; store_runtime усыновляет идентичный бандл после rename-гонки |
| Проверки | threaded race (одна Game/Version, created+duplicate), lock spy, adoption, constraint, forced rename/tampered; полный suite **1210 tests: 1197 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (383) |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; live staging not tested |
| Остаток | orphan runtime закрыт `ARCADE-RUNTIME-ORPHAN-001` (`34f237f`); error-code asymmetry; report mutation after rollback; no barrier in race test |
| Источник | commit `03aaf0f`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-ZIP-JOB-REAPER-001 — stale RUNNING extraction reaper

| Поле | Значение |
|---|---|
| Тип | P1 ZIP pipeline reliability (§5.5); code-reviewer accept after delta |
| Результат | RUNNING >600 s (или null started + old created_at) → TIMEOUT X_JOB_STALE с finished_at; guarded idempotent update; beat 5 мин, task limits; web-late-completion авторитетен |
| Проверки | 3 reaper tests (границы, null, terminal/queued, task body, beat); полный suite **1203 tests: 1190 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (383) |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; live beat NOT TESTED |
| Остаток | beat profile; no CANCEL marker; draft 7d purge; TTL invariant check; OR-index; env not in BA-ENV |
| Источник | commit `1687517`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-EMAIL-RESET-INVALIDATION-001 — reset tokens die with email change

| Поле | Значение |
|---|---|
| Тип | P1 account security (§5.1); security-auditor accept after delta |
| Результат | смена/удаление email инвалидирует PASSWORD_RESET+EMAIL_VERIFY атомарно; confirm сверяет verified/current email и active; inactive token отклоняется |
| Проверки | 25 account tests; полный suite **1200 tests: 1187 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382) |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live staging not tested |
| Остаток | submission-order race — ARCADE-EMAIL-RESET-RACE-001; timing oracle; single-address assumption |
| Источник | commit `26d8075`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-RESTORE-CHECK-001 — verified restore-check

| Поле | Значение |
|---|---|
| Тип | P1 backup/DR integrity (§5.4); security-auditor accept after delta |
| Результат | SHA-256 до/после restore vs BackupRun; empty/unreadable reject; DROP FORCE; required tables + django_migrations; meta counts; malformed SQL fails |
| Проверки | 22 unit restore-check; полный suite **1197 tests: 1184 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382); real dev restore OK (44 tables/42 migrations/10 required), temp DB dropped; staging/prod NOT TESTED |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT** |
| Остаток | A→B→A swap window; no concurrent advisory lock; structural-only; superuser role owner-gated; baked image rebuild for cron; file-level S608 noqa |
| Источник | commit `cdb567a`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-CONTENT-LENGTH-001 — malformed header returns 400/413

| Поле | Значение |
|---|---|
| Тип | P1 API robustness (§6 п.9); code-reviewer reject → delta accept |
| Результат | defensive `_content_length`: missing/empty → 0, non-numeric/negative → 400 E_INVALID_REQUEST, > MAX → 413; except pinned `# fmt: skip` |
| Проверки | unit boundaries + dispatch-level authenticated/CSRF 400; full suite **1188 tests: 1175 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382) |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; live HTTP/gunicorn not tested |
| Остаток | int() leniency like Django/DRF; chunked/no-header rejected by DRF (pre-existing); 413 dispatch not exercised (view-level) |
| Источник | commit `ab62a7d`; test-flake fix `116efbd`; модели: implement — `deepseek-flash[1m]`, review — `code-reviewer` (`deepseek-v4-pro`, text-only) |

## ARCADE-RATINGS-BLOCK-001 — blocked votes excluded immediately

| Поле | Значение |
|---|---|
| Тип | P1 ratings/account integrity (TS §2.9 п.4); security-auditor review after delta |
| Результат | recalc всех игр пользователя при block/unblock/staff transition/delete в детерминированном game-id порядке; vote() берёт User-lock и повторно проверяет is_active; голоса остаются в БД и возвращаются при unblock |
| Проверки | 5 test_ratings_block + 30 related; полный suite **1183 tests: 1170 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382); security-auditor **accept** (delta: ordering-тест на non-monotonic UUID) |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live staging not tested |
| Остаток | thread race test blocked by TEST-DB-SEED; nightly recalc/backfill — ARCADE-RATINGS-NIGHTLY-001; O(votes) block cost; session is_active residuals |
| Источник | commit `766029e`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-CRM-BLOCK-IDEMPOTENT-001 — explicit block/unblock

| Поле | Значение |
|---|---|
| Тип | P1 CRM account safety (§5.1); security-auditor review |
| Результат | явные идемпотентные block/unblock вместо toggle; no-op без audit; реальный переход — audit + revoke SDK-сессий; toggle-маршруты удалены; race-тесты переведены на block_user |
| Проверки | 27 `test_crm_users`; полный suite **1178 tests: 1165 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382); security-auditor **accept**, findings informational/minor |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live staging not tested |
| Остаток | rating aggregates exclusion — next ARCADE-RATINGS-BLOCK-001; no-op revoke legacy window; activate/heartbeat is_active; tombstone wording; unblock 403/CSRF test |
| Источник | commit `88c2a64`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-ROLLBACK-SAFE-001 — publication history and safe rollback

| Поле | Значение |
|---|---|
| Тип | P0/P1 publication safety; security-auditor reject → delta accept |
| Результат | publish/rollback audit пишется атомарно с переключением; rollback только на ранее опубликованную версию, с validation/autotest и score rules текущей версии; hidden/archived сохраняются, draft/review отклоняются; CRM не дублирует audit |
| Проверки | 12 rollback tests + CRM audit/step-up; полный suite **1177 tests: 1164 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382); ложная PEP 758 syntax-находка опровергнута исполнением |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live staging not tested |
| Остаток | concurrency test blocked by TEST-DB-SEED; pre-audit/direct publications без истории блокируются; future scheduled-publish must call publish_version; score-rule epoch — owner decision |
| Источник | commit `ecfb419`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-REGISTRATION-LIMITS-001 — device + IP registration limits

| Поле | Значение |
|---|---|
| Тип | P1 abuse/NAT protection; security-auditor reject → delta accept |
| Результат | device 3/сутки (CSRF-derived interim key, IP fallback) + IP 30/сутки; reserve/release вокруг формы; IPv6 /64 и IPv4-mapped; throttle cache JSON serializer делает INCR атомарным на реальном Redis; ConnectionInterrupted fail-closed |
| Проверки | 49 targeted + real-Redis конкурентный тест (29 seed + 20 потоков → ровно один allowed); полный suite **1166 tests: 1153 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382) |
| Статус | **IMPLEMENTED / SECURITY-AUDITOR ACCEPT; OWNER DECISION REQUIRED** (device cookie, challenge/100) |
| Остаток | CSRF device rotation (~1/token-cycle); hard 30/day без challenge и блока 100; denied attempts keep slots (NAT burst DoS); release TOCTOU; production trusted-proxy allowlist; live load/staging not tested |
| Источник | commit `bbfdcaf`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-AUTH-THROTTLE-001 — atomic account limits, fail-closed

| Поле | Значение |
|---|---|
| Тип | P0 auth/abuse protection; security-auditor initial + delta review |
| Результат | account counters в выделенном `throttle` (noeviction, socket timeouts 1 s); атомарный reserve login 5/15 мин и 2FA 10/15 мин до Argon2; success очищает account; IP failures 60/15 и 30/15; reset 3/ч + 20/ч; registration slot reserve/release; auth и complaints fail-closed, games fail-open; IPv6 /64; casefold reset; owner-recovery audit |
| Проверки | 43 targeted; полный suite **1159 tests: 1146 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean (382); security-auditor **accept**, delta **accept**, new bypass none |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live Redis/load/staging not tested |
| Остаток | account-lockout DoS policy; IP-failure burst race; touch-repair без Lua; malformed 2FA IP; shared unknown-IP; registration device key — T3; challenge O4 |
| Источник | commit `de08292`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-THROTTLE-001 — session scopes, results/report IP caps

| Поле | Значение |
|---|---|
| Тип | P0 API abuse protection; security-auditor review |
| Результат | create/activate/close разделены по scope (create 30/ч + guest IP 600/ч; activate/close — отдельные 30/ч); results subject 60/ч + IP 1200/ч; complaints 5/сутки subject + 30/сутки IP |
| Проверки | 9 targeted; полный suite **1147 tests: 1134 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean; security-auditor **accept**, findings non-blocking |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; live Redis/NAT/staging not tested |
| Остаток | authenticated sessions_ip exemption; heartbeat invalid-id buckets; reports fail-open до AUTH-THROTTLE-001; нет throttle socket timeouts; challenge O4; DRF counters non-atomic |
| Источник | commit `b953419`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-RESULT-VERIFICATION-001 — missing eventLog/seed quarantine

| Поле | Значение |
|---|---|
| Тип | P0 result integrity/security; security-auditor review |
| Результат | verification-profile results missing eventLog or non-empty seed are quarantined; no LeaderboardEntry; blank seed reaches quarantine; empty manifest profile does not mask game profile |
| Проверки | 25 targeted result tests; full suite **1144 tests: 1131 passed, 13 skipped, exit 0** (fresh DB); ruff/format/mypy clean; security-auditor accept, delta (blank seed + empty-profile precedence) accept — no new bypass |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; product/staging not claimed |
| Остаток | empty `events` heuristic gap; staging/live not tested |
| Источник | commit `1fc0e97`; модели: implement — `deepseek-flash[1m]`, review — `security-auditor` (`deepseek-v4-pro`, text-only) |

## ARCADE-SESSION-LIFECYCLE-001 / PLAY-001 / HEARTBEAT-SUBMIT-001 / PAGEHIDE-001

| Поле | Значение |
|---|---|
| Тип | Product session lifecycle / player UX; independent code review |
| Результат | `7da168a`: lazy stale expiry + 5-min beat + two-phase locks; `35ae98f`: GET shell, player creates session; `f7a3779`: final heartbeat; pagehide keepalive close |
| Проверки | 46 session tests incl. sweep vs beat race; play 3/3; JS 31/31; reviewer accept (B1b after e2e fix); full suite 1137/1129/8 exit 0 |
| Статус | **COMPLETED / CODE-REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | real Playwright E2E, live beat/Redis and staging NOT TESTED; browser kill may skip pagehide |
| Источник | commits `7da168a`, `35ae98f`, `f7a3779`, `cb92702` |

## AI-HQ-CI-001 — CI quality gate

| Поле | Значение |
|---|---|
| Тип | CI/test infrastructure; independent code review |
| Результат | `a0aa34b`: redis-throttle service/env, ruff/mypy autonomy+scripts, self_check FakeRunner, sandbox-copy test, diagnostic coverage step |
| Проверки | 38 affected tests; mypy 381 files; ruff clean; autonomy/devcontrol coverage 73 %; review accept + delta |
| Статус | **IMPLEMENTED / REVIEW ACCEPT; GitHub CI run NOT VERIFIED** (нет gh/токена) |
| Источник | commit `a0aa34b` |

## AI-HQ-A1 — trusted sandbox-only agent checks

| Поле | Значение |
|---|---|
| Тип | P0 security hardening of autonomy control plane; security-auditor review |
| Результат | `1f46062`: five exact sandbox commands (no wildcard), task-bound source-root, `.git`/gitdir validation, node-only JS sandbox, Git-derived changed files, protected host-exec surfaces, reviewer no Bash |
| Проверки | 69 affected tests; JS 26/26; source-root smoke 41/41; full suite 1130/1122/8 exit 0; security verdict accept after 3 rounds |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-040 OS-sandbox; full-suite-only runs; apps/ in web container; CLI exact-match semantics not dynamically verified |
| Источник | commit `1f46062` |

## AI-HQ-A2 — immutable candidate QA

| Поле | Значение |
|---|---|
| Тип | P0 control-plane integrity; security-auditor review |
| Результат | `45a69f1`: commit candidate before QA, clean QA worktree at exact SHA, full diff, strict QA/reviewer JSON, Git-derived files, merge only after both gates |
| Проверки | 23 affected tests; malformed reviewer never merges; full suite 1132/1124/8 exit 0; security accept |
| Статус | **COMPLETED / SECURITY-AUDITOR ACCEPT**; product/staging/prod не заявляются |
| Остаток | QA/reviewer model trust; huge diff argv/context; R-040 |
| Источник | commit `45a69f1` |

## ARCADE-ARTIFACTS-STREAMING-001 — artifact streaming + ZIP hash

| Поле | Значение |
|---|---|
| Тип | Security/performance hardening via AI HQ; no schema/contract change |
| Результат | `8d22aee` + `167ece6`: SHA-256 before body, chunked package streaming, temp-file runtime zip, spool cleanup on any failure |
| Проверки | 13 targeted artifact tests; ruff/mypy clean; reviewer accept; full suite 1112/1104/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-050 double-read/in-place swap, runtime zip not hash-verified, E2E NOT TESTED |
| Источник | commits `8d22aee`, `167ece6`; evidence в `.autonomy/evidence/` |


## ARCADE-RUNTIME-SCHEMA-SINGLE-SOURCE-001 — generated host schemas

| Поле | Значение |
|---|---|
| Тип | Runtime maintainability via AI HQ; wire behavior preserved |
| Результат | `f9a75d4` + `d1c4e6f`: generated host registry, parity test, unsupported-keyword guard; DRAFT schema tightenings R-055 |
| Проверки | JS 23/23; registry tests 4/4; generator --check; full suite 1113/1105/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | build does not auto-generate; browser/staging E2E NOT TESTED; R-055 contract confirmation |
| Источник | commits `f9a75d4`, `d1c4e6f`; evidence в `.autonomy/evidence/` |


## ARCADE-SESSION-LOCK-ORDER-001 — App F lock order

| Поле | Значение |
|---|---|
| Тип | Reliability/concurrency fix via AI HQ; no schema change |
| Результат | `92ef3b1` + `f871f06`: submit_result/heartbeat User lock before GameSession + is_active check |
| Проверки | 3 concurrency tests; targeted 22/22; race suite 8/8; full suite 1116/1108/8 exit 0; reviewer accept |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | R-056 put_storage; live load/staging E2E NOT TESTED |
| Источник | commits `92ef3b1`, `f871f06`; evidence в `.autonomy/evidence/` |


## ARCADE-CRM-MODERATION-PAGINATION-001 — moderation queues pagination

| Поле | Значение |
|---|---|
| Тип | CRM UX implementation via AI HQ; no schema change |
| Результат | `07a287a` + `380cd11`: 50/page rating and complaint queues, full-set rating summary, filters and both page positions preserved |
| Проверки | 13 targeted tests; ruff clean; reviewer accept; full suite 1117/1109/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | browser/staging NOT TESTED |
| Источник | commits `07a287a`, `380cd11`; evidence в `.autonomy/evidence/` |


## ARCADE-STORAGE-LOCK-ORDER-001 — storage write lock order

| Поле | Значение |
|---|---|
| Тип | Reliability/concurrency fix via AI HQ; no schema change |
| Результат | `bcd99a7`: User lock + is_active before storage advisory/row in put_storage; guest branch unchanged |
| Проверки | 4 race tests; targeted 26/26; ruff/targeted mypy; reviewer accept; full suite 1121/1113/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | live load/staging E2E NOT TESTED |
| Источник | commit `bcd99a7`; evidence в `.autonomy/evidence/` |


## ARCADE-ARTIFACTS-SINGLE-PASS-001 — single-pass ZIP hash

| Поле | Значение |
|---|---|
| Тип | Security hardening via AI HQ; no schema/contract change |
| Результат | `ee9e9c4`: hash-while-spooling from verified fd, serve only verified spool; no body on mismatch |
| Проверки | 15 targeted artifact tests; ruff/mypy clean; reviewer accept; full suite 1123/1115/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | runtime zip not hash-verified; real nginx/volume E2E NOT TESTED |
| Источник | commit `ee9e9c4`; evidence в `.autonomy/evidence/` |


## ARCADE-RUNTIME-HASH-VERIFY-001 — runtime tree digest

| Поле | Значение |
|---|---|
| Тип | Security/integrity hardening via AI HQ; no schema/contract change |
| Результат | `8f9f7ac`: per-file SHA-256 while zipping, canonical tree digest vs `runtime_hash`, no body on mismatch |
| Проверки | 17 targeted artifact tests; ruff/mypy clean; reviewer accept (0 findings); full suite 1125/1117/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | real nginx/volume E2E and large-runtime load NOT TESTED |
| Источник | commit `8f9f7ac`; evidence в `.autonomy/evidence/` |


## ARCADE-SDK-ABORT-PENDING-001 — SDK pending-request abort

| Поле | Значение |
|---|---|
| Тип | SDK lifecycle implementation via AI HQ; wire contract unchanged |
| Результат | `ebe7d30` + `b34a288`: exit/newSession settles pending requests, clears timers, ignores late responses |
| Проверки | JS 26/26; SDK contract/package tests; reviewer accept; full Python suite 1125/1117/8 exit 0 |
| Статус | **COMPLETED / AI HQ REVIEW ACCEPT**; product/staging/prod не заявляются |
| Остаток | browser/staging E2E NOT TESTED |
| Источник | commits `ebe7d30`, `b34a288`; evidence в `.autonomy/evidence/` |


## ARCADE-RUNTIME-BUILD-SCHEMAS-001 — BLOCKED

| Поле | Значение |
|---|---|
| Тип | Build integration proposal via AI HQ |
| Результат | Не merged: QA blocker — npm build runs in Docker assets stage without scripts/schemas/python3; Dockerfile change out of scope |
| Проверки | QA fail с конкретным evidence; parity test/check:schemas уже защищают drift |
| Статус | **BLOCKED — infra/owner decision**; продуктовая функциональность не затронута |
| Источник | `.autonomy/state.json`, QA evidence |

## ARCADE-LIVE-ROOM-004 — LR-3 reliability

| Поле | Значение |
|---|---|
| Цель | Доказать корректность Live Room при повторах, гонках, нагрузке, restart и Celery |
| Область | `RoomCreateRequest`, API/SDK/host/live.js, PostgreSQL races, load, recovery, host-loss, observability |
| Результат | Create idempotency strict subject+payload+TTL; 12 race tests; cleanup/read race fixed; real 125-s host-loss committed E2E; redacted events |
| Проверки | idempotency 13; races 12; observability 4; recovery 3; Live 25; loadtest guard 1; QA executed 32 targeted + 26 existing/guard; load point reproduced; JS 40; ruff/mypy clean; full gate **1324 passed, 17 skipped, exit 0**; exact-commit CI **#157 success** (e2e incl. host-loss) |
| Статус | **IMPLEMENTED / CODE+SECURITY REVIEW ACCEPT / QA WITH RESERVATIONS / CI #157 SUCCESS**; product acceptance owner |
| Остаток | HTTP/production load, long soak, SIGKILL/Redis failure, throttle headroom 26/30, product acceptance |
| Источник | `docs/foundation/LIVE_ROOM_LR3_REPORT.md`, `LIVE_ROOM_LR3_LOAD_BASELINE.md`, `LIVE_ROOM_LR3_RECOVERY.md`; модели: implement — `deepseek-flash[1m]`, reviews — `code-reviewer`/`security-auditor` (`deepseek-v4-pro`, text-only), QA — `qa-engineer` (`deepseek-flash[1m]`) |

## ARCADE-CI-AUTONOMY-RESTORE-001 — autonomy CI repair

| Поле | Значение |
|---|---|
| Цель | Восстановить green CI после run #153 без ослабления sandbox/checks |
| Область | `autonomy/landlock.py`, `autonomy/orchestrator.py`, worktree tests, GitHub Actions |
| Результат | `f89ece6`: targeted interpreter read roots; test-only `checks_runner`; regression failed-checks block |
| Проверки | autonomy 101 passed; run #154 на `f89ece6` — success (quality/frontend/e2e/image/django-next); independent code+security ACCEPT |
| Статус | **COMPLETED / CI VERIFIED / REVIEW ACCEPT** |
| Остаток | Landlock runtime на ином kernel; production deploy не проверялся |
| Источник | commit `f89ece6`; run `https://github.com/ElkinVA/breaktime-arcade/actions/runs/45786462804` |

## ARCADE-LIVE-ROOM-003 — Live Room LR-2b

| Поле | Значение |
|---|---|
| Цель | Отдельный Live Room картридж, все фазы, reconnect/stale, приватность, multi-browser E2E |
| Область | `games-src/whos_undercover_live`, `apps/rooms` create validation, E2E, CI seed |
| Результат | `whos_undercover_live` 1.0.0 SDK `^1.2`; E_BALANCE/E_UNDERCOVER; stale retry; en/ru fallback; 3 Playwright scenarios |
| Проверки | integration 25; package 5; browser 3 (+ current-source harness 3); JS 40; ruff/format clean; mypy 406; full gate **1291 passed, 17 skipped, exit 0 (814 s)** |
| Найдено и исправлено | Mr. White input wipe on poll; double create/join; stale async writes; tie scenario not true 2:2 |
| Остаточные minor | side-effecting GET room read; no IP-secondary command bucket; bool coercion `ready` (pre-existing) |
| Статус | **IMPLEMENTED / INDEPENDENT CODE+SECURITY REVIEW ACCEPT**; product acceptance owner |
| Остаток | LR-3 load/crash/observability; host-loss E2E; server create idempotency; 5-min forfeit/120-s claim UX sign-off |
| Источник | `docs/foundation/UNDERCOVER_LIVE_LR2B_REPORT.md`; commit `2c9d8f7`; E2E tests; CI run #155 — success (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/45801918631`) |

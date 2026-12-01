# PROJECT_MEMORY_GUIDE — Breaktime Arcade

**Статус:** `ACTIVE` — единая карта памяти и протокол восстановления контекста.
**Дата создания:** 2026-12-01.
**Ветка создания:** `docs/BA-GOVERNANCE-CLEAN-PORT-001`.
**Base:** `b59cc120dc6abb8978a478535362571d502773f6` (`origin/main`).
**Назначение:** сохранить для Claude Code Agent и ChatGPT не только список
файлов, но и причины решений, границы доверия к источникам, историю ошибок и
точку продолжения. Этот документ — навигатор и протокол, а не замена ТЗ,
`TASK_HISTORY`, отчётам и реестрам.

> Пока PR #2 не merged, этот файл существует только в ветке
> `docs/BA-GOVERNANCE-CLEAN-PORT-001`. ChatGPT и агент должны читать его с
> точного PR head SHA, а не с `main`.

---

## 0. Быстрая карточка восстановления

Порядок для новой сессии агента:

1. `docs/governance/PROJECT_EXECUTION_MANDATE.md` — действующий режим и
   приоритеты владельца.
2. `docs/handoff/PROJECT_MEMORY_GUIDE.md` — этот документ.
3. `docs/handoff/ACTIVE_WORK.md` — актуальные PR, ветки, HEAD, CI и owner
   gates на дату последней сверки.
4. `docs/handoff/CONTEXT_RECOVERY.md` — пошаговое восстановление после
   сбоя/`/compact`/смены машины.
5. Только затем — `NOW.md`, `PROJECT_STATUS.md`, `BACKLOG.md` и точные
   реестры; помнить, что это исторические снимки, а не разрешение на работу.

Минимальная проверка фактического состояния **до любых выводов**:

```bash
git fetch origin
git status --short --branch
git rev-parse HEAD
git log -5 --oneline
git ls-remote origin refs/heads/main
```

Для GitHub:

```bash
curl -s https://api.github.com/repos/ElkinVA/breaktime-arcade/pulls?state=open
curl -s https://api.github.com/repos/ElkinVA/breaktime-arcade/actions/runs?head_sha=<SHA>
```

Не начинать задачу, пока не совпали: выданный владельцем/ChatGPT base,
фактический branch/HEAD, PR state, acceptance criteria. Расхождение — стоп и
один конкретный вопрос, а не «полезная инициатива».

---

## 1. Контракт памяти

### 1.1. Что считается источником истины

Приоритет при конфликте (сверху вниз):

1. Последнее явное решение владельца.
2. Текущее задание владельца/ChatGPT с base, scope и acceptance criteria.
3. `docs/governance/PROJECT_EXECUTION_MANDATE.md`.
4. Нормативное ТЗ: `technical_specification/ts_site.txt` (BA-PLAT-4.2) и
   `technical_specification/ts_game.txt` (BA-GAME-2.2); утверждённые
   внутренние контракты и ADR — только в пределах ТЗ.
5. Фактический код, миграции, тесты и CI на **точном** commit.
6. `PROJECT_MEMORY_GUIDE` + `ACTIVE_WORK` + `CONTEXT_RECOVERY`.
7. `NOW.md`, `PROJECT_STATUS.md`, `BACKLOG.md`, `TASK_HISTORY.md`,
   `AUDIT_REGISTER.md`, `RISK_REGISTER.md`, `OWNER_DECISIONS.md`.
8. Старые автономные инструкции, исторические отчёты и датированные снимки.

Историческая запись не удаляется и не «исправляется задним числом». Новое
решение обязано явно указать, какое прежнее решение/статус оно заменяет.

### 1.2. Обязательные поля памяти

Для каждого важного знания фиксируются:

- **ID** задачи/решения/риска;
- **дата** и, если есть, **base/head commit SHA**;
- **статус**;
- **что изменено/решено**;
- **почему** (причина, альтернативы, ограничения);
- **доказательство**: файл, тест, CI run, отчёт, ревью;
- **кто проверил**: agent/QA/Pro review/владелец;
- **остаточные риски**;
- **связь со следующей работой**;
- **supersedes/superseded-by**, если решение заменено.

Без provenance знание считается гипотезой, а не фактом.

### 1.3. Статусы не схлопываются

Один результат может одновременно иметь разные статусы:

| Статус | Значение |
|---|---|
| `IMPLEMENTED` | Код/документ существует; не обязательно проверен |
| `QA PASS` | Фактические целевые/полные проверки прошли |
| `REVIEW ACCEPT` | Независимый code/security review принял |
| `CI GREEN` | GitHub Actions на точном SHA завершился успешно |
| `OWNER ACCEPTED` | Только явное решение владельца |
| `PARTIAL` | Часть acceptance criteria не выполнена |
| `BLOCKED` | Нужно внешнее/owner-решение или зависимость |
| `SUPERSEDED` | Заменено более новым решением; история сохранена |

`IMPLEMENTED` ≠ `ACCEPTED`; QA агента ≠ независимая проверка; зелёный
локальный тест ≠ зелёный remote CI.

---

## 2. Как восстанавливают контекст разные участники

### 2.1. Claude Code Agent

1. Прочитать mandate и этот guide; не полагаться на остатки прошлой сессии.
2. Открыть `ACTIVE_WORK.md`; сверить его дату/HEAD с `git` и GitHub API.
3. Прочитать задание владельца/ChatGPT; зафиксировать task ID, base, scope,
   acceptance criteria и запреты.
4. Снять baseline: `git status`, `git rev-parse HEAD`, `git log`,
   `git diff --check`, целевые тесты/линтеры.
5. Только потом читать исторические `NOW/PROJECT_STATUS/BACKLOG` — как
   историю, с учётом даты и commit, а не как текущее разрешение.
6. Для технической задачи найти точный раздел ТЗ и фактический код/тесты;
   отделять факты от гипотез.
7. После работы — обновить память по §8 и вернуть отчёт с точными SHA,
   командами, exit codes и residual risks.

Агент не выбирает READY-задачу, не продолжает «следующий пакет», не
запускает timer/service/orchestrator и не меняет protected-файлы.

### 2.2. ChatGPT через GitHub

ChatGPT не видит локальные worktree, `.env`, `.autonomy`, несохранённые
файлы и транскрипты агента. Его источник — GitHub.

Порядок:

1. Определить, какой объект проверяется: `main`, PR branch или конкретный
   commit. Использовать URL с exact SHA, а не только branch tip:
   `https://github.com/ElkinVA/breaktime-arcade/tree/<SHA>`.
2. Прочитать `docs/governance/PROJECT_EXECUTION_MANDATE.md`,
   `docs/handoff/PROJECT_MEMORY_GUIDE.md` и `ACTIVE_WORK.md` **с этого SHA**.
3. Сверить PR base/head через GitHub API и убедиться, что в отчёте агента
   указан тот же head SHA.
4. Проверить CI именно на этом SHA; не переносить результаты другого run.
5. Читать `TASK_HISTORY` и отчёты как историю; проверять дату/commit.
6. Если файл существует только в PR-ветке, цитировать его с head SHA и
   указывать «unmerged».
7. Не считать GitHub PR description доказательством: descriptions устаревают.
8. При расхождении локального отчёта и GitHub — верить GitHub для
   опубликованного состояния, а агенту задать один вопрос о расхождении.

Минимальный набор для ChatGPT:

- `docs/governance/PROJECT_EXECUTION_MANDATE.md`
- `docs/handoff/PROJECT_MEMORY_GUIDE.md`
- `docs/handoff/ACTIVE_WORK.md`
- `docs/handoff/CONTEXT_RECOVERY.md`
- `TASK_HISTORY.md` (последние записи + нужный ID)
- `PROJECT_STATUS.md`/`BACKLOG.md` (как исторический контекст)
- `OWNER_DECISIONS.md`, `RISK_REGISTER.md`, `AUDIT_REGISTER.md` (по задаче)
- точный раздел ТЗ и код/тесты для технической проверки

### 2.3. Протокол «двух версий памяти»

Чтобы предотвратить расхождение:

1. Каждая задача заканчивается одним docs-коммитом, который обновляет
   `ACTIVE_WORK.md` и, при необходимости, `TASK_HISTORY.md`.
2. В отчёте агента всегда есть **base SHA**, **head SHA**, **PR URL**,
   **CI run URL/SHA**, список файлов и residual risks.
3. ChatGPT сверяет отчёт с GitHub по SHA; при несовпадении не начинает
   следующую задачу.
4. Новая сессия агента начинает с `ACTIVE_WORK.md` и `git`/GitHub, а не с
   памяти предыдущего диалога.
5. Если PR description отстал, это фиксируется как process gap; источником
   остаётся commit/CI, а не description.
6. Не переносить знания из одной ветки в другую без явного port-коммита и
   provenance-записи.

---

## 3. Память владельца

### 3.1. Продуктовое видение

Breaktime Arcade — публичная браузерная аркада: портал с каталогом игр,
аккаунтами, рекордами, оценками и CRM; каждая игра — отдельный origin,
статический runtime bundle, связь с платформой только через SDK. Игры
добавляются/обновляются ZIP-пайплайном, published-игры доступны без
регистрации. Это нормативная рамка BA-PLAT-4.2/BA-GAME-2.2; детали — в ТЗ и
`docs/contracts/`.

### 3.2. Действующие приоритеты (2026-11-30/2026-12-01)

1. Завершить Breaktime Arcade как работающую публичную платформу.
2. Подготовить развёртывание на сервере.
3. Запустить платформу для пользователей.
4. AI HQ expansion отложен до запуска; AI HQ используется только как
   dev/QA-инфраструктура, если это напрямую помогает выпуску.
5. Только ручной цикл: владелец → ChatGPT → агент → независимая проверка;
   после отчёта — стоп до следующего задания.

Источник: `docs/governance/PROJECT_EXECUTION_MANDATE.md` (OWNER-AUTHORIZED,
2026-11-30) и текущее задание владельца 2026-12-01.

**Почему режим изменён:** в доступных постоянных файлах нет отдельной записи
об инциденте/триггере перехода. Mandate фиксирует цель (сфокусировать проект
на завершении и запуске, остановить автономное расширение) и новый цикл;
точную причину/owner-message не реконструировать. Решения по текущему режиму
уже зафиксированы: `OD-GOV-001…005` внесены в `OWNER_DECISIONS.md` §A.14
(2026-12-01). Отдельный новый `OD-GOV-*` для этого перехода не требуется;
исходный триггер остаётся недокументированным и не реконструируется.

### 3.3. Решения владельца: как читать

Полный реестр — `docs/decisions/OWNER_DECISIONS.md` (383 строки, разделы A–D).
Не пересказывать его целиком; использовать ID:

- **A** — только явные решения владельца (статусы приёмки, Accept-Language,
  DB-001/005/006/007, ZIP isolation, retention direction, Live Room, продукт).
- **B** — нормативные требования и технические замечания, **не** решения
  владельца.
- **C** — временные ограничения отдельных задач.
- **D** — делегированные технические решения Architect (ADR-APPF-001), не
  owner acceptance.

`APPF-DEC-001…045` — предложения агента, не решения владельца. Не выдавать их
за owner decision.

Даты исходных сообщений владельца в `OWNER_DECISIONS` не сохранялись; дата
фиксации не равна дате решения. Для текущего режима использовать явную дату
mandate (2026-11-30) и текущее задание, а не реконструированную дату старой
записи.

### 3.4. Supersession log

| Что заменено | Новое основание | Что сохраняется |
|---|---|---|
| Autonomous auto-next (`OD-AUTONOMY-001/002/004/007`) как режим исполнения | Owner mandate 2026-11-30: manual handoff only | История решений, техническая приёмка `OD-AUTONOMY-003`, security/evidence требования |
| Timer `ACTIVE` (2026-11-27) | Mandate 2026-11-30; локальная проверка 2026-11-30: timer inactive | Исторические записи NOW/PROJECT_STATUS/TASK_HISTORY |
| Приоритеты roadmap 2026-11-26 (Live Room/AI HQ expansion) | Mandate 2026-11-30: завершение сайта → deploy → launch; AI HQ отложен | Сами продуктовые решения и история LR |
| «Push только main» в старом `CLAUDE.md` | Текущий PR-based workflow и mandate §E | Запрет force/rewrite и требование проверок |
| `.claude/README` «autonomous loop» как рабочий режим | Manual mandate | Описание инструментов/моделей как историческая справка |
| `docs/working-agreement/PROJECT_EXECUTION_MANDATE.md` (локальная редакция) | `OD-GOV-001` 2026-12-01: canonical — `docs/governance/...` | Файл/commit `e078607` сохраняются как historical/superseded |
| Старые auto-load инструкции (push main/auto-next) | `OD-GOV-001` + owner authorization 2026-12-01 | `.claude/README`, `ba-development` и `CLAUDE.md` обновлены и закоммичены в PR #2 (HEAD `cdf353db`); остальные conflicts — proposals |

Новое решение не удаляет старую запись; в реестрах указывается
`SUPERSEDED BY <ID/date>`.

### 3.5. Owner gates (не решать агенту)

- Production deploy, домены/DNS/TLS, хостинг, секреты.
- Legal/Privacy/Terms/cookies, DSA/EN 301 549, GDPR-основания.
- Платные/внешние провайдеры: email, S3/CDN, Sentry, CAPTCHA.
- Реальные пользовательские данные, необратимые операции, расходы.
- Продуктовая приёмка игр/срезов App F; публикация игры как продукта.
- Draft isolation schema §4.1, PB `is_public`, retention/сроки, спорные
  контракты; всё, что явно помечено `OWNER APPROVAL REQUIRED`.
- `ARCADE-BACKUP-TARGET-001`: реальный target/credentials/workload identity,
  custody/rotation, immutable retention, RPO/RTO, restore-drill window.

Технические запреты, которые нельзя обходить «ради задачи»: менять стек без
письменного согласования; SQLite для тестов; React/Vue/SPA/Alpine; плавающие
версии в production; force-push/reset/rewrite истории; `--dangerously-skip-
permissions`; отключение CSRF/CSP/permissions/throttling/origin validation;
секреты в Git/логах/чате; выдача mock/TODO за готовую функцию.

---

## 4. Техническая память

### 4.1. Архитектурная карта

```text
Browser
  -> Nginx (TLS, static, proxy)
  -> Django portal/CRM/API (config.urls, i18n prefixes)
  -> PostgreSQL 18 (system of record)
  -> Redis cache / broker / throttle / zip broker
  -> Celery worker + beat
  -> ZIP worker (isolated, zipnet)
  -> Browser autotest runner (secretless Chromium)

Game origin (separate registrable domain, not portal subdomain)
  -> static runtime bundle (original ZIP unchanged; runtime copy replaces SDK)
  -> official SDK 1.1/1.2 in iframe
  -> same-origin host page -> /api/v1/ (session, ticket, result, storage...)
```

Ключевые инварианты:

- портал/CRM/API — основной домен; игра — отдельный origin и отдельный
  зарегистрированный домен, не поддомен портала;
- cookies портала игре недоступны; SDK — единственный канал;
- launch ticket — одноразовый секрет родительской страницы, не передаётся
  в iframe;
- original ZIP неизменен побайтово; runtime — отдельная копия с официальным
  SDK; `package_hash != runtime_hash`, публикуется только runtime;
- preview/autotest исключаются из продуктовых агрегатов;
- техническая и продуктовая приёмка разделены.

### 4.2. Django-приложения (фактический код)

| Приложение | Ответственность | Основные evidence-файлы |
|---|---|---|
| `core` | UUIDv7/citext/extensions, request-id, JSON logs, CSP/security headers, healthz/readyz, storage | `apps/core/`, `apps/core/health.py` |
| `accounts` | User/профиль/email/токены/2FA/recovery/nickname/legal acceptance | `apps/accounts/models/`, `apps/accounts/services/` |
| `catalog` | Game/GameVersion/переводы/жанры/теги/активы/slug history | `apps/catalog/models/`, `apps/catalog/services/` |
| `i18n` | активные языки, переводы, override, middleware, switcher | `apps/i18n/` |
| `theme` | SiteSettings/ThemeTokenSet/скомпилированный CSS | `apps/theme/` |
| `crm` | staff-интерфейс, публикация/rollback, модерация, аудит, backup/restore | `apps/crm/`, `docs/runbook/backup.md`, `restore.md` |
| `gameplay` | GameSession/ticket, activate/heartbeat/result/close, storage, playtime | `apps/gameplay/` |
| `leaderboards` | публичный leaderboard и `me/best`; модель entry фактически в `gameplay` | `apps/leaderboards/`, `apps/gameplay/models/result.py` |
| `ratings` | оценки 1–5, агрегаты, модерация, nightly recalc | `apps/ratings/` |
| `moderation` | жалобы/блокировки; `ModerationAction` пока отсутствует | `apps/moderation/` |
| `pipeline` | ZIP import drafts, extraction jobs, публикация | `apps/pipeline/` |
| `analytics` | CRM aggregates/exports; raw events/partitions/tracking — пустые заготовки | `apps/analytics/services/`, `apps/gameplay/models/popularity.py` |
| `content` | только `ContentPage`/переводы; legal/consent/SEO/redirect/adslot и публичные `/legal/*` отсутствуют | `apps/content/models/page.py` |
| `rooms` | Live Room server authority, комнаты/фазы/голоса/reconnect | `apps/rooms/`, ADR-LIVE-ROOM-001 |

`docs/architecture.md` — исторический снимок фундамента (2026-11-19/20); он
не описывает текущий объём приложений. Актуальная карта — этот раздел,
код и тесты.

### 4.3. Данные

Ключевые сущности (не полный список; **as-built** — миграции
`apps/*/migrations/` и модели; `docs/foundation/DB_SCHEMA.md`, `ERD.md`,
`ba_schema.sql` — DRAFT/design-only, не реализованная схема). Design и
as-built расходятся: 15 design-only таблиц, 15 переименованных/новых;
`GameSession`/`GameResult`/`GameStorage` используют `subject_type/subject_id`
и `deleted`-tombstone, а не только user/anon FK. Не цитировать design как
фактическую схему.

- `accounts.User`, `UserProfile`, `EmailAddress`, `AccountToken`,
  `AnonymousIdentity`, `RecoveryCode`, `OwnerRecoveryCode`, `LoginEvent`,
  `NicknameHistory`, `NicknameReservation`, `UserLegalAcceptance`.
- `catalog.Game`, `GameVersion`, `GameTranslation`, `GameAsset`, `Genre`,
  `Tag`, `GameGenre`, `GameTag`, `GameSlugHistory`.
- `gameplay.GameSession`, `GameResult`, `LeaderboardEntry`, `GameStorage`,
  `UserGamePlaytime`, `GamePlayCredit`, `GameDailyStats`.
- `ratings.GameRatingVote`, `GameRatingAggregate`;
  `leaderboards` использует entry-модель gameplay.
- `pipeline.GameImportDraft`, `ZipExtractionJob`;
  `crm.BackupRun`, `AdminAuditLog`.
- `rooms.Room`, `RoomMember`, `RoomCommand` (server-side JSONB state).

Инварианты: UUIDv7 PK; `technical_id`/`host_label` immutable после первой
публикации; `GameVersion` content/hash immutable; subject `user/anon/deleted`;
preview/autotest исключаются из агрегатов; уникальность не равна
иммутабельности — защищать сервисом/БД.

### 4.4. API и SDK

Фактические маршруты (см. `config/urls.py` и `apps/*/api/urls.py`):

- health/SEO: `/healthz`, `/readyz`, `/sitemap.xml`, `/robots.txt`;
- `/api/v1/sessions`, `/activate`, `/heartbeat`, `/result`, `/close`;
- `/api/v1/games/{id}/storage` (GET/PUT);
- `/api/v1/games/{id}/leaderboard`, `/me/best`;
- `/api/v1/games/{id}/rating`, `/rating/summary`;
- `/api/v1/reports` (жалобы);
- `/api/v1/rooms`, `/rooms/join`, `/rooms/{id}`, `/rooms/{id}/commands`,
  `/rooms/{id}/leave`;
- публичные страницы с языковым префиксом: `/`, `/<lang>/`, каталог,
  карточка, play, leaderboard, genre; `auth/` и `account/`; CRM `/crm/`.

Нормативно требуемые, но отсутствующие маршруты: `GET
/api/v1/games/{id}/locales/{lang}` и `GET /api/v1/catalog` (модули
`apps/catalog/api/`, `apps/i18n/api/` пусты). Не считать API полным.

Именование на границе: внешний postMessage `sessionId`; create-session
REST возвращает `sessionId` (нормативный `session_id` — известное
расхождение C-001); result REST — snake_case, player/SDK — camelCase;
`expiresAt` остаётся открытым (R-054). `myBest` shape в BA-SDK/ADR/коде
расходится (`value,achievedAt` vs `+rank`) — не выдумывать третью форму.

API same-origin, DRF deny-by-default, CSRF, session authentication; public
endpoints явно `AllowAny`; throttling scopes в `apps/*/api` и settings.

SDK:

- `sdk/1.1.0/ba-sdk.js` + `README.md` — базовый контракт;
- `sdk/1.2.0/ba-sdk.js` + `README.md` — аддитивный room transport;
- `schemas/messages/*.json` — message schemas;
- `docs/contracts/BA-SDK-1.1_v1.1.0.md` — внутренний контракт;
- SDK заменяет `js/ba-sdk.js` при публикации; игра не получает cookies/
  portal identity; origin/source window/schema/session/nonce/expiry/state
  валидируются.

`docs/api.md` — исторический снимок фундамента и содержит устаревшее
утверждение «API не реализован». Актуальный список — этот раздел и код.

### 4.5. ZIP/публикация/runtime

Пайплайн:

1. staff ZIP upload → `GameImportDraft`/`ZipExtractionJob`;
2. isolated `zip-worker` (zipnet, limits, no secrets) → preflight/extract;
3. manifest/schema/package validation; original ZIP сохраняется неизменным;
4. runtime bundle = copy + official SDK; `runtime_hash`/`package_hash`;
5. publication gate: browser autotest (production requires `playwright=true`),
   epoch decision if score rules change. **Первый manual review на этом base
   не enforced:** поля `manual_review_*` и код `V_MANUAL_REVIEW_REQUIRED`
   существуют, но publish path их не проверяет; усиление — в отдельном PR #3
   (unmerged). Не заявлять manual review как действующий gate;
6. atomic publish/rollback; published runtime only;
7. updates of published/hidden/archived are stopgapped by
   `V_PUBLISHED_UPDATE_BLOCKED` until draft isolation §4.1 is owner-approved.

Evidence: `docs/foundation/BA-ZIP-*`, `ARCADE-P4_*`, `ARCADE-P5-*`,
`docs/decisions/ADR-APPF-001.md`; runbooks `add_game.md`/`update_game.md`/
`publish_version.md`/`rollback.md` на этом base **пустые** и не являются
действующей процедурой.

### 4.6. Инфраструктура

- Docker Compose: `web`, `worker`, `beat`, `zip-worker`,
  `browser-autotest`, `db` (PostgreSQL 18), `redis-cache`, `redis-broker`,
  `redis-zip`, `redis-throttle`, `nginx`, `backup`, `restore-check`.
- Redis разделены по назначению: cache (allkeys-lru), broker (noeviction+AOF),
  throttle, zip; не смешивать.
- Dev-lite: `https://portal.test:8443`, web `127.0.0.1:8000`; staging :8444;
  production compose/nginx/домены/TLS/deploy — owner gate, не выполнены.
- Backup на этом base (`origin/main` @ `b59cc12`, PR #2): **plain local
  `pg_dump` + SHA-256 + rotation**; S3/encryption/remote restore отсутствуют.
  Encrypted local + S3 abstraction + remote restore — в PR #4 / локальном
  `main` `265fdd9`, **не merged**; `ARCADE-BACKUP-TARGET-001` всё равно
  BLOCKED. Не смешивать ветки.
- CI: GitHub Actions jobs quality/frontend/e2e/image/django-next on exact SHA.

Runbooks: `install.md`, `FULL_DEPLOYMENT_FROM_ZERO.md` (dev-only и содержит
устаревшие test counts), `backup.md`,
`restore.md`, `incident.md`, `staging_verification.md`, `testing.md` —
частично актуальны; `add_game.md`, `update_game.md`, `publish_version.md`,
`rollback.md`, `rotate_secrets.md`, `owner_access_recovery.md`,
`add_language.md`, `update.md` — **пустые**;
`infra/scripts/{release,restore,rollback}.sh` — пустые. Не выдавать их за
готовые процедуры.

### 4.7. Безопасность

- deny-by-default API; public endpoints explicit;
- CSRF, CSP, permissions, throttling, origin validation не отключать;
- секреты только в `.env*`/`certs`/`creds` вне Git; логи без секретов;
- staging Basic Auth + IP allowlist + noindex + mail sandbox;
- ZIP isolated worker, protection Zip Slip/symlink/bomb/collisions;
- launch ticket one-time, not in iframe;
- Live Room server authority and sanitized snapshots;
- backup passphrase rule относится к encrypted path PR #4/local main; на
  base b59cc12 шифрованного backup нет — не заявлять его;
- Pro review separation and independent security review for risky changes.

### 4.8. Технический долг и ограничения (сводка)

Не дублировать весь `RISK_REGISTER`; ключевые темы:

- staging/production не развёрнуты, `.env.staging`/TLS/DNS/S3/CDN/Sentry/
  WAL/PITR — owner gates;
- draft isolation §4.1 не реализован, обновления published stopgapped;
- manual review первого релиза не enforced на base; усиление в PR #3;
- отсутствуют нормативные `/api/v1/games/{id}/locales/{lang}` и
  `/api/v1/catalog`;
- нет `SecurityEvent`, raw analytics/events/partitions и публичных legal/
  consent-страниц; `ModerationAction`/replay-verifier пусты;
- backup на base — только plain local; encrypted/off-site — PR #4/local
  main, real target BLOCKED;
- много пустых runbooks (`add_game`/`update_game`/`publish_version`/
  `rollback`/`rotate_secrets`/`owner_access_recovery`/`add_language`/
  `update`) и пустых `infra/scripts/{release,restore,rollback}.sh`;
- TOTP secret не шифрован; retention покрывает не все сущности;
- search full-OR fallback может быть медленным; no hard FS quota;
- Live Room product acceptance/load/staging отсутствуют; ADR статус
  «proposed/LR-0» устарел относительно LR-3;
- BA-ENV service list/digest policy не совпадает с compose/Dockerfile;
  не считать его as-built;
- runtime path в коде использует полный hash, а нормативная запись
  12/16 символов — расхождение, требующее решения;
- replay/verification package пуст; heuristic verifier не заменяет replay;
- CRM не имеет актуального технического документа; wizard/roles/step-up
  описаны только кодом и E2E;
- E2E local full gate может быть red из-за stale published runtime;
- R-036 Phase 2, R-038 Dev Control Telegram, R-040 host-user sandbox
  residuals;
- исторические тестовые числа нельзя использовать как текущие.

---

## 5. История разработки

### 5.1. Где полная история

`docs/tasks/TASK_HISTORY.md` — полная хронология подтверждённых работ и
аудитов (≈2800 строк). Она **не заменяется** этим guide. Для каждой задачи
там есть ID, результат, проверки, статус, commit и остатки.

`docs/audits/AUDIT_REGISTER.md` — аудиты/независимые проверки и замечания.
`docs/foundation/*_REPORT.md` — детальные технические отчёты.
`docs/decisions/` — ADR/owner decisions.
GitHub PR/CI — окончательное доказательство опубликованного состояния.

### 5.2. Крупные эпохи (навигация, не замена истории)

| Эпоха | Что произошло | Где доказательства |
|---|---|---|
| Foundation / stages 0–2 | i18n, аккаунты, 2FA, каталог, темы, CRM-каркас | TASK_HISTORY BA-FOUNDATION/BA-STAGE, `docs/foundation/BA-STAGE-*` |
| App F | sessions/tickets, result/leaderboard/storage/playtime/ratings/popularity | APPF-* reports, `apps/gameplay`, `apps/leaderboards`, `apps/ratings` |
| ZIP pipeline | preflight/extract/zip-worker/quota/publish/rollback | BA-ZIP-*, ARCADE-P4/P5 reports |
| P4/P5 games | Neon Snake, Archer, live E2E/CRM | ARCADE_P4/P5, `games-src/` |
| Live Room | rooms/LR-0…LR-3, SDK 1.2, E2E/races | ADR-LIVE-ROOM-001, LR-2b/LR-3 reports, CI #155/#157 |
| Accounts/CRM/E2E | email reset race, browser E2E, i18n, CRM | TASK_HISTORY 2026-11-27, CI runs #159/#163 etc. |
| Governance | manual handoff, clean-base docs PR #2 | PR #2, mandate, b212b94 |
| Backup/off-site | base: plain local backup; encrypted/S3/remote-restore work — PR #4/local main, unmerged | PR #4, `ARCADE-BACKUP-OFFSITE-001_REPORT.md` on PR #4; `docs/runbook/backup.md` on this base |
| Website completion | local feature history/PR #1/#3 (home discovery, CRM publish) | PR #1/#3, local feature branches; not in origin/main until merged |

Точные commit SHA — в TASK_HISTORY/PR, а не в этом guide; они быстро
устаревают. Для текущего состояния использовать `ACTIVE_WORK.md` и GitHub.

### 5.3. Evidence, которое нельзя потерять

- `docs/foundation/*_REPORT.md` — подробные отчёты и причины решений;
- `docs/audits/*` — аудиты, замечания, evidence;
- `TASK_HISTORY` — хронология, включая неудачные попытки/retries;
- CI run URLs и commit SHA — в PR/отчётах; не подменять пересказом;
- `.autonomy/evidence/` — локальная/историческая evidence; не всегда
  закоммичена, не считать GitHub-доступной;
- runbooks — операционные процедуры.

### 5.4. Активная работа

Текущие PR/HEAD/CI — только `ACTIVE_WORK.md`. Не выводить активные задачи
из TASK_HISTORY: незавершённая работа не записывается как завершённая.

---

## 6. Память проблем

### 6.1. Отвергнутые подходы и почему

- WebSocket/Channels для Live Room — отклонён: новый ASGI/deploy surface,
  для turn-based игры достаточно HTTP polling (ADR-LIVE-ROOM-001).
- Redis как source of truth комнат — отклонён: durability/reconnect/audit.
- Клиентская авторитетность ролей — утечка секретов/подмена.
- Audited override публикации без browser E2E — отклонён владельцем;
  production publish требует `playwright=true`.
- Async ZIP import — отложен; sync ≤75 s сохранён для staff-объёма
  (R-041, ADR).
- Обход `V_PUBLISHED_UPDATE_BLOCKED`/version guard — запрещён; сначала
  draft isolation.
- Автономный auto-next/timer — отключён manual mandate 2026-11-30; не
  возвращать без owner decision.
- SQLite для тестов, SPA/React/Vue/Alpine — запрещены CLAUDE/ТЗ.
- Выдумывание отсутствующих BA-SDK-1.1/BA-ENV-1.1/провайдеров — запрещено;
  использовать внутренние контракты/ADR и помечать внешние gates.
- Ослабление permissions/CSRF/CSP/throttling ради зелёного CI — запрещено.

### 6.2. Известные ограничения/дефекты

Смотреть `RISK_REGISTER.md` с ID. Кратко: production/staging, backup target,
draft isolation, manual-review enforcement gap, missing `/locales`/`catalog`
endpoints, empty runbooks/release scripts, no SecurityEvent/raw analytics/
public legal pages, retention/TOTP encryption, search full-OR, Live Room
product acceptance, E2E stale runtime, Dev Control Telegram, R-036/R-040.
Не «закрывать» риск только потому, что он давно в реестре.

### 6.3. Восстановление после проблем

- Упавший тест: `docs/runbook/testing.md`, targeted repro, не менять
  assertions ради зелёного.
- CI failure: читать job/step, проверять точный SHA; локальный PASS не
  заменяет remote.
- Backup/restore: `docs/runbook/backup.md`, `restore.md`.
- Incident/rollback: `docs/runbook/incident.md`, `rollback.md`.
- Контекст потерян: `CONTEXT_RECOVERY.md`.

---

## 7. Текущее состояние

Текущее состояние **намеренно вынесено** в `ACTIVE_WORK.md`, чтобы этот
guide не устаревал при каждом PR. На дату создания guide (2026-12-01):

- canonical published base — `origin/main` @ `b59cc12`;
- PR #2 — docs/manual handoff, Draft, base `b59cc12`;
- PR #4 — backup/off-site, Draft, base `b59cc12`; code head `7f3b512` has
  all five CI jobs green; documentation closeout/retrigger state — в
  `ACTIVE_WORK.md` (не переносить старый результат на новый SHA);
- PR #1/#3 — Draft integration/publish work, не merged;
- production не развёрнут; `ARCADE-BACKUP-TARGET-001` BLOCKED; legal/
  provider/domain gates owner;
- локальный `main` на 86 коммитов впереди `origin/main` и **не является**
  опубликованным состоянием.

Перед любой задачей `ACTIVE_WORK.md` перечитывается и сверяется с GitHub.

---

## 8. Обязательное обновление памяти

### 8.1. Чеклист закрытия задачи

После задачи агент обязан сохранить:

1. task ID, дату, инициатора;
2. base SHA и head SHA, PR URL/CI run;
3. что изменено и почему;
4. файлы/модули;
5. команды проверок, exit codes, PASS/FAIL/BLOCKED/NOT TESTED;
6. независимое review: кто, вердикт, findings;
7. residual risks и owner gates;
8. что осталось непринятым владельцем;
9. следующий шаг/связь со следующей работой;
10. обновлённые `ACTIVE_WORK` и `TASK_HISTORY` (плюс `PROJECT_STATUS`/
    `BACKLOG`/`RISK_REGISTER`/`AUDIT_REGISTER`, если задача их меняет).

Незавершённая работа пишется как `IN_PROGRESS`/`BLOCKED`, не `DONE`.

### 8.2. Куда что писать

| Знание | Основной файл |
|---|---|
| Текущие PR/HEAD/CI | `ACTIVE_WORK.md` |
| Восстановление контекста | `CONTEXT_RECOVERY.md` |
| Стабильная карта памяти/протокол | `PROJECT_MEMORY_GUIDE.md` |
| Полная история задач | `TASK_HISTORY.md` (append) |
| Текущий статус/остатки | `PROJECT_STATUS.md` (append/dated section) |
| Очередь/приоритеты | `BACKLOG.md` (с датой и статусом) |
| Риски | `RISK_REGISTER.md` (ID, статус, mitigation) |
| Аудиты/ревью | `AUDIT_REGISTER.md` + отчёт |
| Owner decisions | `OWNER_DECISIONS.md` (A; не смешивать с B/C/D) |
| Технические решения | ADR в `docs/decisions/` |
| Операционные процедуры | `docs/runbook/` |

### 8.3. Append-only и supersession

- Не удалять завершённые записи и подробные отчёты.
- Не заменять отчёт коротким пересказом.
- Новое решение указывает `supersedes <ID/date>`; старое остаётся с
  `superseded by`.
- Исторические тестовые числа сохраняются с датой/commit; не выдавать за
  текущие.
- Если документ признан историческим, добавить banner и ссылку на текущий
  источник, а не переписывать его содержание.

### 8.4. Шаблон записи

```text
### <TASK-ID> — <короткое название>
- Дата:
- Base / head SHA:
- PR / CI:
- Результат:
- Почему:
- Файлы:
- Проверки (команда → exit code/результат):
- Review (кто/вердикт):
- Остаточные риски:
- Owner acceptance: pending/accepted (ID)
- Следующий шаг:
- Supersedes/superseded by:
```

---

## 9. Восстановление после сбоев

Подробные шаги — `CONTEXT_RECOVERY.md`. Кратко:

- **`/compact`/новая сессия:** mandate → guide → ACTIVE_WORK → git/GitHub →
  задание; не доверять памяти диалога.
- **Аварийное завершение Claude Code:** проверить `git status`/worktree,
  незакоммиченные изменения сохранить, не делать reset/clean/stash; найти
  task/PR по SHA.
- **Сбой WSL/смена машины:** clone repo, `git fetch`, прочитать guide из
  GitHub, проверить PR/CI; локальные `.autonomy`/worktrees не считать
  переносимыми.
- **Переключение ветки:** зафиксировать текущий SHA; не смешивать изменения
  разных задач; проверить, что guide/ACTIVE_WORK читаются с нужной ветки.
- **Откат/изменение commit:** сравнить base/head, найти отчёт/CI для
  старого SHA; не переписывать историю; зафиксировать supersession.

---

## 10. Реестр противоречий и как с ним работать

На 2026-12-01 обнаружены:

1. **Autonomy vs manual handoff.** `NOW`, `PROJECT_STATUS`, `BACKLOG`,
   `TASK_HISTORY` и оставшиеся protected proposals содержат автономные/
   timer/auto-next инструкции. Активные auto-load файлы (`CLAUDE.md`,
   `.claude/README`, `ba-development`) уже приведены к manual handoff и
   закоммичены в PR #2 `cdf353db`. Действует mandate 2026-11-30;
   исторические записи не удаляются; остальные protected-файлы требуют
   отдельного owner action.
2. **PROJECT_STATUS §1 «каркас, не MVP»** против последующих P4/P5/Live
   Room/CRM. Это исторический раздел; текущая точка — ACTIVE_WORK/guide.
3. **BACKLOG 2026-11-21** содержит устаревшие статусы и autonomy queue.
   Использовать только с проверкой TASK_HISTORY/кода; не выбирать READY.
4. **PRODUCT_MASTER_ROADMAP 2026-11-26** приоритеты (Live Room/AI HQ) vs
   mandate 2026-11-30 (finish/deploy/launch). Roadmap исторический.
5. **NOW «Активная задача»/«Следующий шаг»** — старый autonomy snapshot;
   текущая работа только в ACTIVE_WORK.
6. **architecture.md/api.md** описывают фундамент и говорят «API не
   реализован»; фактические маршруты/модули — в §4 и коде. Добавлены
   historical banners.
7. **CLAUDE.md «Push только main»** vs PR-based workflow — **resolved** в PR
   #2 `cdf353db`: manual flow, branch/PR, conflict order; незакоммиченного
   diff нет.
8. **.claude/README** разрешал push main/autonomous loop — **resolved** в PR
   #2 `cdf353db`; остальные skill/agent conflicts — proposals §11.
9. **TASK_HISTORY заканчивается 2026-11-27** и не содержит PR #2/#4/backup
   closeout; незавершённые/новые работы — в PR/ACTIVE_WORK, не выдавать за
   main history.
10. **Разные test counts** (185/403/1366/1424...) — исторические; всегда
    проверять commit/CI.
11. **FIRST_WORKING_VERSION 2026-11-26** («staging stopped», E2E 31/1) —
    исторический снимок, не текущее состояние.
12. **OWNER_DECISIONS A** содержит автономные полномочия; execution-mode
    clauses superseded mandate, история сохранена.
13. **architecture.md ссылается на пустой `docs/spec/`**; нормативные файлы —
    `technical_specification/`; `docs/spec/` не источник требований.
14. **PR descriptions** могут отставать от head (PR #1/#4); источник —
    commit/CI, description обновлять владельцу/при наличии прав.
15. **Две редакции mandate** — port `docs/governance/...` и main
    `docs/working-agreement/...`; тексты и protected list различаются.
    До owner-решения фиксировать путь mandate в каждом отчёте.
16. **Protected-файлы не полностью защищены tooling'ом**: `autonomy/**`,
    `devcontrol/**`, `.claude/agents/**` не входят в hook prefixes;
    `devcontrol/claude-settings.json` разрешает `git push origin main`.
    Предложения — §11; до owner action не полагаться на hooks как на
    единственную защиту.
17. **Skill/agent discovery**: `ba-development` и `autonomy-*` видны в
    каталоге, хотя mandate делает их режим недействительным; нужен owner
    patch/архив, одного текста mandate недостаточно.
18. **Port path drift**: skills/README содержат
    `/home/elkinva/projects/ba`, хотя port живёт в `/tmp/...`; сессия
    должна явно задать проектный root/env.

### 10.1. Конкретные дефекты источников

| Проблема | Где | Как читать |
|---|---|---|
| Дубли `R-057…R-061` с разными смыслами | `RISK_REGISTER`: таблица и notes | Всегда указывать R-ID + контекст; не переиспользовать ID |
| `R-046` timer OFF vs `R-061` timer active | тот же register | Оба исторические; фактическое состояние проверять `systemctl`, а не текст |
| Дубли `ARCADE-SEO-TECH-ACCEPTANCE-001` | `BACKLOG:52` READY и `:108` BLOCKED | Считать BLOCKED-кандидат историей; не запускать READY |
| `ARCADE-PLAYER-RESTART-CONTROL-001` назван next READY, но отсутствует в BACKLOG | NOW/PROJECT_STATUS/старый audit | Не выдумывать scope; ждать owner task |
| `BA-FOUNDATION-001_REPORT.md` отсутствует в `docs/foundation/`, лежит в корне | foundation | Не считать docs-путь доказательством; проверить корень |
| `.autonomy/**` evidence отсутствует в чистом worktree | NOW/PROJECT_STATUS/AUDIT | Помечать `LOCAL_UNTRACKED/MISSING`; не выдавать за GitHub evidence |
| «Actual map» — `BA_PRODUCT_ROADMAP_AUDIT.md` 2026-11-22 | NOW/PROJECT_STATUS | Исторический; текущая карта — guide/ACTIVE_WORK |
| BA-SDK/ENV: «отсутствуют» vs internal v1.1.0 | README/architecture vs ADR/contracts | Оригиналы отсутствуют; внутренние контракты v1.1.0 приняты Architect, не owner |
| R-011/R-014/R-015/R-016 устарели | RISK_REGISTER | SDK/ENV/message schemas/runtime/DB уже реализованы/приняты внутренне; читать как исторические, не как текущий blocker |
| Timer ACTIVE vs OFF | TASK_HISTORY/BACKLOG/AUDIT/NOW/PROJECT_STATUS | Mandate manual; фактическое состояние — команда `systemctl --user is-active`, локально |
| «Final main suite 1363» при более поздних 1366 | PROJECT_STATUS/NOW | Не использовать «final» без commit/CI; текущий base b59cc12 имел 1366/17 в историческом снимке |
| ADR-LIVE-ROOM/THROTTLE статусы «proposed/pending» | decisions | Реализация/CI уже были; статус ADR требует обновления owner/Architect |
| `OWNER_DECISIONS` A.13 vs mandate | decisions | Аннотация 2026-12-01 в начале файла + guide §3.4; execution-mode заменён, история сохранена |



Правило: при обнаружении нового противоречия добавить его сюда/в
соответствующий реестр, указать дату/commit и решение; не переписывать
историю молча.

---

## 11. Защищённые файлы: применённое и предложения

**Статус 2026-12-01:** owner authorization `ARCADE-OWNER-GATES-EXECUTION-001`
разрешила минимальные изменения ровно в трёх файлах: `CLAUDE.md`,
`.claude/README.md`, `.claude/skills/ba-development/SKILL.md`. Все три
изменения закоммичены и опубликованы в PR #2 HEAD `cdf353db`; в рабочем
дереве нет дополнительного незакоммиченного diff `CLAUDE.md`. Локальный
bash-guard по-прежнему блокирует agent git-операции с protected paths;
дальнейшие изменения требуют отдельного owner action. Остальные строки
ниже — предложения, требующие отдельного owner approval.
Не ослаблять security-инварианты и не обходить hooks.

### 11.1. Сводная таблица

| Файл/область | Проблема | Предложение | Риск/статус |
|---|---|---|---|
| `CLAUDE.md` | «Push только main»; нет manual handoff; conflict order без mandate | Manual flow + mandatory entry points | **APPLIED 2026-12-01** — committed in PR #2 `cdf353db` (authorized) |
| `.claude/README.md` | Title/autonomy section; push main; orchestrator commands | Manual environment; autonomy DISABLED; guide first | **APPLIED 2026-12-01** — committed in PR #2 `cdf353db` (authorized) |
| `.claude/skills/ba-development/SKILL.md` | «Автономный цикл», auto-next, push main | One task, branch/PR, stop after report | **APPLIED 2026-12-01** — committed in PR #2 `cdf353db` (authorized) |
| `.claude/skills/ba-plan/SKILL.md` | «В автономном main-режиме… продолжай реализацию» | При blocking/ambiguous — stop и вопрос; не выходить за task | OWNER APPROVAL |
| `.claude/skills/ba-testing/SKILL.md` | «Текущий факт (2026-11-21): 403 passed» | Пометить историческим snapshot; перемерять в задаче | OWNER APPROVAL |
| `.claude/skills/ba-create-report/create_report.py` | Stale «BA-AUTONOMY-001», «skeleton stage», autonomous QA/next-step | Task code diff; ссылка на PROJECT_STATUS; «await next task»; QA wording | Generated reports propagate errors; OWNER APPROVAL |
| `.claude/agents/autonomy-*.md` | Active files advertise autonomous loop; «ARCHIVE» только в тексте | Вариант A: перенести в `docs/archive/agent-instructions/2026-11-30/` с hash; вариант B: явный `INACTIVE — DO NOT INVOKE` | Discovery remaining; OWNER APPROVAL |
| `devcontrol/prompts/autonomous.md` | Autonomous lead, READY selection, continue after task, push main | Заменить на bounded manual prompt (одна задача, stop, no READY/main push) | Used by `claude --bg`; OWNER APPROVAL |
| `devcontrol/README.md` | Autonomous mode supported; `--enable-autonomous`, `/next`, `/continue`, enable service | Banner `DISABLED by mandate`; mark commands disabled; install owner-only | OWNER APPROVAL |
| `devcontrol/claude-settings.json` | Allow `Bash(git push origin main)`; denies only force | Удалить allow; deny `git push origin main*`/optionally all pushes; не трогать существующие denies | Security boundary; OWNER APPROVAL |
| `devcontrol/install_service.sh` | `systemctl --user enable --now ba-devcontrol.service` | Разделить install и enable; enable only explicit owner flag | OWNER APPROVAL |
| `autonomy/vps/README.md` + units | «Owner-approved 30-minute heartbeat», enable timer commands; units enable-able | Banner DISABLED; historical section; remove/owner-gate enable; header comment in units; preserve ExecStart/security | Highest doc risk after CLAUDE; OWNER APPROVAL |
| `.claude/hooks/guard_protected_paths.py`, `bash_guard.py` | Не защищают `autonomy/`, `devcontrol/`, `.claude/agents` | Additive protected prefixes; message update; сохранить fail-closed/deny/secret blocks | Defense-in-depth; OWNER APPROVAL + security review |
| `.claude/settings.json` | Hook fallback to `/home/elkinva/projects/ba` when `CLAUDE_PROJECT_DIR` unset | Fail-closed `${CLAUDE_PROJECT_DIR:?…}` or require env; keep `onFailure: block` | Portability/security gap; OWNER APPROVAL |
| Mandate texts (port/main) | Two divergent texts/locations; main protected list narrower | **RESOLVED 2026-12-01:** canonical = `docs/governance/...` (`OD-GOV-001`); working-agreement historical/superseded | Canonical decision recorded; file preserved |
| Paths in `.claude`/devcontrol | Hardcoded `/home/elkinva/projects/ba` in port | Repo-relative wording or explicit env | Wrong-checkout risk; OWNER APPROVAL |
| `README.md` (repo root) | Label «Автономный запуск» points to disabled runbook | Rename to «Autonomy status: disabled» | Low; not protected? still owner review |

### 11.2. Что нельзя ослаблять

Landlock/private namespaces/fail-closed; sandbox runner; bash/pre-tool guards;
permission allowlists; CSRF/CSP; auth/step-up; upload/ZIP isolation; audit
logging; reviewer separation; STOP/owner gates; budget/run lock; worktree
safety; candidate SHA verification; no `--dangerously-skip-permissions`;
no force/reset/history rewrite; no secrets in logs/output.

### 11.3. Две редакции mandate — resolved

Owner decision `OD-GOV-001` (2026-12-01) установил canonical:
`docs/governance/PROJECT_EXECUTION_MANDATE.md`. Редакция
`docs/working-agreement/PROJECT_EXECUTION_MANDATE.md` (commit `e078607`)
сохраняется как historical/superseded и не действует параллельно. Обе
редакции требуют manual handoff; различия структуры/provenance/protected
list сохранены в истории. Новых редакций не создавать без owner decision.

---

## 12. Матрица источников

| Источник | Роль | Дата/статус | Доверие |
|---|---|---|---|
| `technical_specification/ts_site.txt` | BA-PLAT-4.2 | ред. 12.11.2026, SHA `17d2caa0092c3db5071cadd18c22eab22662cb408ca3e216962692c0f26c7090` | Нормативный |
| `technical_specification/ts_game.txt` | BA-GAME-2.2 | SHA `40e6d4256090d312d22b42162e9e3cf118c5814c3ee4f110a0d30ca247a826db`; canonical A — в ts_site | Нормативный/исторический B |
| `docs/governance/PROJECT_EXECUTION_MANDATE.md` | owner mandate (port) | 2026-11-30, base b59cc12 | Действующий режим в этой ветке |
| `docs/working-agreement/PROJECT_EXECUTION_MANDATE.md` | owner mandate (local main tree) | 2026-11-30 | Другая редакция; требует выбора canonical |
| `docs/handoff/PROJECT_MEMORY_GUIDE.md` | карта памяти | 2026-12-01 | Навигация/протокол |
| `docs/handoff/ACTIVE_WORK.md` | PR/HEAD/CI | обновляется каждой задачей | Требует сверки с GitHub |
| `docs/handoff/CONTEXT_RECOVERY.md` | recovery | 2026-11-30+ | Операционный |
| `docs/handoff/NOW.md` | исторический snapshot | 2026-11-27, base b59cc12 | Историческое |
| `docs/status/PROJECT_STATUS.md` | история/статусы | 2026-11-27+ | Историческое, проверить SHA |
| `docs/status/BACKLOG.md` | очередь | 2026-11-21, stale | Историческое |
| `docs/status/PRODUCT_MASTER_ROADMAP.md` | roadmap | 2026-11-26 | Историческое/priorities |
| `docs/tasks/TASK_HISTORY.md` | полная история | 2026-11-27 | Историческое evidence |
| `docs/audits/AUDIT_REGISTER.md` | аудиты | до 2026-11-27 | Evidence |
| `docs/risks/RISK_REGISTER.md` | риски | до 2026-11-27 | Актуальность по ID |
| `docs/decisions/OWNER_DECISIONS.md` | решения | A/B/C/D | A — owner; B/C/D не owner |
| `docs/decisions/ADR-APPF-001.md` | internal contracts | 2026-11-22 | Внутреннее, не owner |
| `docs/decisions/ADR-LIVE-ROOM-001.md` | Live Room decision | 2026-11-26 | Internal/owner directive |
| `docs/architecture.md` | фундамент | historical | Не текущая карта |
| `docs/api.md` | фундамент | historical | Не текущий API |
| `docs/foundation/DB_SCHEMA.md`, `ERD.md`, `ba_schema.sql` | design-only | 2026-11-19 | Не as-built; схема — миграции/модели |
| `docs/runbook/add_game.md` и др. пустые runbooks | заготовки | 0 bytes | Не процедура |
| `docs/runbook/backup.md` (this base) | plain local backup | b59cc12 | S3/encryption — PR #4/local main, не здесь |
| `../ai-dev/docs/project-reference/README.md` | provenance | внешний sibling | Не в Git/port; проверить доступность |
| `docs/foundation/*_REPORT.md` | технические отчёты | по задаче | Детальное evidence |
| `docs/runbook/*` | операции | актуализировать | Операционное |
| GitHub PR/CI | опубликованное состояние | live | Окончательное для remote |
| `.autonomy/evidence/` | локальная evidence | не guaranteed | Не GitHub |

**Не использовать как текущее без проверки:** тела `architecture.md`/
`api.md`; `DB_SCHEMA.md`/`ERD.md`/`ba_schema.sql`; пустые runbooks и
release/restore/rollback scripts; `NOW`/`PROJECT_STATUS`/`BACKLOG`/
`PRODUCT_MASTER_ROADMAP`/`FIRST_WORKING_VERSION`; старые test counts;
`.autonomy` evidence; PR descriptions, отставшие от head.

---

## 13. Проверка памяти

Перед коммитом memory-изменений:

```bash
git diff --check
python3 - <<'PY'  # one-off relative-link check; not committed
...
PY
git status --short
git rev-parse HEAD
```

Проверить вручную:

- все относительные ссылки в новых документах существуют;
- SHA/PR/CI в ACTIVE_WORK совпадают с GitHub;
- нет утверждений `OWNER ACCEPTED` без ID/даты;
- нет production-ready claim без owner evidence;
- исторические снимки не переписаны;
- protected-файлы не изменены.

---

## 14. Связь с ближайшей работой

Текущая ближайшая цель владельца — завершение и запуск Breaktime Arcade.
Память должна ускорять эту цель, а не становиться отдельным бесконечным
проектом. Следующую задачу выбирает владелец/ChatGPT; агент после отчёта
останавливается.

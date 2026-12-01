# ARCADE-LEGAL-CONSENT-FOUNDATION-001 — план реализации

**Дата:** 2026-12-01  
**Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE (not Production Ready)  
**Основание:** owner task ARCADE-LEGAL-CONSENT-FOUNDATION-001; BA-PLAT-4.2
§2.10.2, §2.19, §2.21, §2.22; readiness audit P0-LEGAL-001.  
**Планирование:** `architect` (Pro, text-only) разобрал существующие модели;
факты ниже сверены по worktree. План сохраняется до реализации.

## 1. Baseline

- Worktree: `/tmp/ba-legal-consent-001`.
- Branch: `fix/ARCADE-LEGAL-CONSENT-FOUNDATION-001`.
- Base: `662e5134e0adfa189cf0b261b6521e4b0783a437`
  (`feature/ARCADE-HOME-DISCOVERY-001`).
- Baseline HEAD: `662e513`; worktree чистый.
- Пустые заготовки: `apps/content/models/legal.py`,
  `apps/content/models/consent.py`, `apps/content/services/legal.py`,
  `apps/content/templates/content/legal.html`.
- Не используются: `fix/ARCADE-PUBLISH-GATE-HARDENING-001`, PR #1–#4,
  `main`. Merge/rebase/force/reset не выполняются.

## 2. Что переиспользуется (решение архитектора)

**Переиспользуется:**

- `accounts.UserLegalAcceptance` — существующая таблица
  `accounts_legal_acceptance`; поля `terms_version`/`privacy_version`
  остаются точной записью принятых версий. Второй таблицы принятия нет.
  Схема не меняется: FK-поля не добавляются, чтобы не создавать цикл
  миграций `content ↔ accounts` и не дублировать уже записанные версии.
- `i18n.Language` — FK переводов; активные языки — единый реестр.
- `crm.AdminAuditLog` + `crm.services.audit.record_audit` — append-only
  аудит; добавляется действие публикации юридической версии.
- `crm` guards: `role_required`, `_content_write_guard` (step-up
  password+TOTP), CSRF; для публикации добавляется отдельная capability
  `LEGAL_PUBLISH`, выданная только owner. Редактор может готовить черновик,
  но не публиковать.
- `content.services.sanitize.sanitize_html` — allowlist-санитизация тела.
- `catalog.services.seo.SeoMeta`/`SeoAlternate`/`OG_LOCALES` — canonical,
  hreflang, Open Graph.
- `i18n` выбор языка (`select_language`,
  `get_active_language_codes_for_routing`) — legacy-редиректы.
- `core.sitemap` — добавление опубликованных legal URL.

**Не переиспользуется как хранилище версий:**

- `ContentPage`/`ContentPageTranslation`. У страницы один `is_published` и
  переводы обновляются на месте (`update_or_create`); нет истории версий,
  статуса версии, effective date и неизменяемости опубликованного. Для
  legal нужна отдельная версионная модель; это не дублирование acceptance.

`apps/content/models/consent.py` остаётся пустым: фактически используются
только строго необходимые first-party cookies (`ba_anon`, CSRF, язык),
внешней аналитики/рекламы нет; отдельная CookieConsent-таблица сейчас была
бы пустой заглушкой. Cookie Policy и CookieConsent откладываются до
появления non-essential processing и утверждённого владельцем текста.

## 3. Модель данных

### 3.1 `LegalDocument`

`db_table = "content_legal_document"`

- `id` UUID7 PK.
- `code` `CitextField(max_length=32, unique=True)` — `terms`, `privacy`.
- `is_active` bool, default True.
- `created_at`, `updated_at`.

Миграция-сид создаёт только две строки-идентификатора (`terms`, `privacy`),
без версий, текста и юридических данных.

### 3.2 `LegalDocumentVersion`

`db_table = "content_legal_document_version"`

- `id` UUID7 PK.
- `document` FK `LegalDocument`, `CASCADE`, related_name `versions`.
- `version` `CharField(max_length=32)` — strip, regex
  `^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$`; literal `draft`
  (case-insensitive) запрещён. Регистр сохраняется; сравнение с настройками
  точное.
- `status`: `draft` | `published` | `archived`, default `draft`,
  индексируется.
- `effective_date` `DateField(null=True, blank=True)` — только владелец,
  без выдуманного значения по умолчанию.
- `published_at` `DateTimeField(null=True, blank=True)`.
- `published_by` FK `accounts.User`, `SET_NULL`, null.
- `created_by` FK `accounts.User`, `SET_NULL`, null.
- `created_at`, `updated_at`.
- `UniqueConstraint(document, version)`.
- `UniqueConstraint(document, condition=Q(status="published"))` — в БД не
  более одной текущей опубликованной версии документа.
- `CheckConstraint`: `draft` ⇒ `published_at IS NULL`;
  `published/archived` ⇒ `published_at IS NOT NULL`.
- Индексы по `(document, status)` и `version`.

Отдельного `current_version` FK нет: текущая версия — единственная строка
со `status="published"` (частичный unique index); это исключает
рассинхронизацию двух источников истины.

### 3.3 `LegalDocumentVersionTranslation`

`db_table = "content_legal_document_version_translation"`

- `id` UUID7 PK.
- `version` FK `LegalDocumentVersion`, `CASCADE`, related_name
  `translations`.
- `language` FK `i18n.Language`, `CASCADE`.
- `title` `CharField(max_length=200)`.
- `body` `TextField` — allowlist-санитизация при сохранении; пустое тело
  не допускается к публикации.
- `created_at`, `updated_at`.
- `UniqueConstraint(version, language)`.

Отклонение от проектного `ba_schema.sql` (там `body`/`language_id` лежат в
`content_legal_document_version`) обосновано: версия имеет один статус,
один `effective_date` и одну идентичность для acceptance; переводы —
языковые строки этой версии. Все проектные поля сохранены, второй таблицы
принятия нет.

### 3.4 Неизменяемость (три уровня)

1. **Сервис:** редактирование переводов/черновика только для `draft`;
   публикация — отдельная атомарная операция.
2. **Модель:** `save()` для `published/archived` разрешает только
   системный переход `published → archived` без изменения полей версии;
   `delete()` непубликованной версии/перевода — только `draft`.
   `LegalDocumentVersionTranslation.save()` санитизирует тело и запрещает
   запись при не-`draft` версии.
3. **PostgreSQL trigger:** `ba_legal_version_immutable` запрещает
   DELETE не-`draft` версии и UPDATE `archived`; для `published` разрешает
   только `published → archived` при неизменных
   `document_id/version/effective_date/published_at/published_by/created_by`.
   `ba_legal_translation_immutable` запрещает INSERT/UPDATE/DELETE перевода,
   если родительская версия не `draft`. Оба trigger создаются в миграции с
   `reverse_sql DROP TRIGGER`.

## 4. Публичные страницы

### 4.1 Маршруты

- `apps/content/urls.py`:
  `path("legal/<slug:slug>/", views.legal_detail, name="legal")` →
  `/en/legal/terms/`, `/ru/legal/privacy/` и т.д. через `i18n_patterns`.
- `config/urls.py` вне `i18n_patterns`:
  `path("legal/<slug:slug>/", content_views.legal_legacy_redirect,
  name="legal_legacy")` для старых `/legal/terms/`, `/legal/privacy/`.
- Допустимые slug — только `terms`, `privacy`; иное — 404.

### 4.2 Legacy redirect

- `302 Found` на `/{lang}/legal/{slug}/`.
- Язык выбирается `select_language` по `Accept-Language` и активным языкам;
  при отсутствии приемлемого — `en` (обязательный активный).
- `Vary: Accept-Language`; при недоступном реестре — 503 с `Vary`.
- 301 не используется: цель зависит от языка клиента.

### 4.3 Опубликованная страница

- Ищется активный `LegalDocument` и единственная published-версия; draft и
  archived не попадают в публичный запрос.
- Перевод: запрошенный язык → `en`/первый активный → любой доступный.
  Если показан fallback, выводится badge покрытия.
- Отображаются: H1 `title`, санитизированный `body` (`|safe` только после
  allowlist-санитизации), `Version {version}`, дата вступления в силу (если
  задана), дата публикации.
- SEO: canonical `/{lang}/legal/{slug}/`, hreflang по доступным переводам
  и `x-default` (`en`), Open Graph; опубликованные страницы индексируются.
- Sitemap: опубликованные legal URL только для языков, где есть перевод;
  draft/unpublished исключены.

### 4.4 Неопубликованное состояние

- Валидный документ без published-версии (или с пустым телом): HTTP 200,
  отдельный шаблон `content/legal_unpublished.html` с явным сообщением
  «документ ещё не опубликован», без пустого текста и без draft.
- `X-Robots-Tag: noindex, nofollow`; canonical/hreflang не выводятся;
  страница не попадает в sitemap.
- 404 для обещанного legal URL не используется, чтобы не повторять
  P0-LEGAL-001; неизвестный slug — 404.

### 4.5 Ссылки

- `templates/partials/footer.html` получает ссылки Terms/Privacy через
  `{% url 'content:legal' ... %}`.
- Регистрация получает `terms_url`/`privacy_url` через `reverse` в текущем
  языке, а не сломанные `settings.LEGAL_TERMS_URL`/`LEGAL_PRIVACY_URL`.
  Настройки остаются для обратной совместимости, но view их не читает.

## 5. Registration gate

`apps/accounts/services/registration.py::register_user` (остаётся
`@transaction.atomic`):

1. Проверка `age_confirmed` — без изменений, первой.
2. Проверка обоих обязательных чекбоксов — без изменений.
3. **До любой записи** резолвятся обе published-версии:
   - документ `terms`/`privacy` активен;
   - версия имеет `status="published"`;
   - `version` точно равна `settings.TERMS_VERSION`/
     `settings.PRIVACY_VERSION` после strip;
   - настройка не пустая, не `draft` (case-insensitive);
   - есть хотя бы один непустой перевод (title+body).
   Любой отказ → `ValidationError` с безопасным сообщением; логируется
   код причины без user/IP; view уже добавляет non-field error и release
   rate-limit slot. Пользователь, профиль, история ника, email и
   `UserLegalAcceptance` не создаются.
4. Остальной поток без изменений; `UserLegalAcceptance` получает точные
   `terms_version`/`privacy_version` из резолвнутых published-версий.
   Marketing consent остаётся отдельным и опциональным.

Если настройки указывают на старую published-версию, принятие разрешено:
настройки — owner-controlled механизм раскатки. Публикация версии не
требует совпадения с настройками; CRM показывает предупреждение, а
регистрация остаётся заблокированной до изменения env.

## 6. CRM

Все изменения — `POST` + CSRF + step-up (`_content_write_guard`).

- `GET /crm/content/legal/` — список документов, текущая published-версия,
  покрытие активных языков, ожидаемая настройка и индикатор совпадения.
- `POST /crm/content/legal/<doc_id>/versions/new/` — создать draft:
  версия, optional effective date; `CONTENT_MANAGE`.
- `GET/POST /crm/content/legal/versions/<version_id>/` — редактор перевода
  (язык, title, body), предпросмотр (санитизированный, экранированный),
  покрытие языков, история версий; только draft; `CONTENT_MANAGE`.
- `POST /crm/content/legal/versions/<version_id>/publish/` — только
  `LEGAL_PUBLISH` (owner), step-up; сервис проверяет draft, version,
  непустые переводы и **полное покрытие активных языков**; архивирует
  текущую published-версию, публикует новую, пишет
  `AdminAuditLog` `content.legal_version_published` в той же транзакции.
- UI публикации скрыт для не-owner; сервер возвращает 403.
- Опубликованная версия и её переводы недоступны для изменения ни через
  один CRM POST, ни через model/service; БД trigger — последний барьер.
- История версий: статус, даты, переводы; без публичного доступа к draft.

`LEGAL_PUBLISH = "legal.publish"` добавляется в `ALL_CAPABILITIES`; owner
получает все, editor — нет. Это не новая роль и не ослабление матрицы.

Если активных языков несколько, публикация требует перевод для каждого;
это соответствует §2.21 «на всех языках». Fallback-бейдж остаётся
защитой при добавлении нового активного языка после публикации.

## 7. Consent / cookies

- Новых моделей cookie-consent нет; `consent.py` остаётся пустым.
- Фактические cookies: `ba_anon` (строго необходимая по §2.10.1), CSRF,
  язык; внешней аналитики/рекламы нет, ad slots выключены.
- Marketing consent уже отдельный (`UserProfile.marketing_consent_at`),
  default off.
- Cookie Policy и `CookieConsent` — отдельная будущая задача при появлении
  non-essential processing; без юридических текстов и без compliance-заявлений.

## 8. Миграции

1. `apps/content/migrations/0002_legal.py`
   - CreateModel `LegalDocument`, `LegalDocumentVersion`,
     `LegalDocumentVersionTranslation`;
   - constraints/indexes;
   - RunPython seed `terms`/`privacy` (только коды; reverse no-op, схема
     удаляется откатом);
   - RunSQL triggers + reverse DROP.
   - Зависимости: `content.0001`, `i18n.0001`, `accounts.0005` (FK
     `published_by`/`created_by`).
2. `apps/crm/migrations/0007_alter_adminauditlog_action.py` — добавить
   `content.legal_version_published` в choices.
3. Миграции `accounts` не добавляются: `UserLegalAcceptance` не меняется.

Проверки: `makemigrations --check --dry-run`, `showmigrations --plan`,
`migrate --plan`; trigger reverse SQL; без `--fake`.

## 9. Тесты

- `tests/integration/test_legal_models.py` — модель, constraints,
  неизменяемость model/DB trigger, переводы.
- `tests/integration/test_legal_services.py` — версия, черновик, sanitize,
  публикация, архивирование предыдущей, покрытие языков, гонка публикаций.
- `tests/integration/test_legal_views.py` — EN/RU страницы, версия/дата,
  fallback badge, unpublished 200+noindex, draft не отдаётся, legacy 302 +
  `Vary`, canonical/hreflang, XSS, неизвестный slug 404.
- `tests/integration/test_accounts_legal_gate.py` — missing doc, no
  published, draft, version mismatch, `draft` setting, empty body → 200,
  ошибка, ноль User/Profile/Acceptance; успех хранит точные версии;
  marketing optional; age check; ссылки регистрации.
- `tests/integration/test_crm_legal.py` — editor draft, owner-only publish,
  step-up, CSRF, audit, published immutability, language coverage,
  settings mismatch indicator.
- `tests/integration/test_seo_sitemap.py` — legal entries; draft excluded.
- `tests/e2e/test_accounts_e2e.py` — браузерное открытие EN/RU legal и
  регистрация при наличии test-only seed (отдельный файл не создавался;
  покрытие реализовано в существующем accounts-E2E).
- `tests/conftest.py` — фикстура `legal_versions` для существующих
  registration-тестов: `override_settings` версий, публикация документов
  на всех активных языках с явно тестовым текстом; module-level
  `usefixtures` в `test_accounts.py` и email race-модулях.
- QA: целевые тесты, полный fresh-DB pytest, ruff check/format, mypy,
  Django check, миграции, JS при изменениях, `git diff --check`, секреты,
  независимые `code-reviewer`/`security-auditor`, CI на exact SHA.

## 10. E2E / CI

- `apps/content/management/commands/seed_legal_dev.py` — test-only seed,
  отказывается работать при `draft` и вне `DEBUG`, создаёт явно тестовые
  переводы на всех активных языках и публикует версии из настроек. Команда
  доступна в runtime-образе, поэтому CI-E2E может её вызвать; production
  `DEBUG=False` блокирует запуск.
- `Makefile`: `e2e-legal-seed`; `e2e` вызывает seed перед браузерными
  тестами.
- `.github/workflows/ci.yml`: после `make env` добавляет в сгенерированный
  CI `.env` только тестовые `TERMS_VERSION`/`PRIVACY_VERSION`; `make e2e`
  сеет документы. Production `.env` не изменяется.
- `compose.e2e.yml`/`scripts/e2e_isolated.sh seed` — тестовые версии и seed
  для изолированного E2E.
- CI остаётся зелёным; если seed невозможен — явная ошибка, не обход gate.

## 11. Файлы и коммиты

**Файлы:**

- `apps/content/models/legal.py`, `models/__init__.py`
- `apps/content/services/legal.py`
- `apps/content/views.py`, `urls.py`, `templates/content/legal.html`,
  `templates/content/legal_unpublished.html`
- `apps/content/migrations/0002_legal.py`
- `apps/accounts/services/registration.py`, `apps/accounts/views.py`
- `apps/crm/models/audit.py`, `apps/crm/migrations/0007_*`,
  `apps/crm/permissions.py`, `apps/crm/views.py`, `apps/crm/forms.py`,
  `apps/crm/urls.py`, templates `apps/crm/templates/crm/content_legal*.html`
- `apps/core/sitemap.py`, `templates/partials/footer.html`
- `config/urls.py`
- tests/fixtures/conftest/tests;
  `apps/content/management/commands/seed_legal_dev.py`,
  `tests/e2e/test_accounts_e2e.py`
- `Makefile`, `.github/workflows/ci.yml`, `compose.e2e.yml`,
  `scripts/e2e_isolated.sh`
- этот план; в конце — статусные документы (NOW/PROJECT_STATUS/BACKLOG).

**Коммиты:**

1. `docs(tasks): plan legal consent foundation`
2. `feat(content): add versioned legal document models`
3. `feat(content): add legal draft, publish and public pages`
4. `feat(accounts): gate registration on published legal versions`
5. `feat(crm): add legal document workflow and publication audit`
6. `test(e2e): seed test-only legal documents for browser tests`
7. `docs: record legal consent foundation result`

## 12. Owner inputs (обязательны до production)

1. Утверждённые тексты Terms и Privacy на всех активных языках и точные
   version strings, совпадающие с `TERMS_VERSION`/`PRIVACY_VERSION`.
2. Даты вступления в силу; сведения о юридическом ревьюере и его sign-off
   (Нидерланды/ЕС) до публичного запуска.
3. Юридическое лицо/контроллер, адрес, контакт, DPO/представитель — не
   выдумываются кодом.
4. Подтверждение правила полного покрытия активных языков при публикации
   либо явного решения владельца об исключении.
5. Тексты Cookie Policy и Platform Rules; категории cookies, сроки,
   процессоры — только после появления non-essential processing.
6. Для локального E2E: `TERMS_VERSION`/`PRIVACY_VERSION` в `.env` и
   `make e2e-legal-seed`; CI использует только тестовые значения.

## 13. Риски и stop conditions

- Публикация без совпадающих env-версий оставляет регистрацию закрытой —
  это ожидаемое fail-closed поведение, а не дефект.
- Полное покрытие языков может потребовать текстов, которых у владельца
  ещё нет; публикация не выполняется, страница показывает notice.
- Триггеры PostgreSQL сложны; покрываются model/trigger tests.
- Публикация и аудит должны быть в одной транзакции; иначе не публиковать.
- Остановиться при необходимости ослабить CSRF/permissions/step-up,
  выдумать юридический текст/лицо/юрисдикцию, использовать `--fake`,
  менять `main`/PR #1–#4 или обходить gate.

## 14. Implementation result (2026-12-01)

- **Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE. Не Production Ready.**
  Branch `fix/ARCADE-LEGAL-CONSENT-FOUNDATION-001`, base
  `662e5134e0adfa189cf0b261b6521e4b0783a437`; Draft PR to the base branch,
  merge not performed.

- **Actual model:** `LegalDocument` (`content_legal_document`),
  `LegalDocumentVersion` (`content_legal_document_version`),
  `LegalDocumentVersionTranslation`
  (`content_legal_document_version_translation`); status draft/published/
  archived, partial unique one published per document, label/publication
  checks, model guards and PG triggers. No `current_version` column: the
  current version is the single published row. `UserLegalAcceptance` remains
  unchanged string-based; no second acceptance table and no accounts
  migration. This avoids a `content ↔ accounts` migration cycle and preserves
  the existing exact-version contract.
- **Publish:** document row lock, full active-language coverage, previous
  version archived in the same transaction, `LEGAL_PUBLISH` owner-only in CRM,
  `content.legal_version_published` audit in the same transaction. Translation
  writes lock the version row (`select_for_update` + trigger `FOR KEY SHARE`)
  so a publish cannot observe a half-reviewed translation. Publish rejects
  inactive documents.
- **Registration gate:** resolves both active documents, requires
  `status=published`, exact non-empty non-`draft` settings labels, matching
  version strings and at least one non-empty translation. Failure raises a
  safe `ValidationError` before any write; tests assert zero User/Profile/
  Acceptance rows. Marketing consent remains separate/optional.
- **Public:** `/<lang>/legal/terms|privacy/`; legacy `/legal/terms|privacy/`
  → 302 + `Vary: Accept-Language`; unpublished → 200 notice + noindex +
  `X-Robots-Tag`; drafts never served; canonical/hreflang/sitemap/footer;
  allowlist sanitization at write and render.
- **Not created:** `CookieConsent`, Cookie Policy/Rules textual content,
  invented legal entity/version/effective date. `apps/content/models/consent.py`
  remains empty. Owner inputs in §12 remain mandatory.

**Verification:**

- Targeted new legal modules: **120 passed, exit 0** (including concurrent
  publish race, model/trigger immutability, portal-shell footer regression).
- Full fresh-DB gate on final code `c5090a4`: **1548 collected, 1537 passed,
  11 skipped, 0 failed, exit 0**, run duration **22m 52s** (container,
  `--create-db`).
- `ruff check` and `ruff format --check`: pass (537 files); `mypy
  --no-incremental`: pass (417 files); `manage.py check`: no issues;
  `makemigrations --check --dry-run`: no changes; `migrate --plan`: no
  planned operations; JS `check:js`/`test:js`: 47 passed.
- Independent reviews after remediation: `code-reviewer` **accept**;
  `security-auditor` **accept**. Residual/pre-existing (not fixed in this
  package): `/crm/step-up/` has no dedicated throttle; unsalted IP hashes in
  existing account/audit code; direct DB INSERT of a published version is
  privileged-only (not reachable through CRM/admin); no translation-vs-publish
  interleaving regression (fix verified by inspect, publish-vs-publish race
  tested); browser legal E2E is placed in `tests/e2e/test_accounts_e2e.py`
  rather than a separate file.
- Browser E2E on an isolated `ba-e2e` stack built from this worktree:
  **BROWSER_E2E_OK** — `/en/legal/terms/`, `/ru/legal/terms/`, footer/registration
  links, and a real browser registration through the gate. The stack used
  `apps/content/management/commands/seed_legal_dev.py` with explicit test-only
  labels; no production legal text.
- **Draft PR/CI blocker:** `gh` and a GitHub token are not available in this
  environment, so the branch was pushed but the Draft PR could not be created
  and GitHub Actions could not be triggered. CI-equivalent local checks above
  are complete; the owner must open the Draft PR from the compare URL in the
  final report before CI can run on this SHA.

**Plan deviations:** actual content migration depends on `i18n.0021` and the
swappable auth dependency (not `accounts.0005`); E2E legal checks live in
`test_accounts_e2e.py`; no separate `test_legal_e2e.py`. These do not change
the acceptance contract.

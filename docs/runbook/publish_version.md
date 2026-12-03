# Runbook — публикация и откат версии игры

Нормативная опора: BA-PLAT-4.2 §2.11.4, §2.14.1, §2.14.4–§2.14.9;
BA-GAME-2.2. Реализация Part A:
`ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001` (2026-12-03).

## 1. Что изменилось

Импорт ZIP больше не пишет package-поля в публичную карточку. Для
published/hidden/archived игры и для новой игры создаётся:

- immutable `GameVersion` (semver, package_hash, runtime_hash, manifest,
  validation/e2e/injection reports);
- version-scoped snapshot: `GameVersionCatalog`, `GameVersionTranslation`,
  `GameVersionGenre`, `GameVersionTag`, `GameVersionAsset`;
- один открытый `GameVersionCandidate` на игру; assets и runtime кандидата
  лежат вне публичных корней;
- публичная проекция (`Game`, `GameTranslation`, `GameAsset`, связи
  жанров/тегов, рейтинги, рекорды, slug history) не меняется до публикации.

`Game.current_version` — единственный авторитетный указатель. `GameVersion`
не имеет `is_current`. `technical_id` и `host_label` неизменяемы после первой
публикации.

## 2. Импорт кандидата

1. CRM → «Добавить игру» / карточка игры → ZIP.
2. Импорт выполняет intake, безопасную распаковку, manifest/asset/security
   validation, SDK injection, runtime hash, static autotest и (если включён)
   browser autotest.
3. Для published/hidden/archived игры и новой игры runtime сохраняется в
   `ZIP_CANDIDATE_RUNTIME_ROOT`, assets — в `ZIP_CANDIDATE_ASSET_ROOT`.
   Публичный `ZIP_PUBLIC_RUNTIME_ROOT` не получает candidate hash.
4. Wizard шаги: анализ → карточка/конфликты → проверка → публикация.
5. Конфликты overrides показываются на шаге карточки. Решение `keep`
   оставляет CRM-значение, `accept_package` применяет значение пакета при
   публикации. Каждое решение аудируется.
6. Preview кандидата обслуживается с cookie-free origin
   `preview.<GAMES_DOMAIN>` (nginx game-domain proxy); Django отклоняет
   запросы с других Host. Runtime отдаётся только по короткоживущему ticket
   или staff-capability с `Cache-Control: private, no-store`,
   `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer` и CSP
   `frame-ancestors <PORTAL_ORIGIN>`. Portal cookies на preview origin не
   отправляются.

## 3. Обязательные gates публикации

Публикация выполняется только существующим `publish_version()` и требует:

- validation без blocker-ошибок;
- пройденный autotest; при `PUBLISH_REQUIRE_BROWSER_AUTOTEST=true` —
  `playwright=true` в immutable e2e report;
- обязательную ручную проверку первой версии (audit evidence);
- explicit epoch decision при изменении `score.direction` или
  `score.schemaVersion`;
- candidate status `ready_for_review`, отсутствие unresolved conflicts и
  совпадение `effective_catalog_hash` с живыми overrides;
- корректный expected-state token (current version + epoch + target).

`force=True` обходит только validation/autotest внутри сервиса; он **не**
обходит manual review, epoch, candidate status, conflict или hash gates.
CRM-формы не передают `force`.

## 4. Публикация

Публикация атомарно:

1. блокирует `Game` и `GameVersion`;
2. перепроверяет gates на актуальных строках;
3. копирует private candidate runtime в публичный runtime root;
4. materializes active projection из snapshot с учётом live overrides и
   conflict decisions;
5. переключает `current_version` и `published_at`;
6. сохраняет append-only audit и помечает candidate `published`.

Для hidden/archived статус сохраняется. Публичный reveal — отдельное явное
действие владельца: кнопка/форма с `publish_publicly=1`, permissions, CSRF,
step-up и audit. Без него скрытая/архивная игра остаётся непубличной.

## 5. Откат

`rollback_version()` разрешён только для version, уже присутствующей в
публикационной истории, для published/hidden/archived игры. Target snapshot
materializes с **текущими** game-level override flags; исторические conflict
decisions не воспроизводятся. Legacy target (`legacy_snapshot=true`)
fail-closed с `V_LEGACY_SNAPSHOT_INCOMPLETE`. Runtime отката должен уже
существовать в публичном store; откат не является обходом validation/autotest.

## 6. Legacy backfill

Миграция `catalog.0014_backfill_version_snapshots`:

- full snapshot создаётся для current version игры; если у draft/review игры
  current version ещё нет, full snapshot получает самая новая версия (последний
  активный импорт); остальные версии — `legacy_snapshot=true`;
- active catalog, current_version, рейтинги, рекорды, результаты, slug history
  и publication audit не меняются;
- повторный запуск идемпотентен; reverse не удаляет active data.

Legacy version нельзя опубликовать/откатить как full snapshot; причина
показывается владельцу.

## 7. Retention и очистка

`GameImportDraft` сохраняет 7-дневное окно. Кандидат и его private artifacts
не входят в cleanup опубликованных версий. Cleanup не удаляет published
versions, public runtime, immutable ZIP и append-only publication audit.
Автоматическое удаление candidate/terminal записей в этом пакете не
добавлено; retention-политика кандидатов — отдельное решение.

## 8. Deployment contract for private preview

- `CANDIDATE_PREVIEW_HOST` must resolve to the game-domain nginx server
  (default `preview.<GAMES_DOMAIN>`) and use the same certificate/wildcard as
  game hosts.
- `BA_GAMES_FRAME_SRC` (default `https://*.<GAMES_DOMAIN>:8443`) must include
  the preview origin and its actual port; portal CSP `frame-src` must allow it.
- The game-domain nginx block must proxy both `/candidate-runtime/` and
  `/draft-runtime/` to Django; the portal block must not expose them (Django
  rejects non-preview hosts).
- Portal session/CSRF cookies stay host-only; do not set a shared cookie
  domain for the portal or preview origin.
- Candidate runtime tokens are carried in the URL path so relative runtime
  assets inherit the capability without a third-party cookie; keep
  `Referrer-Policy: no-referrer` and the runtime CSP from the views/nginx.

## 9. Ограничения Part A

Не реализованы: `GameScheduledPublication`, Celery Beat scheduled publish,
claim/lease/reaper/retry, schedule cancel UI, автоматическое использование
`Game.publish_at`, новые production overlays, AI HQ и несвязанная аналитика.
`Game.publish_at` остаётся legacy/deprecated; старые значения не мигрируют в
расписания. Публикация и откат по-прежнему выполняются только явным
действием авторизованного владельца/CRM.

## 10. Проверки

Целевые тесты:

```bash
pytest tests/integration/test_draft_isolation.py tests/integration/test_pipeline.py \
  tests/integration/test_crm_wizard.py -q
```

Полный fresh-DB gate, Ruff, форматирование, mypy, `makemigrations --check`,
Django check и GitHub CI выполняются по общему процессу `CLAUDE.md`.
Результаты конкретного пакета фиксируются в
`docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001_REPORT.md`.

# Runbook — публикация и откат версии игры

Нормативная опора: BA-PLAT-4.2 §2.11.4, §2.14.1, §2.14.4–§2.14.9;
BA-GAME-2.2. Реализация Part A:
`ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-001` (2026-12-03).

<a id="first-import"></a>

## Первый импорт в пустой каталог

1. В манифесте ZIP сверьте идентификатор, версию, жанры и список языков.
   Проверьте права на материалы и сохраните SHA-256 исходного архива.
2. В CRM откройте `/crm/genres/`. Создайте недостающие жанры с кодами
   из манифеста и добавьте переводы названий. Не меняйте уже используемые
   коды. При ошибке `V_GENRE_UNKNOWN` устраните расхождение и повторите импорт
   исходного ZIP. Сверьте активные языки портала с языками пакета.

   | Проверенный пакет | Код основного жанра | Языки |
   |---|---|---|
   | Neon Snake 1.0.2 | `arcade` | en, de, nl, ru, fr, es |
   | Who’s Undercover? 1.0.1 | `casual` | en, ru |
   | Who’s Undercover? Live 1.0.2 | `casual` | en, ru |

3. До загрузки проверьте готовность обработчика ZIP и сервиса
   `browser-autotest`. Для публичного выпуска нужны включённые
   `BROWSER_AUTOTEST_ENABLED` и `PUBLISH_REQUIRE_BROWSER_AUTOTEST`.
   Браузер должен открывать портал и игровой хост с проверкой TLS.
   В тестовой среде используйте отдельное хранилище доверия для тестового
   сертификата. Не переносите тестовые ключи или отчёты в рабочее окружение.
4. Загрузите ZIP через мастер CRM. Сверьте хеш архива, версию SDK и
   `runtime_hash` с отчётом браузера. Проверьте загрузку портала, обмен
   сообщениями с SDK и отсутствие ошибок страницы. При устаревшем отчёте
   или несовпадении хеша остановите выпуск и повторите проверку.
5. Перед первой публикацией проведите ручную проверку в CRM. После разрешения
   на выпуск проверьте игру в гостевом браузере. Для отложенного обновления
   следуйте [инструкции по расписанию](BA-GAME-SCHEDULE-001.md).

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

`effective_catalog_hash` — канонический SHA-256 (sorted JSON, `ensure_ascii`,
double quotes) по полному набору snapshot-сущностей и их live-эффектам:

- catalog и все translations версии;
- `GameVersionGenre`, `GameVersionTag`, `GameVersionAsset` (метаданные,
  порядок, alt/dimensions, bytes, declared SHA-256, имя файла);
- effective tags/assets с учётом live override flags и conflict decisions;
- live значения опубликованной карточки, входящие в materialization;
- active additional genres и непустые translation override flags;
- отсортированные conflict decisions.

Snapshot без hash или с несовпавшим hash fail-closed: публикация/откат
возвращают `V_SNAPSHOT_HASH_MISSING` / `V_CANDIDATE_OVERRIDE_CHANGED`, ничего
не материализуя. Перед materialization сервис в одной транзакции блокирует
`Game`, `GameVersion` и candidate (`SELECT ... FOR UPDATE`) и пересчитывает
hash на этих строках. Строки snapshot защищены DB-триггером от `UPDATE`
(INSERT/DELETE возможны только доверенным кодом импорта; это остаточный
риск R-090), поэтому hash не меняется между проверкой и записью. Файлы
assets перепроверяются по сохранённому SHA непосредственно перед копированием.

Перед копированием assets и перед materialization сервис проверяет фактические
байты каждого asset: файл существует, размер совпадает, SHA-256 совпадает с
сохранённым в snapshot. Несовпадение — `V_ASSET_HASH_MISMATCH`, публикация
останавливается; отсутствующий или невалидный SHA — fail-closed.

`force=True` обходит только validation/autotest внутри сервиса; он **не**
обходит manual review, epoch, candidate status, conflict, hash или asset gates.
CRM-формы не передают `force`.

## 4. Публикация

Публикация атомарно:

1. блокирует `Game` и `GameVersion`;
2. перепроверяет gates на актуальных строках, включая hash и asset bytes;
3. копирует private candidate runtime в публичный runtime root;
4. materializes active projection из snapshot с учётом live overrides и
   conflict decisions;
5. переключает `current_version` и `published_at`;
6. сохраняет append-only audit и помечает candidate `published`.

Candidate runtime копируется до commit, но публично недоступен: game-domain
nginx для `/v/<hash>/...` выполняет `auth_request /_runtime_gate`, а Django
разрешает запрос только если hash равен `Game.current_version.runtime_hash`
игра опубликована. Поэтому candidate hash отдаёт 403 до успешного commit,
старый current runtime продолжает работать; после commit новый hash
становится 200. Очистка файлов не является механизмом изоляции: старый
runtime остаётся на диске для отката, а `cleanup_orphan_runtimes` защищает
current, published candidates и версии из publication/rollback audit.

Для hidden/archived статус сохраняется. Публичный reveal — отдельное явное
действие владельца: кнопка/форма с `publish_publicly=1`, permissions, CSRF,
step-up и audit. Без него скрытая/архивная игра остаётся непубличной.

## 5. Откат

`rollback_version()` разрешён только для version, уже присутствующей в
публикационной истории, для published/hidden/archived игры. Target snapshot
materializes с **текущими** game-level override flags; исторические conflict
decisions не воспроизводятся. Legacy target (`legacy_snapshot=true`)
fail-closed с `V_LEGACY_SNAPSHOT_INCOMPLETE`. Перед materialization откат так
же требует непустой `catalog_hash`, проверяет asset bytes по сохранённому SHA
и пересчитывает effective hash под row lock. Runtime отката должен уже
существовать в публичном store; откат не является обходом
validation/autotest.

Откат восстанавливает и активные жанры: `GameGenre` пересоздаются ровно из
`GameVersionGenre` target snapshot, включая обязательный основной жанр и
additional genres. Это же делает публикация. Изменения `GameVersionGenre`
запрещены на уровне БД после создания строки.

## 5.1. Жанры и источник данных

- Основной жанр карточки — `Game.primary_genre`; additional genres — связи
  `GameGenre`.
- Snapshot creation копирует active `GameGenre` в `GameVersionGenre`; сама
  карточка до публикации не меняется.
- Источник жанров в ZIP-пакете — manifest (`genres`); CRM может изменить
  выбор в wizard, решение фиксируется в candidate/overrides и попадает в
  snapshot. Package-жанры не перезаписывают CRM-выбор молча.
- Публикация и откат материализуют active `GameGenre` из snapshot; каталог и
  фильтры читают active links, поэтому жанры появляются/исчезают только после
  commit.
- Тесты: создание, обновление, публикация, откат и catalog filter для
  additional genres — `tests/integration/test_draft_isolation.py`.

## 5.2. Неизменяемость snapshot на уровне БД

PostgreSQL-триггер `catalog_reject_snapshot_update()` стоит на всех пяти
snapshot-таблицах (`GameVersionCatalog`, `GameVersionTranslation`,
`GameVersionGenre`, `GameVersionTag`, `GameVersionAsset`) и отклоняет любой
`UPDATE`, включая `QuerySet.update()` и bulk-операции. Единственное
разрешённое изменение — заполнение пустого `catalog_hash` при условии, что все
остальные колонки не изменились (миграционный backfill). Immutable поля
защищены и сервисом, и БД; unique constraint не считается защитой
immutability.

Миграции: `catalog.0015` (backfill asset SHA/bytes и genres),
`catalog.0016` + `0017` (trigger; 0017 исправляет JSONB-обращение к
`catalog_hash`, т.к. 0016 уже была применена на dev), `crm.0010` (audit
action `game.candidate_cleaned`).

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

`GameImportDraft` сохраняет 7-дневное окно. Published versions, их snapshot,
assets, public runtime, original ZIP и append-only publication audit не
удаляются cleanup'ом никогда.

Candidates: владелец утвердил ровно 7 дней с момента terminal-перехода
(`OWNER_DECISIONS.md`, A.17). Срок является policy-константой, а не env-настройкой:
отсутствующее, нулевое, некорректное, меньшее или большее значение настройки
игнорируется, поэтому env override не может сократить, отключить или продлить
срок без нового решения владельца. Purge удаляет только terminal
`cancelled/expired/failed` candidates, у которых `terminal_at` старше 7 дней;
`expires_at` и `updated_at` retention clock не являются. Удаление идёт под row
lock, идемпотентно, пропускает current/published/audited versions, пишет audit
`game.candidate_cleaned` и удаляет private runtime/assets только после
commit. Concurrency-safe: повторный запуск ничего не удаляет.

`cleanup_orphan_runtimes` не считает любую строку `GameVersion` признаком
публикации: защищены только current versions, published candidates и версии
из audit публикации/отката. Поэтому candidate runtime, скопированный до
неудачного commit, будет удалён по TTL, а runtime отката — нет.

Storage quota учитывает public и candidate roots (runtime и assets), включая
случай, когда candidate roots вложены в общий pipeline storage; вложенные
корни не считаются дважды.

## 8. Deployment contract for private preview and runtime gate

- `CANDIDATE_PREVIEW_HOST` must resolve to the game-domain nginx server
  (default `preview.<GAMES_DOMAIN>`) and use the same certificate/wildcard as
  game hosts.
- `BA_GAMES_FRAME_SRC` (default `https://*.<GAMES_DOMAIN>:8443`) must include
  the preview origin and its actual port; portal CSP `frame-src` must allow it.
- The game-domain nginx block must proxy both `/candidate-runtime/` and
  `/draft-runtime/` to Django; the portal block must not expose them (Django
  rejects non-preview hosts).
- The game-domain `/v/<hash>/` location must call `auth_request
  /_runtime_gate`; `/_runtime_gate` is `internal`, proxies to
  `http://django/internal/runtime-gate`, sends `X-Internal-Runtime-Gate`,
  `X-Original-Host`, `X-Original-URI` (raw `$request_uri`), request ID and
  logs nothing. Django rejects any dot-segment, encoded separator or
  backslash in the raw path before matching, so nginx URI normalization
  cannot serve a different hash than the one the gate approved; it then
  requires the exact current published runtime hash. Without this location
  the deployment fails closed for runtime serving (403) but is unsupported;
  production template must add it in its own change.
- Portal nginx blocks return 404 for `^~ /internal/`, `^~ /candidate-runtime/`
  and `^~ /draft-runtime/`; the candidate/draft 404 locations also use
  `ba_runtime`, so capability tokens never enter portal access logs.
  nginx `error_log` can still include the request line on an upstream error;
  this cannot be redacted by `log_format`. Keep capabilities short-lived and
  treat nginx error-log access as trusted; this is residual R-089.
- Candidate/draft locations use `log_format ba_runtime` with
  `"uri":"[redacted]"`; Gunicorn access log uses a JSON format with
  `"uri":"[redacted]"`; Django logging applies `redact_capability` to the
  console handler. Request ID is preserved. Capability tokens never appear in
  access logs or Django request warnings.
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
  tests/integration/test_crm_wizard.py tests/integration/test_runtime_gate.py \
  tests/integration/test_candidate_retention.py \
  tests/integration/test_runtime_orphan_cleanup.py \
  tests/integration/test_retention_cleanup.py tests/unit/test_log_redaction.py -q
```

Полный fresh-DB gate, Ruff, форматирование, mypy, `makemigrations --check`,
Django check и GitHub CI выполняются по общему процессу `CLAUDE.md`.
Результаты конкретного пакета фиксируются в
`docs/foundation/ARCADE-PUBLISHED-GAME-DRAFT-ISOLATION-REVIEW-FIX-001_REPORT.md`
(и предыдущего пакета — в `...-DRAFT-ISOLATION-001_REPORT.md`).

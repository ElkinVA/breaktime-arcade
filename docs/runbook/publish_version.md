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

## 8. Проверка игр до публикации

В staging и production внешний nginx закрывает `/candidate-runtime/` и
`/draft-runtime/` на портале и на домене игр. Ссылки для внутреннего Chromium
не открываются во внешнем браузере администратора. Не снимайте Basic Auth
и не добавляйте публичный прокси для предварительного просмотра.

Chromium обращается к порталу и `CANDIDATE_PREVIEW_HOST` через
`autotest-gateway:9443` в изолированной сети Docker. Адрес в браузере
и имя узла TLS сохраняются. Шлюз принимает GET для `/en/`, статики портала
и подписанных файлов игры. Он отбрасывает заголовки авторизации и cookies.
Для относительных файлов подпись передаётся в пути. Не записывайте такие
URL в журналы и отчёты. Сохраняйте `Referrer-Policy: no-referrer` и CSP.
Укажите в `BA_GAMES_FRAME_SRC` домен игр с поддоменами и нужным портом.

В production шлюз запускается вместе с приложением. Используйте доверенные
сертификаты портала и игр, включая имя preview. В staging для включения
проверки добавьте в `.env.staging` следующие настройки.

```dotenv
COMPOSE_PROFILES=browser-autotest
BROWSER_AUTOTEST_ENABLED=True
PUBLISH_REQUIRE_BROWSER_AUTOTEST=True
BROWSER_AUTOTEST_TIMEOUT_SECONDS=45
```

Если используется локальный сертификат staging, запишите результат команды
в `BROWSER_AUTOTEST_CERT_SPKI` в том же файле. Подставьте имя своего стенда.

```bash
openssl x509 -in certs/staging.test.pem -pubkey -noout |
  openssl pkey -pubin -outform der | openssl dgst -sha256 -binary | base64 -w0
```

При замене ключа обновите значение. После замены сертификата пересоздайте
шлюз и Chromium, проверьте их состояние и повторите импорт. Для проверки
на временной базе с локальным образом `ba/app:ci` выполните
`bash tests/e2e/private_import.sh` из корня проекта. Нужны Docker Compose,
Python 3, OpenSSL, htpasswd, envsubst и uv.

Для публичных файлов `/v/<hash>/` сохраняйте `auth_request /_runtime_gate`.
Django сверяет исходный путь, хост и хеш текущей опубликованной версии.
Проверка черновика не открывает к нему публичный доступ.

## 9. Публикация по расписанию

Используйте задание `GameScheduledPublication` и запущенный Celery Beat.
Старое поле `Game.publish_at` не создаёт задание автоматически.
Перед выпуском проверьте актуальность отчёта для выбранной версии.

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

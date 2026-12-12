# ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001 — draft isolation и scheduled publish

**ID:** ARCADE-PUBLISHED-GAME-LIFECYCLE-DESIGN-001
**Дата:** 2026-12-03
**Статус:** **PROPOSED — AWAITING OWNER DECISIONS; NOT IMPLEMENTED.**
**База:** `fix/ARCADE-PUBLISH-GATE-HARDENING-001`, exact SHA
`e8c88ddcff66d3d8cb9e6b382ff56d65beb216d4`.
**Тип задачи:** docs-only design. Runtime-код, модели, миграции, Celery
schedule, CRM views, importer, publishing и production configuration в этой
задаче не изменяются.
**Приоритет источников:** BA-PLAT-4.2 (особенно §2.11.4, §2.14.1–§2.14.9,
§2.15, §2.22) > фактический код на base SHA > этот документ. Документ не
является реализацией, не ослабляет publish gates и не заменяет owner
acceptance.

## 0. Executive summary

Два P0-блокера имеют общую причину: текущая карточка `Game` одновременно
является и публичной проекцией, и местом подготовки импорта. Поэтому импорт
новой версии вынужден менять публичные поля до публикации; единственный
безопасный stopgap — `V_PUBLISHED_UPDATE_BLOCKED`.

Рекомендуемая архитектура:

1. **Version-scoped immutable candidate snapshot.** Каждая новая версия
   получает собственную нормализованную каталоговую проекцию
   (`GameVersionCatalog`, переводы, жанры, теги, приватные ассеты) и приватную
   staging-копию runtime. Импорт пишет только candidate snapshot и никогда не
   мутирует публичную карточку.
2. **Materialized active projection.** Существующие публичные таблицы
   `Game`/`GameTranslation`/`GameAsset`/`GameGenre`/`GameTag` остаются
   активной проекцией. `Game.current_version` остаётся единственным
   authoritative pointer. Публикация и rollback в одной транзакции
   материализуют активную проекцию из snapshot целевой версии.
3. **GameScheduledPublication.** Отдельная запись фиксирует игру, immutable
   target version, UTC-время, ожидаемое состояние игры/эпохи, epoch decision и
   idempotency key. Celery Beat забирает due-записи через row lock; публикация
   вызывает существующий `publish_version()`, а не параллельный путь.
4. **Owner decisions.** Все спорные продуктовые правила (hidden/archived,
   override rollback, stale schedule, cancel cutoff, timezone, retention)
   вынесены в §8 и не считаются утверждёнными.

Почему materialized projection, а не прямое чтение version-scoped таблиц из
всех public views: текущие поиск/SEO/уникальные slug-ограничения/шаблоны/
рейтинги и API построены вокруг активных `GameTranslation`/`GameAsset`.
Прямая замена всех читателей была бы широкой и рискованной; snapshot +
атомарная материализация сохраняет существующий публичный контракт, а
candidate физически изолирован. Прямой version-scoped read-path остаётся
альтернативой (A1, вариант B), но не рекомендуется для первого внедрения.

## 1. Текущее состояние на точном base SHA

Проверено по коду, не по историческим handoff-записям.

| Компонент | Фактическое состояние | Следствие |
|---|---|---|
| `apps/catalog/models/game.py` | `Game` хранит публичные импортируемые поля (жанр, теги, platform/score/leaderboard-настройки, credits), identity, status, `current_version`, `publish_at`; `overridden_fields` — JSON-флаг | Публичная проекция и staging совмещены |
| `apps/catalog/models/version.py` | `GameVersion` immutable: semver, package/runtime hashes, manifest, entry, languages, reports, review fields; unique `(game, semver)` | Может быть носителем технической версии, но не текущих каталоговых полей |
| `apps/catalog/models/translation.py` | `GameTranslation` привязан к `Game`, не к версии; slug уникален в рамках языка | Новая версия не может иметь собственные переводы без изменения публичной карточки |
| `apps/catalog/models/asset.py` | `GameAsset.version` nullable; публичные запросы ищут ассеты по `game` и не фильтруют неактивную версию | Candidate-ассеты в этой таблице могли бы утечь |
| `apps/catalog/models/relations.py` | `GameGenre`/`GameTag` привязаны к `Game`; primary genre — поле `Game` | Жанры/теги не версионируются |
| `apps/pipeline/models/draft.py` | `GameImportDraft` — 7-дневный wizard-черновик; статусы uploaded/validated/rejected/imported/published; хранит reports/decisions | Не является долговременным candidate-хранилищем |
| `apps/pipeline/services/retention.py` | Draft и связанные jobs удаляются через 7 дней | Candidate metadata нельзя оставлять только в draft |
| `apps/pipeline/services/importer.py` | `_persist()` под row lock обновляет `Game`, переводы, теги, ассеты, затем создаёт `GameVersion`; для `published/hidden/archived` бросает `PublishedUpdateBlocked`; runtime сохраняется в публичный runtime root до публикации | Импорт опубликованной игры запрещён stopgap-ом; candidate runtime/ассеты не изолированы |
| `apps/pipeline/services/publishing.py` | `publish_version()` — атомарный lock Game/version, mandatory review первой версии, validation/autotest/epoch, `ExpectedPublishState`, idempotent `ALREADY_CURRENT`; `force` не обходит review/epoch. `schedule_publish()` только пишет `Game.publish_at` и проверяет gates в момент вызова | Publication path пригоден для переиспользования; scheduled-модели и Beat-задачи нет |
| `apps/pipeline/services/rollback.py` | Rollback проверяет prior publication audit, validation/autotest, epoch; переключает только `current_version` и score/epoch | При version-scoped metadata rollback обязан материализовать и каталог target-версии |
| `apps/pipeline/tasks.py` | Есть cleanup/extraction задачи; scheduled publish задачи нет | Beat не публикует |
| `config/settings/base.py` | `CELERY_BEAT_SCHEDULE` содержит 15 задач, но не publish; `PUBLISH_REQUIRE_BROWSER_AUTOTEST` в prod=True | Нужна новая Beat-запись и настройки, но не в этой docs-only задаче |
| `apps/crm/views.py` / templates | Wizard step 5 умеет только «Опубликовать сейчас»; version actions — publish/rollback; schedule UI отсутствует | Нужен отдельный CRM-поток, не придуманный как уже существующий |
| `apps/crm/models/audit.py` | Append-only `AdminAuditLog`; нет actions для candidate/schedule | Новые audit actions потребуют миграции в будущей реализации |
| `apps/catalog/api/*` | serializers/views/urls — пустые файлы | Публичный API сегодня не является отдельным читателем; будущий API обязан читать активную проекцию |
| `docs/runbook/publish_version.md` | 0 байт | Runbook для будущей реализации отсутствует |
| BA-PLAT §2.14.1–§2.14.9 | `GameImportDraft → GameVersion → Game.current_version`; immutable versions; повторный импорт сохраняет рекорды/оценки/SEO/слаги; публикация вручную или по `publish_at`, отмена до публикации; rollback — переключение `current_version` | Дизайн обязан сохранить эти инварианты |

Текущий `V_PUBLISHED_UPDATE_BLOCKED` — **временный stopgap**, а не целевая
модель. Он уже действует и должен сохраняться до отдельного owner acceptance
draft isolation.

## 2. Часть A — draft isolation

### A1. Где хранить candidate metadata

Рассмотрены три варианта.

| Вариант | Плюсы | Минусы | Вердикт |
|---|---|---|---|
| **A. JSON snapshot в `GameVersion`** | Мало таблиц; immutable; публикация — переключение pointer | Теряются FK/уникальность/индексы; FTS/search и SEO-slug constraints; трудно валидировать и запрашивать; assets/relations всё равно нужны отдельно | Не рекомендуется как основной |
| **B. Прямые version-scoped таблицы, public views читают `current_version`** | Строгая изоляция; один источник; нет копирования при публикации | Нужно переписать все public queries, FTS, slug uniqueness, шаблоны, SEO, CRM list/detail; высокий риск регрессии; slug unique в рамках языка становится частичным индексом по active version | Возможная долгосрочная альтернатива, не первый шаг |
| **C. Immutable version snapshot + materialized active projection** | Candidate полностью изолирован; существующие public views/уникальные constraints сохраняются; rollback восстанавливает snapshot; можно мигрировать постепенно | Дублирование данных; публикация/rollback копируют строки; файловые операции требуют cleanup; нужен consistency check | **Рекомендуется** |

**Рекомендация:** вариант C. Snapshot — нормализованные version-scoped
таблицы, а не JSON. Публичная проекция остаётся materialized:

- `Game.current_version` — authoritative pointer; `GameVersion.is_current`
  не добавляется (нормативный §2.14.1);
- активные `Game`, `GameTranslation`, `GameAsset`, `GameGenre`, `GameTag`
  всегда соответствуют `current_version`;
- candidate snapshot никогда не читается публичными views;
- при публикации/rollback активная проекция материализуется из snapshot
  целевой версии в одной транзакции.

#### Предлагаемая минимальная схема snapshot

Имена таблиц — предложение; окончательные имена фиксируются в implementation
task после review.

**`GameVersionCatalog` (1:1 `GameVersion`)**

Snapshot rows below store **package-derived** values. CRM-owned values,
override flags, conflict decisions and `GameLocaleOverride` are not copied
into snapshot; they are applied by the diff/effective-catalog step.

| Поле | Назначение / почему нужно |
|---|---|
| `version` OneToOne PK | immutable snapshot конкретной версии |
| `primary_genre` FK `Genre` PROTECT | основной жанр — импортируемое поле; candidate не меняет `Game.primary_genre` |
| `mobile_support`, `orientation`, `estimated_play_minutes` | manifest-derived характеристики карточки |
| `min_session_seconds`, `max_session_seconds`, `pause_on_blur` | manifest limits, используемые gameplay |
| `default_language`, `accent_color` | manifest-derived отображение |
| `capabilities`, `verification_profile` | manifest-derived JSON; нужны для runtime/UI |
| `leaderboard_enabled` | импортируемое поле; фактическая доступность рекордов |
| `score_type`, `score_unit`, `score_direction`, `score_min_value`, `score_max_value`, `score_schema_version` | score rules; смена direction/schemaVersion требует epoch decision |
| `credits` | импортируемые credits; не CRM-only trust-поля |
| `catalog_hash` | канонический SHA-256 snapshot для audit/drift |
| `legacy_snapshot` | true только для миграционно заполненного snapshot без полной истории |
| `created_at` | audit |

CRM-only поля (`rating_min_playtime_seconds`, `verifier_slug`,
`trust_level_max`, `leaderboard_only_verified`, `leaderboard_epoch`, `status`,
`publish_at`, `published_at`) **не входят** в snapshot: импорт их не меняет,
они остаются на `Game` и переживают новую версию.

`Game.overridden_fields` и `GameTranslation.overridden_fields` также остаются
**game-level CRM state**, а не version snapshot. §2.14.4.6–2.14.4.7 требует,
чтобы флаг переживал импорт и мог быть снят владельцем; version-scoped flags
могли бы воскреснуть при rollback или потерять снятие. Snapshot хранит
package values; materialization применяет их только к полям без активного
флага, а diff/conflict decision использует текущие flags под lock. Если owner
снимает/ставит флаг во время candidate window, effective result пересчитывается;
`effective_catalog_hash`/override fingerprint защищает scheduled publication.

`GameLocaleOverride` (`apps/i18n/models/game_override.py`) также остаётся
**game-level CRM-owned** оверлеем, не частью version snapshot: он не
импортируется из ZIP, приоритетнее пакета и формирует effective languages.
Candidate preview использует текущие активные overrides; при публикации
snapshot translations + активные overrides дают effective dictionary.
Изменение/снятие override во время подготовки candidate должно фиксироваться
в diff/preview, а не молча менять candidate snapshot. Owner policy о том,
применяются ли overrides, добавленные после создания candidate, к публикации
или к следующей версии, вынесен в §8.

**`GameVersionTranslation`**

`version`, `language`, `name`, `slug`, `short_description`, `description`,
`instructions`, `controls`, `seo_title`, `seo_description`, `created_at`;
unique `(version, language)`. `overridden_fields` остаются на активном
`GameTranslation` (game-level CRM state) и не копируются в snapshot.
`search_vector` в snapshot не обязателен: активная проекция пересчитывает его
при материализации. Snapshot slug uniqueness не является публичным
ограничением; collision проверяется preflight-ом против активных строк.
Package не содержит slug: candidate slug для существующего языка берётся из
активного перевода, для нового языка/новой игры — из `Game.slug`/host label;
смена slug — только CRM/override действие, а не импорт.

**`GameVersionGenre`**

`version`, `genre`; unique `(version, genre)`. Primary genre хранится в
`GameVersionCatalog`, дополнительные — здесь. Это повторяет текущую модель
`Game.primary_genre` + `GameGenre`.

**`GameVersionTag`**

`version`, `tag`; unique `(version, tag)`.

**`GameVersionAsset`**

`version`, `type` (cover/screenshot), `file` в приватном storage,
`alt` `{lang: text}`, `sort_order`, `width`, `height`, `bytes`, `sha256`,
`created_at`. Таблица отдельная от `GameAsset`, чтобы публичный
`game.assets` query физически не мог увидеть candidate. Файлы candidate
хранятся в приватном artifact/candidate root; публичный URL появляется только
после материализации.

**Candidate runtime transport.** Candidate runtime **не** попадает в
`ZIP_PUBLIC_RUNTIME_ROOT` и не обслуживается игровым публичным host’ом
`*.games.<domain>/v/<hash>` до публикации. Требования:

- приватный candidate runtime root, доступный только web/worker/browser
  runner; публичный nginx/game host к нему не имеет маршрута;
- browser autotest получает runtime по внутреннему origin/alias в
  изолированной сети, без публичного DNS; URL/токен ограничен временем и
  задачей;
- preferred transport: dedicated internal-only candidate-runtime server
  (Docker network, no edge/ports/public DNS) that validates a short-lived HMAC
  ticket bound to candidate version/runtime hash/expiry; web gives the browser
  runner the internal URL+ticket in the existing autotest payload instead of
  host_label/runtime_hash public resolution. Owner preview uses a CRM
  authenticated proxy/auth_request to the same internal origin; no public
  game-host route;
- owner preview — отдельный CRM endpoint с session-auth, candidate UUID (не
  slug) и короткоживущим signed token; ответы `Cache-Control: private,
  no-store`, `X-Robots-Tag: noindex`; candidate URL никогда не рендерится в
  публичной странице;
- публикация копирует/промотирует runtime в публичный content-addressed path
  **до DB commit** и до переключения `current_version`; при откате транзакции
  созданные copies удаляются. Единственное правило: `current_version` никогда
  не указывает на ещё не промотированный runtime; post-commit окна с
  недоступным runtime нет;
- acceptance test: candidate runtime не fetchable через публичный game host
  `/v/<hash>` до публикации.

Текущий `store_runtime()` пишет сразу в публичный root; будущая реализация
обязана изменить этот вызов, а не только добавить фильтр чтения. Текущий
browser client передаёт `host_label`/`runtime_hash`/`games_domain` и тем
самым предполагает публичный game host; future bounded task должен расширить
контракт внутренним candidate origin/token (или отдельным internal URL),
сохранив secretless/isolated runner.

**`GameVersionCandidate`**

| Поле | Назначение |
|---|---|
| `id` UUID | идентификатор candidate |
| `game` FK | карточка |
| `version` OneToOne nullable | появляется после validation; до этого candidate связан с draft |
| `draft` FK `SET_NULL` | ссылка на 7-дневный wizard draft; удаление draft не удаляет candidate |
| `status` | state machine §A4 |
| `package_hash`, `runtime_hash`, `private_runtime_path` | immutable package/runtime evidence |
| `gate_snapshot` JSON | на момент готовности: review evidence id, autotest report hash, validation blockers, required browser policy |
| `conflict_decisions` JSON | решения `keep`/`accept_package` по overrides; audited, не является источником публичных полей |
| `effective_catalog_hash` | hash effective snapshot + decisions + override fingerprints на момент `ready_for_review`; stale detection |
| `created_by`, `created_at`, `updated_at`, `expires_at` | audit/retention |
| `last_error_code` | bounded failure reason |

Ограничения: один **открытый** candidate на игру (partial unique по
`game` только для `status IN ('uploaded','validated','ready_for_review')`;
`blocked`/`failed` terminal и не блокируют новый upload), уникальный
`version`, индексы по `status/created_at`. Параллельный импорт сериализуется
существующим advisory lock + этой constraint.

`gate_snapshot` — **diagnostic-only**. Authoritative gate evidence всегда
перечитывается из `GameVersion`/`AdminAuditLog`/current settings внутри
`publish_version()`; JSON snapshot не может разрешить публикацию или
заменить review/autotest/epoch evidence.

### A2. Безопасный import workflow

1. **ZIP intake.** `intake_zip()` сохраняет приватный original package и
   SHA-256. Дубликат `package_hash` в игре возвращает существующую версию
   (§2.14.1), новый version/snapshot не создаётся. Wizard может открыть
   candidate, ссылающийся на существующую версию, и продолжить diff/gates;
   если у legacy-версии нет snapshot, candidate блокируется
   `V_CANDIDATE_SNAPSHOT_MISSING` до backfill/owner decision. Дубликат не
   мутирует active projection.
2. **Extraction.** Изолированный worker, квоты/лимиты, как сейчас.
3. **Validation.** Manifest/assets/catalog/locales/security/budget checks;
   blocker останавливает candidate в `blocked`.
4. **Candidate version + snapshot.** В одной транзакции создаются
   `GameVersion`, `GameVersionCatalog`, translations/genres/tags/assets
   snapshot и `GameVersionCandidate(status=validated)`. **Ни одна активная
   metadata-строка `Game`/`GameTranslation`/`GameAsset`/relations не
   меняется** (для first import допускается только identity-only `Game` row
   по §A2 new-game; поля candidate в неё не пишутся).
   Runtime bundle остаётся в приватном staging, не в публичном runtime root.
5. **Diff.** Сравнение candidate snapshot с активной проекцией; поля с
   `overridden`/`overridden_fields` дают conflict records; CRM значения
   сохраняются; owner decisions записываются в candidate audit.
6. **Conflicts.** Неразрешённые конфликты не блокируют публичное состояние,
   но блокируют переход в `ready_for_review`/публикацию согласно продукту.
   Решение по каждому конфликту (`keep`/`accept_package`) хранится в
   `GameVersionCandidate.conflict_decisions`; raw package values остаются в
   immutable snapshot, effective values вычисляются из snapshot + decisions +
   активных CRM overrides. До `ready_for_review` решения можно менять
   (audited); после — candidate decision set замораживается. Если CRM
   override/`GameLocaleOverride` меняется после заморозки, scheduled/public
   preflight обязан обнаружить изменение fingerprint и потребовать повторного
   подтверждения; нельзя молча опубликовать другой effective catalog.
   Материализатор в publication transaction повторно читает живые
   `Game.overridden_fields`/`GameTranslation.overridden_fields` и CRM values
   под Game lock, пересчитывает effective catalog и сравнивает
   `effective_catalog_hash`; при расхождении — `V_CANDIDATE_OVERRIDE_CHANGED`
   и rollback без изменения active projection.
7. **Preview/diff.** Owner видит candidate metadata и приватный runtime
   через authenticated preview; preview/autotest не попадают в статистику,
   популярность, рейтинги или рекорды.
8. **Browser autotest.** Выполняется на candidate runtime; report
   привязывается к immutable `GameVersion`; production-политика
   `PUBLISH_REQUIRE_BROWSER_AUTOTEST` не ослабляется.
9. **Manual review / epoch.** Первая версия проходит существующий
   `record_manual_review()`; review evidence audit остаётся на версии.
   При изменении score rules владелец выбирает epoch decision; оба решения
   проверяются существующими gate-функциями.
10. **Owner publication.** Явный POST + CSRF + step-up; `ExpectedPublishState`
    проверяется на locked `Game`; `publish_version()` — единственный
    publication path.
11. **Atomic switch.** В одной транзакции:
    - materialize effective active projection из snapshot + frozen conflict
      decisions + активных CRM/GameLocaleOverride; translations upsert через
      active `save()` (slug history + FTS signal), removed languages —
      сначала slug history, затем delete + report marking; a concurrent slug
      collision raises IntegrityError → `V_SLUG_CONFLICT`, transaction
      rollback, previous active projection remains unchanged;
    - обновить `Game.current_version`, status, score/epoch; `published_at`
      выставляется только если он ещё `NULL` (первая публикация), иначе
      сохраняется;
    - записать publication audit;
    - перевести candidate в `published`.
    Runtime-файлы копируются/публикуются до commit; при откате транзакции
    созданные temp/staging copies удаляются. После успешного commit удаляются
    только заменённые файлы активной projection (например, старые
    cover/screenshot rows); runtime bundles и snapshot assets, на которые
    ссылается любая `GameVersion`, сохраняются для rollback/истории и
    очищаются только `cleanup_orphan_runtimes` при отсутствии ссылок.
12. **History/rollback.** `GameVersion`, snapshot и publication audit
    остаются; rollback материализует snapshot предыдущей версии. Runtime
    версии сохраняется в runtime store; публичный URL меняется вместе с
    `runtime_hash`/current version.

**Status policy for updates.** Current `publish_version()` unconditionally sets
`Game.STATUS_PUBLISHED`. The future implementation must add an explicit
status-preservation policy under the same Game lock: a first publication
(`draft`/`review`, no current version) becomes `published`; an update of
`published` stays `published`; an update of `hidden`/`archived` preserves the
existing status unless the owner explicitly chooses “publish publicly”. This
requires a `publish_version(..., preserve_status=True)`/equivalent service
change; the scheduled path **always** uses preserve semantics for
hidden/archived (an unattended job must never unhide a game). Explicit public
publishing of a hidden/archived game remains a manual owner action. Without
this change, “reuse publish_version” would silently unhide a hidden game.
This is a technical recommendation; the product policy remains owner decision
§8 #3.

Публичный каталог/страницы/API во время шагов 1–10 читают только активную
projection и не видят candidate.

**New game / first import.** Before candidate/version creation, the importer
must create an **identity-only** `Game` row because `GameVersion.game` and the
NOT NULL `Game.slug`/`Game.primary_genre` columns require it:
`technical_id`, `host_label`, `slug=_host_label(technical_id)`,
`primary_genre` from the validated manifest, `status=draft`,
`current_version=NULL`; no candidate translations/assets/relations are written
to active tables. Candidate snapshot holds all imported data; CRM wizard
card/diff reads the candidate snapshot (not the live `Game`) for a draft card.
The first `publish_version()` materializes the active projection and sets
`current_version`. For an existing draft/review card, active draft rows may be
read by CRM but public queries require `status=published` +
`current_version`, so they remain non-public. Any future change that makes
`primary_genre` nullable or writes candidate values to active `Game`/translation/
asset tables is a schema/design change and is out of scope.

**Preview/diff transport.** Preview страницы и diff — только CRM:

- session-authenticated staff с capability `GAMES_VIEW`/`GAMES_PUBLISH`;
- candidate UUID в URL, не slug; маршруты под `/crm/`; CSRF для POST;
- `Cache-Control: private, no-store`, `X-Robots-Tag: noindex`, никакой
  public/CDN кэш, sitemap и публичные ссылки;
- preview gameplay/session pin to existing `GameSession.mode=preview`/
  `autotest` (не `user`/`guest`), поэтому не входит в статистику, популярность,
  рейтинги, рекорды; mode проверяется на серверном view, а не только UI;
- candidate metadata/runtime/URL не попадают в публичный HTML, sitemap или
  API; screenshot/autotest artifacts — приватные.

### A3. Сохранение существующего поведения

| Инвариант | Механизм |
|---|---|
| `technical_id`, `host_label` immutable | Остаются только на `Game`; snapshot их не содержит; материализация не меняет identity; существующие model/DB guards сохраняются |
| semver уникален в игре | `GameVersion.unique_together(game, semver)` не меняется; candidate создаёт версию только после preflight |
| duplicate package/hash | Существующий `_find_duplicate` и duplicate result сохраняются; duplicate не создаёт новую version, wizard может открыть candidate на существующую version; legacy version без snapshot блокируется `V_CANDIDATE_SNAPSHOT_MISSING` |
| `overridden_fields` | Остаются game-level CRM state (не snapshot). Materialization применяет snapshot values только к полям без активного флага; flags переживают import/publish/rollback; снятие/установка — audited owner action |
| Active field editing during candidate | CRM не мутирует активные импортируемые поля молча: candidate diff/decision и явные audited CRM overrides; materialization re-reads flags under Game lock; conflicting late edit makes candidate/effective hash stale |
| Effective catalog consistency | Raw snapshot immutable; `conflict_decisions` выбирает `keep`/`accept_package`; `effective_catalog_hash` + override fingerprints проверяются перед publication/schedule; изменение после freeze требует повторного подтверждения |
| `GameLocaleOverride` | Остаётся game-level CRM-owned; snapshot его не содержит; preview/publication учитывают активные overrides; добавление/снятие во время candidate отражается в diff, не меняет snapshot молча |
| Текущая публичная версия во время import | Активная projection не мутируется; `Game.current_version` не меняется до publish |
| Ratings/leaderboard history | Рейтинги/агрегаты/`LeaderboardEntry`/epoch остаются game-level; меняются только при publication с существующим epoch gate |
| Game slug/history | Активные `GameTranslation.slug` меняются только при материализации через `save()`/upsert, чтобы сработали `record_translation_slug()` и FTS signal; candidate slug collision — preflight `V_SLUG_CONFLICT`. Language-neutral `Game.slug` остаётся game-level fallback и не импортируется; его изменение — отдельное CRM действие с существующей историей. Materialization re-checks active `(slug, language)` uniqueness under transaction; collision rolls back with `V_SLUG_CONFLICT` |
| Removed languages | Если новая версия больше не поддерживает язык, materialization сначала сохраняет `GameSlugHistory` для удаляемого active translation, затем удаляет active row и фиксирует removed language в import report (§2.14.6.6); snapshot новой версии язык не содержит |
| Override-eligible fields | Следует Appendix J: только M-поля (`mobile_support`, `orientation`, `estimated_play_minutes`, `accent_color`, `leaderboard_enabled`, `credits`, translations, assets, tags/genres) могут иметь CRM override; P-поля (score, limits, capabilities, verification, default language, supported languages) всегда materialize из snapshot. Invalid override flag для P-поля не блокирует materialization, но даёт bounded report/audit code |
| `published_at` | Первая публикация выставляет `published_at`; последующие version updates его не меняют (§2.14.6); materialization не перезаписывает его |
| Storage quota/cleanup | Candidate private assets/runtime учитываются в квоте; terminal candidates очищаются отдельным retention; активные/published runtimes не удаляются |
| Rollback | Snapshot + active materialization; target обязан иметь prior publication audit и gates; иначе `V_NOT_PUBLISHED`/gate failure; legacy snapshots — ограничение §A3.1 |
| Hidden/archived games | Import разрешён policy-решением, но активная карточка остаётся hidden/archived; publish policy — owner decision §8; game host не получает candidate |
| Конкурентные импорты | `pg_advisory_xact_lock(technical_id)` + partial unique open candidate; второй импорт получает conflict/blocked, активная карточка не меняется |
| Public views/API | Читают materialized active projection; `published_games()` дополнительно требует `current_version`; candidate таблицы не входят в public queries. Будущий API обязан использовать active projection, а не version-scoped candidate |

#### A3.1. Legacy-версии

Для уже существующих версий невозможно восстановить полный исторический
каталог: `GameTranslation`/`GameAsset` не версионировались. Миграция может
достоверно заполнить snapshot только для `current_version` (из активной
projection); для остальных версий доступен только `GameVersion.manifest`
(platform/score/entry), но не исторические переводы/ассеты.

Рекомендация: snapshot текущей версии заполнить полностью, historical
versions пометить `legacy_snapshot=true`; 1:1 `GameVersionCatalog` требует
строку для **каждой** исторической версии, поэтому migration создаёт
legacy rows для всех versions (минимум manifest/score/platform/entry, без
исторических переводов/ассетов), а не только для current. Rollback к
legacy-версии материализует platform/score/runtime, но не гарантирует
исторические переводы/ассеты. Показывать это в CRM до rollback. Альтернатива — запретить
rollback legacy-версий с изменением каталога; это owner decision §8.

### A4. State machine candidate update

| Статус | Смысл | Кто/чем создаёт |
|---|---|---|
| `uploaded` | ZIP принят, candidate/draft создан, extraction pending | system importer, транзакция intake |
| `validated` | validation прошла, version + snapshot созданы | system importer, транзакция snapshot |
| `ready_for_review` | diff/conflicts разрешены, automatic gates зелёные; ожидает owner/review | CRM/system после gate snapshot |
| `blocked` | validation/security/gate blocker; terminal для этого candidate | system validation/CRM resolution |
| `published` | version стала current, active projection материализована | owner publish_version, одна транзакция |
| `cancelled` | owner отменил candidate до публикации | staff GAMES_PUBLISH + step-up |
| `expired` | terminal, но строка сохраняется на retention-срок; затем cleanup удаляет её. Не псевдостатус «уже удалено» | cleanup task сначала `expired`, позже retention delete |
| `failed` | инфраструктурная/неисправимая ошибка; нужен новый upload | system/worker |

Допустимые переходы:

- `uploaded → validated | blocked | failed`
- `validated → ready_for_review | blocked | cancelled | expired`
- `ready_for_review → published | blocked | cancelled | expired`
- `blocked → expired` (не переоткрывается; исправление — новый upload)
- `failed → expired`
- `published`, `cancelled`, `expired` — terminal.

Для каждого перехода: row lock candidate, условный `UPDATE ... WHERE
status=expected`; audit event в той же транзакции; повторный запрос с тем же
состоянием — idempotent no-op. Manual review/epoch не являются статусами
candidate: они остаются evidence на `GameVersion` и проверяются
`publish_version()`.

| Переход | Инициатор | Транзакционная граница | Audit event |
|---|---|---|---|
| `∅ → uploaded` | system importer | intake candidate/draft | `game.candidate_uploaded` |
| `uploaded → validated` | system importer | version+snapshot transaction | `game.candidate_validated` |
| `validated → ready_for_review` | system/CRM after decisions | candidate row lock + gate snapshot | `game.candidate_ready` |
| `validated/ready → blocked` | system validation/CRM | candidate row lock | `game.candidate_blocked` |
| `ready → published` | owner `publish_version` + step-up | Game/version/candidate lock + materialization | `game.published` + `game.candidate_published` |
| `validated/ready → cancelled` | staff GAMES_PUBLISH + step-up | candidate lock | `game.candidate_cancelled` |
| `validated/ready/blocked/failed → expired` | cleanup task | candidate lock + retention | `game.candidate_expired` |
| `uploaded → failed` | system worker | candidate lock | `game.candidate_failed` |
| new upload after blocked/failed | system importer | new candidate row | `game.candidate_created` |

Audit action names are proposals; implementation adds them to
`AdminAuditLog.ACTION_CHOICES` with a migration. Audit rows remain append-only.
`expired` rows stay queryable for the candidate retention window, then a
separate cleanup deletes them; snapshots/private assets referenced by a
published `GameVersion` or publication audit are retained indefinitely for
rollback and never deleted by candidate cleanup.

## 3. Часть B — scheduled publishing

### B0. Модель и минимальная схема

**`GameScheduledPublication`**

| Поле | Обоснование |
|---|---|
| `id` UUID | идентификатор/audit correlation |
| `game` FK `Game` PROTECT | игра; Game rows не удаляются |
| `target_version` FK `GameVersion` PROTECT | immutable target фиксируется при создании; не вычисляется в момент срабатывания |
| `publish_at` DateTimeField, UTC, indexed | due-выборка; timezone conversion только на CRM boundary |
| `requested_by` FK `User` SET_NULL | кто создал расписание |
| `status` | pending/running/published/cancelled/failed/expired |
| `expected_current_version` FK `GameVersion` nullable PROTECT | снимок current на момент планирования; stale detection |
| `expected_game_status` | снимок game status на момент планирования; status change до execution → stale failure (avoid stale hide/unhide policy) |
| `expected_leaderboard_epoch` positive int | stale epoch detection |
| `epoch_decision` blank/new_epoch | сохранённое решение владельца; `cancel` не создаёт запись |
| `score_rules_fingerprint` char64 | hash direction+schemaVersion target на момент планирования; audit/diagnostic |
| `gate_snapshot` JSON | на момент создания: validation blockers, autotest/browser requirement, manual review evidence id, rules, candidate `effective_catalog_hash`; не заменяет повторную проверку |
| `idempotency_key` UUID unique | повторный POST/retry не создаёт дубль; replay разрешён только при совпадении `(game, requested_by)` с исходной записью |
| `attempts`, `last_error_code`, `result_reason`, `next_attempt_at` | bounded retry/failure and idempotent `ALREADY_CURRENT` evidence |
| `created_at`, `updated_at`, `started_at`, `finished_at` | audit/lease/expiry |
| `claimed_by`, `claim_expires_at` | lease для двух worker/Beat и crash recovery |

Ограничения:

- partial unique `(game)` where `status IN ('pending','running')` — одно
  открытое расписание на игру;
- unique `idempotency_key`;
- индекс `(status, publish_at)`;
- `CHECK` в приложении: target.game_id = game.id, publish_at > now,
  target != current_version, target has a publishable snapshot or prior
  publication evidence; expected values consistent; cross-table check —
  service под lock.

`Game.publish_at` не является authoritative. Рекомендуется оставить его как
deprecated/read-only projection для обратной совместимости на переходный
период; новые записи и UI используют `GameScheduledPublication`. После
миграции поле можно удалить отдельным согласованным изменением. Старые
значения `publish_at` нельзя автоматически превратить в target-bound
расписание (target неизвестен) — owner должен пересоздать расписание.

### B1. Время, claim и выполнение

**Beat task.** `apps.pipeline.tasks.publish_due_scheduled_games` каждые 60 с
(настраиваемый интервал, не чаще 30 с). Задача выбирает не более batch
(например, 20) записей `status=pending`, `publish_at <= now`,
`next_attempt_at IS NULL OR next_attempt_at <= now`, `ORDER BY publish_at,id`.

**Двухфазный claim.**

1. Короткая транзакция:
   `SELECT ... FOR UPDATE SKIP LOCKED LIMIT batch`; для каждой записи
   `status=running`, `started_at=now`, `claimed_by=task_id`,
   `claim_expires_at=now+lease`, `attempts += 1`; commit.
2. Publication transaction:
   lock `Game` и target `GameVersion`, re-read schedule; проверить
   `status=running` и claim; вызвать `publish_version(game, target,
   expected_state=ExpectedPublishState(...), epoch_decision=stored_decision,
   actor=requested_by)`.
3. В той же транзакции записать result/audit и перевести schedule в
   `published`/`failed`; commit. Post-publication status write is conditional:
   `UPDATE ... WHERE id=:id AND status='running' AND claimed_by=:own_task_id`;
   otherwise the reaper/another worker owns the row and this task must not
   overwrite it.
4. При transient exception — rollback publication (active state не меняется),
   отдельная короткая транзакция ставит `pending`/`next_attempt_at` с
   backoff, если `attempts < max`; иначе `failed`. Lease
   `claim_expires_at` должен превышать worst-case materialization transaction
   time; при потере worker reaper `reap_stale_scheduled_publications`
   возвращает `running` в `pending` или `failed` по attempts. Reaper не
   публикует и не удаляет audit. Re-claim безопасен благодаря Game/version
   row lock и `ALREADY_CURRENT`, но это не заменяет conditional status write.

**Почему `publish_version()` остаётся единственным путём.** Задача не
дублирует validation/autotest/review/epoch/expected-state; она передаёт
target/expected/decision и обрабатывает `PublishResult`. `force` в scheduled
path отсутствует.

**Идемпотентность.** `idempotency_key` защищает создание; `publish_version`
возвращает `ALREADY_CURRENT` для повторной публикации. Если публикация
commit-нулась, а schedule остался `running`, повторный claim после lease
снова вызывает `publish_version`, получает `ALREADY_CURRENT` и переводит
schedule в `published` без второго publication audit. Task retry не создаёт дубль.

**Retry/failure.** Транзиентные ошибки (БД/сеть/временная недоступность)
retry с backoff до `SCHEDULE_MAX_ATTEMPTS` (предложение: 5); permanent
`PublishResult` (validation, manual review, epoch, stale state) сразу
`failed`. После max — `failed`, без бесконечной переотправки. Ошибки
логируются bounded codes; exception text не попадает в audit/CRM.

**Retention/cleanup.** Terminal schedule records хранятся не менее
`SCHEDULE_RETENTION_DAYS` (предложение: 180 дней) для audit; cleanup task
удаляет только terminal старше срока. Pending/running не удаляются.
`expired` — для пропущенного окна: если `publish_at < now - grace`
(предложение: 6 часов; owner decision), task не публикует задним числом, а
переводит в `expired` с причиной. Owner должен пересоздать расписание.

| Переход schedule | Инициатор | Audit event |
|---|---|---|
| `∅ → pending` | owner/staff GAMES_PUBLISH + step-up | `game.schedule_created` |
| `pending → running` | Beat claim transaction | `game.schedule_started` |
| `running → published` | publication transaction | `game.schedule_published` (+ existing `game.published` if not `ALREADY_CURRENT`) |
| `running → failed` | publication/terminal failure | `game.schedule_failed` |
| `running → pending` | transient retry/reaper | `game.schedule_retried` |
| `pending → cancelled` | owner/staff + step-up | `game.schedule_cancelled` |
| `pending → expired` | cleanup/missed-window task | `game.schedule_expired` |

No audit event is appended for an idempotent no-op (`ALREADY_CURRENT` or a
repeated cancel/claim that found a terminal state).

### B2. Отмена и гонки

Линеаризация — row lock `GameScheduledPublication`, затем `Game`/version.

| Событие | Безопасный итог | Audit |
|---|---|---|
| Owner cancel vs Beat claim | Кто взял row lock первым: cancel → `cancelled`, task skip; claim → `running`, cancel reject `V_SCHEDULE_RUNNING`; после commit publication cancel reject `V_SCHEDULE_ALREADY_PUBLISHED` | `game.schedule_cancelled` или `game.schedule_cancel_rejected` (bounded reason) |
| Два Beat/worker | `SKIP LOCKED` + lease; второй получает none/не проходит status guard | `game.schedule_started` один на claim |
| `current_version` изменился после schedule | `expected_state_matches` false → `V_PUBLISH_STATE_CHANGED`; active state не меняется, schedule failed | `game.schedule_failed` с expected/actual ids/epoch |
| `leaderboard_epoch` изменился | expected epoch mismatch → тот же stale failure; epoch не увеличивается | `game.schedule_failed` |
| Game status changed (hidden/published/archived) after schedule | expected_game_status mismatch → `V_PUBLISH_STATE_CHANGED`, no publication; owner reschedules | `game.schedule_failed` |
| Effective catalog/CRM override changed after schedule | `effective_catalog_hash`/override fingerprint mismatch → fail `V_CANDIDATE_OVERRIDE_CHANGED`; no publish | `game.schedule_failed` |
| Target archived/rejected/invalid | Version immutable and has no archived status; check game status policy (hidden/archived), validation/autotest/review evidence and target validity. Invalid → fail; no publish | `game.schedule_failed` |
| Browser evidence stale/absent | `autotest_passed` re-check; if policy freshness configured and expired → `V_AUTOTEST_STALE`/failed; no bypass | `game.schedule_failed` |
| Повторная публикация already current | `ALREADY_CURRENT` success/no-op; schedule status `published` with `result_reason=ALREADY_CURRENT`; no duplicate epoch/publication audit | `game.schedule_published` idempotent |
| Task retry after success | status published → task skip; no duplicate event | none |
| Owner cancel after due but before claim | cancel wins; task skips | schedule_cancelled |
| Owner cancel after claim | reject; publication proceeds under owner’s earlier schedule | cancel_rejected |

**Cancel cutoff.** Recommendation: cancel allowed only while `status=pending`
and before a committed claim; once `running`, cancel returns
`V_SCHEDULE_RUNNING`. This is a product decision §8. There is no cancel during
the publication transaction.

### B3. Manual review, browser autotest и epoch

Scheduled path does not bypass any existing gate:

- **Manual review first version.** Schedule creation requires valid
  `inspect_manual_review(version).evidence`; execution re-checks it via
  `publish_version()` (`V_MANUAL_REVIEW_REQUIRED`/invalid evidence). Review is
  not a status of schedule.
- **Browser autotest.** Creation checks `autotest_passed(version)` with
  current `PUBLISH_REQUIRE_BROWSER_AUTOTEST`; execution re-checks under current
  settings. `force` is never used. Evidence is immutable on the version.
  Freshness policy (max age/re-run) is an owner decision; if enabled, schedule
  fails with a bounded stale code and requires a new review/autotest.
- **ExpectedPublishState.** Stored expected current version + epoch are passed
  to `publish_version()` as
  `ExpectedPublishState(current_version_id=<expected_current_version_id or
  None>, leaderboard_epoch=<expected_leaderboard_epoch>,
  target_version_id=<target_version.id>)`; the target id is mandatory because
  `expected_state_matches()` checks it. The task also re-checks
  `expected_game_status` under the Game lock; a status change fails
  `V_PUBLISH_STATE_CHANGED`. A stale CRM decision cannot be applied to a newer
  game state. If values do not match, fail closed.
- **Epoch decision timing.** Recommended: owner chooses `new_epoch`/cancel at
  schedule creation, because an unattended job cannot ask interactively. Store
  the decision and expected rules fingerprint; at execution re-read locked
  Game/version and revalidate. If current/epoch changed or rules no longer
  match, fail `V_PUBLISH_STATE_CHANGED`/`V_EPOCH_DECISION_REQUIRED`; owner
  must reschedule. The alternative (ask at execution) is not compatible with
  unattended publication.
- **First-version schedule.** Manual review must be recorded before schedule
  creation; there is no “schedule now, review later” bypass.

### B4. CRM workflow

Proposed future routes/views (not implemented now):

- `GET/POST /crm/games/<game_id>/schedule/` — target version fixed in form;
  shows readiness snapshot (validation blockers, autotest/browser, manual
  review, epoch requirement), target semver, expected current version/epoch;
  date/time input with timezone hint; CSRF + step-up. Create requires
  `GAMES_PUBLISH`, POST only for mutation; target/schedule lookups are scoped
  by both `game_id` and primary key.
- `POST /crm/games/<game_id>/schedule/<schedule_id>/cancel/` — step-up,
  pending-only cancel; `select_for_update().filter(pk=schedule_id,
  game_id=game_id)` prevents cross-game IDOR; returns reason/status.
- Version row/step 5: “Запланировать” button only when candidate/version
  readiness passes; after creation show pending schedule with target version,
  local and UTC time, status, expected state, cancel button, last error.
- A repeated POST with same idempotency key returns the same schedule only when
  the request also matches the original `(game, requested_by)`; a key replayed
  against another game/user returns a bounded conflict, never another
  schedule’s data.
- Owner sees result/failure reason in CRM and audit; no automatic owner
  approval is invented. `requested_by` is the authenticated staff user.
- `Game.publish_at` is shown only as legacy/deprecated if retained.

Timezone: store UTC; CRM converts from the owner’s configured timezone and
shows both; exact input timezone/precision is owner decision §8.

## 4. Atomic boundaries and transaction rules

1. **Intake/validation**: no active catalog writes; candidate/draft rows may be
   created, but public projection untouched.
2. **Snapshot creation**: one transaction creates version + snapshot rows;
   private files written before transaction; failure cleans files.
3. **Candidate status transitions**: row lock + conditional update + audit in
   one transaction; no-op does not append audit.
4. **Publication/rollback**: one DB transaction locks `Game` + target version
   (+ candidate/schedule), revalidates all gates, materializes active rows,
   updates `current_version`/score/epoch, writes audit. File copies are
   prepared before commit and cleaned on rollback.
5. **Scheduled claim**: short transaction; publication separate; lease/reaper
   handles crash. Two-phase claim prevents long locks while preserving
   bounded retry.
6. **Audit**: every state-changing decision writes `AdminAuditLog` in the same
   transaction; append-only DB guard remains.

No new parallel publication path is allowed: only `publish_version()` (and
`rollback_version()` for rollback) may change `current_version`.

## 5. Implementation map (future bounded task)

| Area | Files/objects likely affected |
|---|---|
| Models/migrations | new `GameVersionCatalog`, `GameVersionTranslation`, `GameVersionGenre`, `GameVersionTag`, `GameVersionAsset`, `GameVersionCandidate`, `GameScheduledPublication`; audit action choices |
| Importer | split preflight/persist; write snapshot instead of active rows; private candidate runtime/assets; preserve duplicate/validation/security |
| Diff | snapshot-vs-active diff and override conflict records |
| Publishing/rollback | materializer from snapshot; preserve `ExpectedPublishState`, review/epoch/autotest and idempotent behavior; add status-preservation policy for hidden/archived; rollback materializes target |
| Tasks/Beat | due-schedule task, stale-claim reaper, retention cleanup; Beat schedule entry |
| CRM | schedule form/view/template/routes; readiness/gates display; cancel/result; step-up; audit actions |
| Catalog/public | Existing active projection read paths stay (`catalog.services.catalog.published_games/filter_games`, `catalog.views`, `catalog.services.{localization,seo,slugs}`, `apps/core/sitemap.py`); add/verify `status=published` + `current_version` invariant and active-row filtering; future API must use active projection; asset/materialization consistency checks |
| Retention/quota | candidate/private runtime quota and terminal cleanup; draft remains 7 days |
| Docs/runbook | implementation of `docs/runbook/publish_version.md`; update registries; tests |

## 6. Test plan for the future implementation (not executed)

- **Isolation:** published/hidden/archived import creates candidate; active
  `Game`/translations/assets/relations/current_version unchanged before publish;
  public queries never return candidate.
- **Snapshot:** immutability/hash; all languages; genres/tags/assets; credits;
  overrides; slug collision; legacy snapshot behavior.
- **Publication/rollback:** atomic switch; old runtime/history retained;
  rollback target materialized; audit; idempotent current; failure cleanup.
- **State machine:** every transition, wrong initiator, concurrent transition,
  expired/blocked, audit per transition.
- **Schedule:** target fixed; gates at creation and execution; expected
  current/epoch stale; two workers/Beat; cancel before/after claim; lease
  expiry; retry max; expired grace; repeated current; unique/idempotency;
  timezone.
- **Security:** candidate private files/runtime not publicly addressable;
  preview auth; no metrics/analytics from preview/autotest; CSRF/step-up;
  cross-game IDOR on schedule create/cancel (scoped lookups); idempotency-key
  replay against another game/user; no candidate data in public sitemap/API.
- **Migration:** backfill `GameVersionCatalog` `legacy_snapshot` rows for all
  versions (full current snapshot where possible); no active mutation; reverse
  safe.

## 7. Risks and open technical questions

- **Dual representation drift:** active projection and snapshot can diverge;
  add a consistency check and audit on publication/rollback; never let CRM
  silently mutate active imported fields outside materialization.
- **Legacy rollback:** old versions cannot reconstruct historical catalog;
  owner decision required.
- **File atomicity:** DB and object storage are not one transaction; use
  pre-copy/content-addressed paths + cleanup; test failure injection.
- **Long publication transaction:** asset copying outside DB transaction, but
  active rows rewrite inside; measure lock time/large catalogs.
- **Schedule lease/reaper:** choose lease/timeout/grace/max attempts as owner
  or configured technical defaults; test crash windows.
- **Browser evidence freshness:** immutable report has no age; owner decision.
- **`Game.publish_at` legacy:** cannot infer target; do not auto-publish legacy
  values.
- **Hidden/archived:** product policy not specified; do not infer.
- **Predictable runtime URL:** `runtime_hash` is deterministic; after public
  promotion the content-addressed URL is intentionally public, and before
  promotion privacy relies on unreachability of the private candidate origin.
  A future implementation may add a per-version capability component or keep
  the private-origin boundary; this is a documented residual risk, not a
  public-cache guarantee.
- **No production scheduling in this task:** no Beat entry, no runtime change.

## 8. Owner decision package

Columns: **Нормативное требование** — что уже следует из ТЗ/кода;
**Техническая рекомендация** — предложение агента; **Решение владельца** —
что требуется подтвердить. Ни одна строка ниже не является принятым
решением.

| # | Вопрос | Нормативное требование | Техническая рекомендация | Решение владельца |
|---|---|---|---|---|
| 1 | Stopgap и приоритет draft isolation | §2.14.6 требует обновления; текущий код временно блокирует published/hidden/archived | Сохранить `V_PUBLISHED_UPDATE_BLOCKED` до реализации isolation; draft isolation — первый P0 | Подтвердить stopgap и приоритет |
| 2 | Хранение candidate metadata | §2.14.1: immutable version, `current_version` — pointer | Вариант C: version snapshot + materialized active projection | Разрешить схему |
| 3 | Обновление hidden/archived | §2.14.6 перечисляет hidden/archived как карточки; публичная видимость отдельная | Разрешить candidate import для всех трёх; публикация hidden/archived сохраняет статус, пока owner явно не опубликует | Утвердить политику |
| 4 | CRM overrides при новой версии | §2.14.4: overridden поля не затираются; конфликт показывается; `GameLocaleOverride` — game-level | Override flags остаются game-level CRM state (не snapshot); materialization применяет package values только к незафлагованным полям; снятие/установка — audited owner action; `GameLocaleOverride` учитывается в preview; rollback не воскрешает снятые flags | Утвердить game-level override semantics и момент применения locale overrides |
| 5 | Schedule при изменении current/epoch | §2.14.9: публикация по publish_at; §2.11.4 epoch | Сохранять expected current/epoch; при mismatch — fail closed, no auto re-evaluate | Утвердить fail vs reschedule owner |
| 6 | Отмена | §2.14.9: отмена до момента публикации | Отмена только pending до committed claim; running → reject; после claim только forward/failure | Утвердить cutoff |
| 7 | Точность/timezone CRM | §2.14.9 не задаёт точность | UTC storage, minute precision, CRM configured timezone, display both | Утвердить timezone/точность |
| 8 | Browser evidence freshness | §2.14.8: без зелёного отчёта публикация блокируется | Version-bound immutable report; optional max-age owner policy; scheduled re-check | Утвердить max age/re-run |
| 9 | Legacy rollback metadata | §2.14.6: rollback переключает версию; исторический каталог не хранился | Полный snapshot current; `legacy_snapshot=true` rows для всех historical versions; rollback с предупреждением/ограничением | Утвердить legacy policy |
| 10 | Retention candidate/schedule | §2.22/retention | Draft 7 дней сохраняется; candidate/terminal schedule retention отдельно | Утвердить сроки |
| 11 | Missed schedule grace | Не задано | Не публиковать позднее grace; expired + reschedule | Утвердить grace |
| 12 | `Game.publish_at` legacy | Поле существует, target не хранит | Deprecated projection; не мигрировать автоматически | Утвердить удаление/сохранение |

## 9. References

- BA-PLAT-4.2 §2.11.4, §2.14.1–§2.14.9, §2.15, §2.22.
- `apps/pipeline/services/publishing.py`, `rollback.py`, `importer.py`,
  `diff.py`.
- `apps/pipeline/models/draft.py`, `apps/pipeline/services/retention.py`.
- `apps/catalog/models/{game,version,translation,asset,relations}.py`,
  `apps/catalog/services/{catalog,localization,seo,slugs}.py`,
  `apps/catalog/views.py`.
- `apps/crm/views.py`, `apps/crm/services/imports.py`,
  `apps/crm/templates/crm/wizard/step5_publish.html`,
  `apps/crm/templates/crm/games/versions.html`, `apps/crm/models/audit.py`.
- `config/settings/base.py`, `config/settings/prod.py`.
- `docs/contracts/APP_J_FIELD_MAPPING.md`.
- `docs/runbook/publish_version.md` (currently empty).

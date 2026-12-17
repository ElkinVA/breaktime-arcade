# Production backup: encryption, off-site target и restore drill

Дата: 2026-12-12. Ветка `security/BA-OFFSITE-BACKUP-REWORK-001` от
`635a355d977d633b1973a3ff8bdd6bf3609f178b`; production gap исходно
зафиксирован на `8f1d7aa6e197ca59b79e31056087bcb32e02069f`. Документ — owner
decision brief. Storage не подключался, пользовательские данные никуда не
выгружались. Production не разворачивался.

## 1. Что проверено

- Локальные staging backups: `/app/var/backups/ba-*.dump`, mode `0600`,
  retention 14 дней в staging.
- Последний: `ba-20261212T121743Z.dump`, 331 457 B, SHA-256
  `8ef42c04839d9e56a5148907a6692c3a725d9708af6d0c96834ee3c0934bc048`,
  `pg_restore -l` — 560 строк.
- Реальный restore в отдельную временную БД `ba_restore_gate_20261212`
  выполнен. Проверены: `django_migrations` 97, `accounts_user` 9,
  `catalog_game` 7, `catalog_game_version` 9, `catalog_game_translation` 12,
  `gameplay_session` 34, `gameplay_result` 3,
  `gameplay_leaderboard_entry` 1, `crm_backup_run` 3, published games 3.
  Временная БД удалена; staging БД не изменялась.
- Восстановление структурное и фактическое для staging; это не production
  disaster-recovery drill и не проверка PITR.

## 2. Статус реализации

На исходном commit `8f1d7aa` `run_full_backup()` делал только локальный
`pg_dump`; encryption/upload/off-site restore отсутствовали, поэтому
production backup нельзя было считать готовым по env-флагам.

В ветке `security/BA-OFFSITE-BACKUP-REWORK-001` (база
`635a355d977d633b1973a3ff8bdd6bf3609f178b`) реализованы:

- `BAENC` v1 + GnuPG AES-256/MDC, потоковое шифрование/дешифрование,
  passphrase только через pipe/файл `0600`;
- S3-compatible upload с conditional create, unique key, ограниченными
  timeout/retry, проверкой размера и native `ChecksumSHA256` либо
  потоковым read-back; composite checksum не принимается за whole-file
  SHA-256;
- полный restore: remote object → приватный temp download → size/SHA-256 →
  header/key ID → decrypt → `pg_restore --list` → новая БД → проверка
  таблиц/миграций → evidence в `BackupRun` → cleanup;
- fail-closed production settings/preflight: flags без passphrase, key ID,
  endpoint, credentials, target URI и restore verification не проходят;
- retention с минимумом локальных копий и защитой источника активного
  restore; stale `RUNNING` не считается бэкапом.

Проверки: unit/integration tests, реальный PostgreSQL restore, реальный
S3 API на локальном MinIO (pinned image/digest, отдельный Compose project).
Это техническая реализация, а не production DR: реальный провайдер,
bucket, credentials и restore drill не подключались. Production остаётся
**BLOCKED** до owner-решений ниже.

Кандидатная ветка `origin/infra/ARCADE-BACKUP-OFFSITE-001-main` (head
`3912c06`) использовалась только как источник для аудита; изменения
перенесены выборочно и проверены в этой ветке.

## 3. Минимальные требования к off-site target

- S3-compatible HTTPS endpoint; TLS-сертификат проверяется.
- Versioning + object lock/immutable retention (ransomware/delete protection).
- Отдельный регион и/или отдельный аккаунт от production.
- Least-privilege credentials: только `PutObject`/`GetObject`/`ListBucket`
  в префиксе backup; без `DeleteObject` в повседневном ключе, удаление — lifecycle.
- MFA delete или отдельная break-glass политика.
- Server-side encryption + client-side encryption до upload.
- Credentials не в `BACKUP_TARGET_URI`, не в Git, не в логах, не в argv.
- Lifecycle: daily 30 дней, monthly 12 месяцев (минимум) либо согласованная
  политика; retention не короче legal/product требований.
- Restore drill не реже раза в квартал: скачать объект, расшифровать,
  восстановить в temp DB, сверить checksum/таблицы/количество записей,
  выполнить app-level smoke; результат сохранить как evidence. Remote drill
  выполняется через `restore_backup --remote-key`; target DB по умолчанию
  сохраняется для evidence, `--drop-target` удаляет её только после
  успешной проверки. При сбое после `CREATE DATABASE` оставшуюся partial DB
  удаляет оператор вручную; автоматического cleanup нет.

## 4. Шифрование и ключи

- Passphrase: 16–1024 символа, генерировать CSPRNG
  (`openssl rand -base64 48` или secret manager), не печатать.
- Inline `BACKUP_PASSPHRASE` или файл:
  - `BACKUP_PASSPHRASE_HOST_FILE` — absolute path, regular file, не symlink,
    mode `0600` или строже;
  - `BACKUP_PASSPHRASE_FILE=/run/backup-secret/backup_passphrase` — путь
    внутри контейнера, куда Compose secret init кладёт файл `0600`.
- `BACKUP_KEY_ID` (`v1`, `v2`, …) связывает объект с ключом; при ротации
  сохранять старые ключи до истечения retention. Старый артефакт
  восстанавливается одноразовым запуском с `BACKUP_KEY_ID`/passphrase
  старого ключа; процедура — `docs/runbook/restore.md` §3.
- Ключ хранится отдельно от backup (secret manager/KMS), не в том же bucket.
- Проверять decrypt на restore drill; ошибка decrypt — failed drill, не
  «предупреждение». Readiness учитывает последний успешный remote restore
  в пределах `BACKUP_RESTORE_MAX_AGE_HOURS` (по умолчанию 90 дней); это
  отдельный cadence от 48-часовой свежести remote-объекта.
- Не логировать passphrase, key id вместе с именем объекта и credentials.

## 5. Retention и RPO/RTO

| Политика | Плюсы | Минусы |
|---|---|---|
| 30 daily local + 30 daily off-site | минимальная стоимость, простой drill | RPO до 24 ч; нет месячной истории |
| 30 daily + 12 monthly (рекомендуется) | баланс стоимости и восстановления | нужен lifecycle/object lock |
| 90 daily off-site | больше истории | стоимость ×3; дольше retention drill |
| WAL/PITR + daily | RPO минуты | отдельная инфраструктура, сложный restore |

По §2.5 требуются RPO ≤15 минут и RTO ≤4 часов. Для этого нужны физическая
копия и непрерывная выгрузка WAL. Суточный dump сам по себе оставляет до
суток потери данных. Синтетический тест PITR описан в `restore.md` и не
измеряет время восстановления рабочего объёма.

Локальный retention не опускается ниже `BACKUP_MIN_LOCAL_BACKUPS` (по
умолчанию 3) и защищает источник активного restore. Удалённый retention —
отдельная lifecycle-политика bucket; приложение не удаляет remote-объекты.
Один объект ограничен `S3_MAX_SINGLE_PUT_BYTES` (5 GB; 5 000 000 000 bytes): multipart upload
не реализован и завершается fail-closed. Если ожидаемый dump больше,
нужно отдельное owner-решение и multipart-дизайн с abort/cleanup.

## 6. Оценка объёма

Консервативная оценка: dump ≈ 2–5% размера БД (staging: 15 MB БД → 324 KB
dump). Шифрование добавляет <1%; версионирование/object lock не меняет
размер, но требует места под старые версии.

| Размер БД | Один dump | 30 daily | 90 daily | 30 daily + 12 monthly |
|---|---:|---:|---:|---:|
| 10 GB | 0.3–0.5 GB | 9–15 GB | 27–45 GB | 12–21 GB |
| 50 GB | 1.5–2.5 GB | 45–75 GB | 135–225 GB | 60–105 GB |
| 200 GB | 6–10 GB | 180–300 GB | 540–900 GB | 240–420 GB |

Оценка не учитывает WAL, temporary files, версии объектов и egress при
restore drill. Перед выбором тарифа владелец подтверждает ожидаемый рост БД.

## 7. Owner decision

Нужно выбрать и зафиксировать:

1. Провайдер/регион/аккаунт и bucket/prefix.
2. Способ закрытия разрыва: приложение или внешний wrapper.
3. Политику retention и RPO/RTO.
4. Кто владеет ключом/secret store и процедурой ротации.
5. Разрешение на первый restore drill и окно его проведения.
6. Разрешение на передачу backup в выбранный внешний сервис (после
   реализации; в этом пакете данные не выгружались).

До этих решений production backup status: **BLOCKED**, не «настроено».

## Проверка настроек бакета до первой загрузки

В отдельном процессе задайте через менеджер секретов адрес HTTPS в
`S3_ENDPOINT`, регион `S3_REGION`, целевой `BACKUP_TARGET_URI` и пару
`S3_ACCESS_KEY`, `S3_SECRET_KEY` для аудита. Используйте отдельную учётную
запись с доступом к чтению трёх настроек бакета. Права рабочего процесса
резервного копирования расширять не требуется.

```sh
python manage.py backup_policy_check --minimum-days 30
```

Команда вызывает только GetBucketVersioning, GetObjectLockConfiguration и
GetBucketEncryption. Проверка относится ко всему бакету, включая случаи,
когда URI указывает на префикс. Команда не перечисляет объекты, не читает
содержимое копий и не меняет настройки. В выводе отсутствуют адреса и ключи.

- `versioning=ok` требует состояния Enabled.
- `retention=ok` требует включённого Object Lock и защиты новых объектов
  по умолчанию в режиме GOVERNANCE или COMPLIANCE. Минимум по умолчанию
  составляет 30 дней. При указании срока в годах проверка считает по
  365 дней за год. Отдельно проверьте, кто может обходить GOVERNANCE.
- `encryption=ok` требует серверного шифрования по умолчанию с алгоритмом
  AES256, aws:kms или aws:kms:dsse.

При `failed` полученные настройки не подтверждают требование. При
`unverified` провайдер не вернул настройки. Проверьте доступ, регион и
поддержку API. В обоих случаях код завершения ненулевой. Не публикуйте
исходные ответы провайдера при диагностике.

Успешная проверка не доказывает защиту старых объектов, наличие lifecycle
или работоспособность загрузки и восстановления. Перед запуском выполните
полный цикл с тестовой копией и сохраните результат проверки восстановления.

### Yandex Cloud

Если у загрузчика нет доступа к настройкам бакета по S3, запустите
отдельную проверку через [API управления бакетом](https://yandex.cloud/ru/docs/storage/api-ref/grpc/Bucket/get).
Проверка выполняется на рабочей машине оператора. Профиль оператора и клиент
`yc` на VPS для этого не нужны. Ошибка S3 не запускает этот режим автоматически.

1. Проверьте конфигурацию и доступ активного локального профиля `yc` к чтению
   настроек бакета. Используйте доверенный абсолютный путь к каталогу `yc`
   в `PATH`. Команда передаёт дочернему процессу только `HOME` и `PATH`.
2. В отдельном окружении Django задайте `BACKUP_TARGET_URI=s3://BUCKET/prefix`,
   `S3_ENDPOINT=https://storage.yandexcloud.net`, `S3_REGION=ru-central1`.
   Укажите в `BACKUP_YC_FOLDER_ID` ожидаемый идентификатор каталога и в
   `BACKUP_YC_KMS_KEY_ID` ожидаемый идентификатор ключа KMS из инвентаря
   развёртывания. Используйте независимые значения, чтобы обнаружить
   ошибочный выбор бакета или замену ключа. Ключи доступа к S3 не требуются.
3. Выполните команду в окружении проекта.

```sh
python manage.py backup_policy_check --yandex-cloud --minimum-days 30
```

Команда читает полную конфигурацию через `yc storage bucket get`, сверяет
имя бакета и каталог, проверяет версионирование, обязательную защиту
COMPLIANCE в днях, единственное правило шифрования `aws:kms` с заданным
ключом и три выключенных флага анонимного доступа. При неизвестном ответе,
несовпадении цели или параметров, недоступном профиле и ошибке CLI команда
завершается с ненулевым кодом. В журнале сохраняйте только итоговые статусы.

Проверка флагов анонимного доступа не оценивает ACL, политику бакета и
права IAM. Сверьте их отдельно. Для фактической версии копии подтвердите
срок блокировки, ключ, размер и контрольную сумму независимым чтением.

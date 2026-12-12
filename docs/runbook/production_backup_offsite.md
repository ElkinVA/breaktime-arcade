# Production backup: encryption, off-site target и restore drill

Дата: 2026-12-12. Исходный commit: `8f1d7aa6e197ca59b79e31056087bcb32e02069f`.
Документ — owner decision brief. Storage не подключался, пользовательские
данные никуда не выгружались. Production не разворачивался.

## 1. Что проверено

- Локальные staging backups: `/app/var/backups/ba-*.dump`, mode `0600`,
  retention 14 дней в staging.
- Последний: `ba-20261212T061554Z.dump`, 324 220 B, SHA-256
  `c28f42f5c25be16a1d636026bd7ab166a7e01a553caf0aac475e759db7cbac16`,
  `pg_restore -l` — 560 строк.
- Реальный restore в отдельную временную БД `ba_restore_gate_20261212`
  выполнен. Проверены: `django_migrations` 97, `accounts_user` 9,
  `catalog_game` 7, `catalog_game_version` 9, `catalog_game_translation` 12,
  `gameplay_session` 34, `gameplay_result` 3,
  `gameplay_leaderboard_entry` 1, `crm_backup_run` 3, published games 3.
  Временная БД удалена; staging БД не изменялась.
- Восстановление структурное и фактическое для staging; это не production
  disaster-recovery drill и не проверка PITR.

## 2. Разрыв production-контракта на целевом SHA

`.env.production.example` и `infra/scripts/production_lib.sh` требуют:

- `BACKUP_ENCRYPTION_REQUIRED=True`;
- `BACKUP_UPLOAD_REQUIRED=True`;
- `BACKUP_REQUIRE_RESTORE_VERIFICATION=True`;
- `BACKUP_TARGET_URI=s3://bucket/prefix`;
- passphrase (inline или файл) и `BACKUP_KEY_ID`.

Однако `apps/crm/services/backup.py::run_full_backup()` на commit `8f1d7aa`
делает только `pg_dump --format=custom --compress=9` в локальный каталог,
считает SHA-256 и ротирует файлы. Шифрования, upload, `remote_uri` и
off-site restore в коде нет. Следовательно, production preflight может
пропустить конфигурацию, но фактический backup останется локальным. Это
**blocker**: нельзя называть production backup готовым по env-флагам.

Кандидатная реализация существует в удалённой ветке
`origin/infra/ARCADE-BACKUP-OFFSITE-001-main` (head `3912c06`, 2026-12-01), но
не входит в целевой SHA `8f1d7aa` и не является частью этой ветки. Решение о
её merge/review — отдельное owner-решение; в этом пакете код не переносился.

Варианты закрытия (нужно решение владельца):

1. Реализовать encryption + upload + verify внутри приложения отдельным
   пакетом (рекомендуется, если backup должен быть частью release-контракта).
2. Использовать проверенный внешний wrapper/agent (systemd timer + rclone/
   restic + object lock), а приложение оставить только за локальный dump.
3. Временно не включать production и не заявлять backup readiness.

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
  выполнить app-level smoke; результат сохранить как evidence.

## 4. Шифрование и ключи

- Passphrase: 16–1024 символа, генерировать CSPRNG
  (`openssl rand -base64 48` или secret manager), не печатать.
- Inline `BACKUP_PASSPHRASE` или файл:
  - `BACKUP_PASSPHRASE_HOST_FILE` — absolute path, regular file, не symlink,
    mode `0600` или строже;
  - `BACKUP_PASSPHRASE_FILE=/run/backup-secret/backup_passphrase` — путь
    внутри контейнера, куда Compose secret init кладёт файл `0600`.
- `BACKUP_KEY_ID` (`v1`, `v2`, …) связывает объект с ключом; при ротации
  сохранять старые ключи до истечения retention.
- Ключ хранится отдельно от backup (secret manager/KMS), не в том же bucket.
- Проверять decrypt на restore drill; ошибка decrypt — failed drill, не
  «предупреждение».
- Не логировать passphrase, key id вместе с именем объекта и credentials.

## 5. Retention и RPO/RTO

| Политика | Плюсы | Минусы |
|---|---|---|
| 30 daily local + 30 daily off-site | минимальная стоимость, простой drill | RPO до 24 ч; нет месячной истории |
| 30 daily + 12 monthly (рекомендуется) | баланс стоимости и восстановления | нужен lifecycle/object lock |
| 90 daily off-site | больше истории | стоимость ×3; дольше retention drill |
| WAL/PITR + daily | RPO минуты | отдельная инфраструктура, сложный restore |

Текущий код не делает WAL/PITR. Если владельцу нужен RPO <24 часов, это
отдельный проект; daily dump этого не обеспечивает.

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

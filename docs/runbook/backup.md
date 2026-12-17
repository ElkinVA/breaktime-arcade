# Резервное копирование

Нормативная основа: BA-PLAT-4.2 §2.5. Реализация:
`apps/crm/services/backup.py`, `backup_crypto.py`, `backup_remote.py`.
Production не считается готовым только по наличию env-флагов; см.
`production_backup_offsite.md`.

## Проверка нового хранилища до передачи данных

1. Создать отдельный закрытый тестовый бакет с версионированием. Сверить срок
   защиты версий от удаления, шифрование и расходы на хранение. Для проверки
   политики использовать отдельные права чтения и `python manage.py backup_policy_check`.
   Для Yandex Object Storage доступна также [проверка через профиль оператора](production_backup_offsite.md#yandex-cloud).
2. В изолированной среде задать `BACKUP_TARGET_URI=s3://BUCKET/prefix`, регион,
   явный HTTPS-адрес `S3_ENDPOINT` и тестовые `S3_ACCESS_KEY`, `S3_SECRET_KEY`
   через хранилище секретов. Разрешить проверку отсутствия ключа, создание объекта,
   чтение текущей и указанной версии в пределах префикса. Права удаления не нужны.
3. Подставить имя проверяемого бакета вместо BUCKET и выполнить
   `python manage.py backup_storage_probe --confirm-bucket BUCKET`.
   Каждый запуск пишет случайный маркер 64 байта в `prefix/probes/`. Передачи
   данных приложения нет. Команда не удаляет объекты. При ошибке провайдера
   возможна вторая версия. Настроить очистку тестовых версий после срока защиты.
4. Успех требует отказа хранилища при повторном условном PUT, сохранения версии
   и совпадения SHA-256 при скачивании по её идентификатору. При ошибке
   проверить разрешения и поддержку этих операций до выгрузки резервных копий.
   Отдельно испытать шифрование, восстановление БД, журнал транзакций и файлы игр.

[Yandex Object Storage](https://yandex.cloud/ru/docs/storage/s3/api-ref/object/upload)
требует Content-MD5 при блокировке версий по умолчанию. Заголовок передаётся
и при повторе запроса без дополнительных заголовков SHA-256. Сверка целостности
с локальным SHA-256 обязательна для обоих вариантов.

## 1. Полный бэкап

```bash
make backup
```

`manage.py backup_run` выполняет:

1. `pg_dump --format=custom --compress=9` во временный файл;
2. проверку архива через `pg_restore --list` (обрезанный/чужой файл
   отвергается до публикации);
3. при `BACKUP_ENCRYPTION_REQUIRED=True` — потоковое шифрование GnuPG
   AES-256 с обязательным MDC и внешним заголовком `BAENC`:
   `format=1`, `key_id`, `cipher=gpg-aes256`;
4. при настроенном `BACKUP_TARGET_URI` — S3-compatible upload с
   `IfNoneMatch="*"` (не перезаписывать существующий объект) и
   `ChecksumAlgorithm="SHA256"`;
5. проверку удалённого объекта: `ContentLength` + native `ChecksumSHA256`
   либо потоковый read-back с пересчётом SHA-256. Composite checksum
   multipart-объекта не принимается за SHA-256 всего файла;
6. только после всех обязательных шагов partial-файл атомарно
   переименовывается в `ba-<UTC timestamp>-<run UUID>.dump[.enc]`;
7. запись `BackupRun` (`status=success`, размер, SHA-256, путь, remote URI,
   `verified_at`, `meta`) и local retention.

Если обязательный шаг не подтверждён, `BackupRun` получает `status=failed`,
а видимый final-файл не создаётся. Предыдущий подтверждённый бэкап не
удаляется. Passphrase передаётся gpg только через pipe (`--passphrase-fd`),
не через argv/env/лог.

## 2. Режимы

- **dev-lite**: локальный dump; encryption/upload по явным настройкам.
- **staging**: `BACKUP_ENCRYPTION_REQUIRED=True`, upload/restore verification
  по env (по умолчанию local-only). Staging не является production DR.
  Старые plaintext-бэкапы, созданные до включения encryption, readiness
  считает incomplete; нужен новый зашифрованный бэкап.
- **production**: `config/settings/prod.py` принудительно включает
  encryption, upload и restore verification; конфигурация проверяется при
  старте. Флаги не отключаются через `.env`.

Readiness (`/readyz`, `apps/core/health.py`) различает слои:
`backup_local`, `backup_remote`, `backup_restore`. `RUNNING`-запись никогда
не считается бэкапом; зависшие `RUNNING` старше
`BACKUP_RUNNING_STALE_HOURS` переводятся в `failed`.

## 3. Retention

- `BACKUP_RETENTION_DAYS` (по умолчанию 30) — срок локального хранения;
- `BACKUP_MIN_LOCAL_BACKUPS` (по умолчанию 3) — минимальный локальный
  recovery set, который retention не удаляет;
- источник, на который ссылается активный `RUNNING` restore-check,
  защищён от удаления;
- удалённые объекты retention приложения не удаляет: для bucket нужна
  отдельная lifecycle-политика провайдера и object lock. Неудачный upload
  не удаляет локальную копию.
- если процесс упал после подтверждённого upload, но до локального commit
  point, remote-объект может остаться без `BackupRun` (orphan). Ключ
  уникален и не перезаписывается; orphan ищется по префиксу/`ListObjects`
  и удаляется вручную или lifecycle-политикой bucket. Приложение не
  удаляет remote-объекты автоматически.

## 4. Ограничения

- Выгрузка WAL рабочего кластера не настроена. Без неё RPO ограничен интервалом полных копий. Тренировка PITR описана в `restore.md`.
- Multipart upload не выполняется: объект больше
  `S3_MAX_SINGLE_PUT_BYTES` (5 GB; 5 000 000 000 bytes) завершается fail-closed, пока не
  согласован отдельный multipart-дизайн. Это исключает неуправляемые
  incomplete multipart uploads.
- Реальный провайдер/S3 bucket не подключён; проверка выполнена на
  локальном S3-совместимом MinIO.
- Production backup status остаётся **BLOCKED** до owner-решений:
  провайдер/регион/bucket, credentials, retention/object lock, restore
  drill. Подробности — `production_backup_offsite.md`.

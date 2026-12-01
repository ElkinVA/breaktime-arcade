# Резервное копирование

Нормативная основа: BA-PLAT-4.2 §2.5. Реализованы полный `pg_dump`,
шифрование at rest, проверка PostgreSQL archive, абстракция off-site доставки
и fail-closed readiness. Реальный внешний target, WAL/PITR, immutable storage
и production restore drill остаются заблокированы параметрами владельца
(`ARCADE-BACKUP-TARGET-001`).

## 1. Ручной бэкап

```bash
make backup
```

`run_full_backup` выполняет:

1. `pg_dump --format=custom --compress=9` во временный каталог `0700`;
2. проверку, что результат читается `pg_restore --list` (обрезанный/битый dump
   не становится бэкапом);
3. шифрование GnuPG symmetric AES-256 + обязательный MDC, потоково, во
   временный `.<name>.partial`-файл;
4. SHA-256/size и fsync артефакта;
5. при настроенном target — upload с conditional put и проверкой
   размера/hash/checksum;
6. только после всех шагов — атомарное переименование в `ba-<UTC>-<id>.dump.enc`
   и запись `BackupRun(status=success)`;
7. ротацию локальных файлов старше `BACKUP_RETENTION_DAYS`.

При любом сбое: `BackupRun(status=failed)`, partial/final-файл удаляется,
предыдущая подтверждённая копия не трогается, `remote_uri` не выставляется.
`RUNNING`-запись, оставшаяся после аварии, по истечении
`BACKUP_RUNNING_STALE_HOURS` переводится в `failed` и никогда не считается
бэкапом.

`BACKUP_ENCRYPTION_REQUIRED`/`BACKUP_UPLOAD_REQUIRED` включают fail-closed.
Production задаёт оба значения жёстко и не позволяет выключить их через
скопированный `.env`. `BACKUP_DIR` не должен быть symlink или каталогом,
доступным на запись группе/другим.

## 2. Формат артефакта и ключи

```
BAENC
format=1
key_id=<несекретная метка>
cipher=gpg-aes256

<ciphertext>
```

- `key_id` — несекретная метка (`BACKUP_KEY_ID`, по умолчанию `v1`), а не
  ключ и не его hash. Она записывается в заголовок и `BackupRun.meta`.
- Парольная фраза берётся из `BACKUP_PASSPHRASE` или
  `BACKUP_PASSPHRASE_FILE` (обычный файл, режим не шире `0600`,
  `O_NOFOLLOW`). Она передаётся gpg через pipe/passphrase-fd, не в argv/env,
  и не попадает в логи, `BackupRun.error_message`, runbook или Git.
- GnuPG проверяет MDC/authentication tag; повреждённый ciphertext,
  неверная фраза, неизвестный `key_id` и неизвестная версия формата дают
  явный fail. Расшифрованный временный dump удаляется.
- Ротация: оператор выпускает новый `BACKUP_KEY_ID` и новую passphrase,
  создаёт новые бэкапы; для восстановления старой копии нужно временно
  указать её `key_id` и соответствующую passphrase. Материал ключа и
  custody/rotation procedure — решение владельца, KMS не подключён.
- Ранние локальные raw-GPG артефакты без заголовка `BAENC` остаются
  восстановимыми только через явный `restore_backup --file`: такой файл
  распознаётся как legacy, `key_id` для него не проверяется, но SHA-256
  артефакта, GnuPG MDC и `pg_restore --list` обязательны. Readiness и
  автоматический выбор бэкапа по-прежнему требуют `BAENC` v1.

## 3. Off-site abstraction

`BackupTarget` покрывает `upload`, `head`, `verify`, `download`. S3-совместимая
реализация:

- использует `BACKUP_TARGET_URI=s3://bucket/prefix` и существующие `S3_*`;
- не перезаписывает существующий объект (preflight + `IfNoneMatch="*"`);
- вызывает `head_object(..., ChecksumMode="ENABLED")`, подтверждает
  `ContentLength` и сверяет `ChecksumSHA256` с локальным ciphertext;
  `ContentLength` сам по себе не является integrity-доказательством, а при
  обязательном upload отсутствие подтверждённой checksum — fail;
- скачивает объект потоково и проверяет ожидаемые size/SHA-256;
- возвращает URI без credentials/query и не логирует ошибки провайдера с
  подписанными URL/секретами.

Повторный запуск создаёт новый объект: имя содержит полный UUID `BackupRun`,
поэтому две попытки в одну секунду не перезаписывают друг друга. Неудачный
upload не удаляет предыдущую подтверждённую копию. Реальный
provider/bucket/region/credentials не подключены — это
`ARCADE-BACKUP-TARGET-001`.

## 4. Readiness

`/readyz` при `BA_BACKUP_CHECK_ENABLED=True` различает:

- `backup_local` — артефакт существует, не пуст, hash совпадает (hash
  перепроверяется не чаще `BACKUP_READINESS_HASH_TTL_SECONDS`);
- `backup_remote` — target настроен, объект подтверждён и проверен не позднее
  `BACKUP_VERIFY_MAX_AGE_HOURS`;
- `backup_restore` — есть успешный restore для этого бэкапа не старше
  `BACKUP_VERIFY_MAX_AGE_HOURS`. При одновременных
  `BACKUP_UPLOAD_REQUIRED=True` и `BACKUP_REQUIRE_RESTORE_VERIFICATION=True`
  засчитывается только restore **из off-site объекта**: запись должна иметь
  `restore_source="remote"`, `backup_run_id` текущего backup,
  `remote_key`, совпадающий с `meta.remote.key`, и `verified_at`
  допустимого возраста. Все три URI обязательны, непусты и совпадают
  побайтово: `last.remote_uri == last.meta.remote.uri ==
  restore.meta.remote_uri`; отсутствие любого значения — `missing`,
  расхождение — `wrong_copy`, и readiness остаётся `degraded`. Локальный
  restore-check не закрывает production
  remote-restore gate (статус `local_only`/`missing`); в local-only
  dev/staging режиме локальный restore-check по-прежнему допустим.
- `backup` — общий статус (`ok`/`degraded`).

Production жёстко требует encryption, off-site target и restore verification;
startup падает с `ImproperlyConfigured`, если target/passphrase/key ID/
безопасный URI не заданы. `backup=missing` в production не бывает `ready`.
Dev/staging без target используют явный local-only режим.

## 5. Логи и секреты

`BackupRun.error_message` и логи классифицируют ошибки без passphrase,
пароля БД, `DATABASE_URL`, S3 access/secret key и signed URL. Дочерние
`pg_dump`/`pg_restore`/`gpg` получают минимальное окружение; gpg — passphrase
только через fd. Не выводить содержимое `.env`, ключей и дампов.

## 6. Ограничения

- Реальный S3 target, регион, credentials, passphrase custody, retention,
  immutability и restore-drill window не предоставлены владельцем.
- Local-only и test-fake upload не эквивалентны реальному off-site roundtrip.
- WAL/PITR, immutable/object-lock storage, media/package sync и удалённая
  ротация не реализованы.
- Старые plaintext-дампы до этого пакета автоматически не удаляются и не
  шифруются: это данные, требующие решения владельца.
- GnuPG обязателен в runtime-образе; его отсутствие — fail-closed.

# Проверка и восстановление БД

Нормативная основа: BA-PLAT-4.2 §2.5. Реализованы проверка последнего
зашифрованного дампа в фиксированную `ba_restore_check` и безопасное
восстановление локального или off-site артефакта в явно указанную новую БД.
PITR и реальный внешний S3 target остаются ограничениями
(`ARCADE-BACKUP-TARGET-001`).

## 1. Быстрая проверка последнего бэкапа

```bash
make backup
make restore-check
```

`restore_check` (`run_restore_check`):

1. берёт последний **завершённый** `BackupRun(type=full)` (или явный файл с
   непустым `sha256`); незавершённые encryption/upload-шаги не считаются
   готовыми;
2. проверяет наличие, размер и SHA-256 ciphertext до любых операций с БД;
3. читает `BAENC`-заголовок, проверяет версию формата и `key_id`, расшифровывает
   GnuPG с проверкой MDC, сверяет `plaintext_sha256`, удаляет расшифрованную
   копию;
4. проверяет, что plaintext читается `pg_restore --list`, **до** DROP/CREATE;
5. пересоздаёт только фиксированную `ba_restore_check`;
6. выполняет `pg_restore --no-owner --no-privileges --exit-on-error`;
7. проверяет таблицы, обязательные таблицы и непустоту `django_migrations`;
8. сохраняет `verified_at` и метаданные только при успехе; ошибка очистки
   временной БД не маскируется.

Параллельные запуски сериализуются session-level advisory lock PostgreSQL;
второй процесс получает явный failed и не трогает `ba_restore_check`.

## 2. Восстановление локального или off-site артефакта

```bash
TARGET_DB=ba_restore_manual /app/infra/scripts/restore.sh --file /path/to/backup.dump.enc
TARGET_DB=ba_restore_manual /app/infra/scripts/restore.sh --remote-key s3-prefix/ba-...dump.enc
```

`restore.sh` вызывает `manage.py restore_backup`:

- `TARGET_DB` обязателен; рабочая БД, `postgres`, `template0/1` и
  недопустимые идентификаторы запрещены;
- для произвольной цели БД должна отсутствовать — destructive replace
  production DB не выполняется автоматически;
- `--remote-key` ищет подтверждённый `BackupRun` с таким remote key,
  скачивает объект через storage abstraction и проверяет size/SHA-256;
  успешная запись сохраняет `restore_source="remote"`, `remote_key`,
  `remote_uri` и `backup_run_id`. Именно такая запись (а не локальный
  restore-check) требуется для production readiness при обязательных
  off-site и restore-verification флагах; `remote_uri` должен быть непустым
  и точно совпадать с URI текущего backup;
- passphrase читается только из `BACKUP_PASSPHRASE`/`BACKUP_PASSPHRASE_FILE`
  внутри процесса и не передаётся в argv;
- явный `--file` с ранним raw-GPG артефактом без заголовка `BAENC`
  поддерживается как legacy: `key_id` не проверяется, но SHA-256 файла,
  GnuPG MDC и `pg_restore --list` обязательны. Автоматический выбор и
  readiness legacy-копии не учитывают. Локальный restore записывает
  `restore_source="local"` и не закрывает remote-restore gate.

Успешный restore оставляет целевую БД для ручной проверки; удалить её можно
`--drop-target` только после проверки. При ошибке команда завершается
ненулевым кодом, `BackupRun(status=failed)` содержит безопасное сообщение.

## 3. Что проверяет автоматический roundtrip

`tests/integration/test_backup_roundtrip.py` на disposable PostgreSQL:

1. создаёт известные записи (`Genre`, `User`);
2. делает реальный `pg_dump`, шифрует GnuPG и загружает через test fake;
3. скачивает объект обратно, расшифровывает и восстанавливает в новую БД;
4. проверяет таблицы/миграции и конкретные значения записей, а не только
   количество таблиц.

Test fake не является реальным off-site provider. Реальный внешний roundtrip
не проверен и требует `ARCADE-BACKUP-TARGET-001`.

## 4. Disaster recovery вручную

1. Получить от владельца target URI, passphrase и `key_id` нужной копии;
2. выбрать **новую** БД, не рабочую;
3. выполнить `restore.sh` с `--remote-key` или локальным `--file`;
4. проверить таблицы, миграции и ключевые данные;
5. переключение production DB, остановка записи и удаление старых данных —
   только по отдельному решению владельца; скрипт этого не делает.

## 5. Ограничения

- Реальный S3 скачать/восстановить нельзя без owner target/credentials.
- WAL/PITR, RPO ≤15 мин и RTO ≤4 ч не реализованы.
- Media/package/секреты не входят в dump и восстанавливаются отдельно.
- Immutable storage и автоматическая ротация remote copies не настроены.
- Проверка restore на staging/production требует отдельного согласования.

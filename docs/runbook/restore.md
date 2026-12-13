# Проверка и восстановление БД

Нормативная основа: BA-PLAT-4.2 §2.5. Реализация:
`apps/crm/services/backup.py`, `apps/crm/management/commands/restore_backup.py`,
`infra/scripts/restore.sh`. Production restore требует owner-согласования;
скрипт не восстанавливает рабочую БД автоматически.

## 1. Проверка последнего локального бэкапа

```bash
make backup
make restore-check
```

`restore_check`:

1. находит последний успешный `BackupRun(type=full)` или явный `--file` с
   записью `BackupRun` и непустым `sha256`; свежесть remote-объекта и
   наличие restore-drill evidence не являются условием восстановления —
   локальная копия должна работать при недоступном S3;
2. отклоняет отсутствующий, пустой (0 байт) или недоступный артефакт;
3. сверяет SHA-256 до и после `pg_restore`;
4. для зашифрованного артефакта читает `BAENC` header, проверяет версию
   формата и key ID, расшифровывает GnuPG в приватный временный каталог и
   сверяет `plaintext_sha256` из метаданных; при
   `BACKUP_ENCRYPTION_REQUIRED=True` незашифрованный артефакт отвергается;
5. проверяет `pg_restore --list` до работы с БД;
6. создаёт отдельную БД `ba_restore_check` и выполняет
   `pg_restore --no-owner --no-privileges --exit-on-error`;
7. проверяет наличие таблиц, обязательных таблиц и непустой
   `django_migrations`;
8. сохраняет `BackupRun(type=restore_check, status=success, verified_at)` и
   метаданные (`backup_run_id`, `restore_source`, `remote_key/uri`,
   `table_count`, `migration_count`);
9. удаляет временную БД; при ошибке очистки прогон считается failed, а не
   успешным.

Параллельные запуски сериализуются session-level advisory lock PostgreSQL
(`pg_try_advisory_lock`). Второй процесс не трогает `ba_restore_check` и
завершается `status=failed`.

**Production readiness:** автоматический `restore_check` восстанавливает
локальную копию (`restore_source=local`) и не является off-site evidence.
Пока не выполнен явный `restore_backup --remote-key`, production
`/readyz` намеренно остаётся `backup_restore=degraded` (503). Планового
remote-restore задания нет; владелец/оператор выполняет remote drill
вручную не реже `BACKUP_RESTORE_MAX_AGE_HOURS` (по умолчанию 90 дней) и
фиксирует результат в `BackupRun`. Если S3 недоступен, локальный restore
из явного `--file` остаётся доступен и не требует свежего remote
verification.

## 2. Восстановление из off-site

```bash
TARGET_DB=ba_restore_manual /app/infra/scripts/restore.sh \
  --remote-key backups/ba-20261212T061554Z-<run>.dump.enc
```

Или внутри контейнера:

```bash
python manage.py restore_backup \
  --remote-key backups/ba-...dump.enc \
  --target-db ba_restore_manual
```

Порядок:

1. по `remote_key` находится `BackupRun` и проверяются его remote-метаданные
   (URI, размер, SHA-256, подтверждённая целостность);
2. объект потоково скачивается в приватный временный каталог с проверкой
   ожидаемого размера и SHA-256;
3. выполняются проверки формата/key ID, расшифровка, `pg_restore --list`,
   создание **новой** БД, restore и проверки таблиц/миграций;
4. временные файлы удаляются; target DB по умолчанию **сохраняется**
   (`drop_after=False`) для ручной проверки/evidence. С `--drop-target` она
   удаляется только после успешного restore и проверок; при ошибке очистки
   прогон становится failed, а не success. Основная БД не изменяется.

`--target-db` обязателен. Рабочая БД, `postgres`, `template0/template1` и
`ba_restore_check` (для произвольной цели) запрещены. Для не-служебной цели
БД должна отсутствовать: destructive replace не выполняется. Имя
проверяется по `^[a-z][a-z0-9_]{0,62}$`.

Если restore упал после `CREATE DATABASE`, target может остаться частично
восстановленной. Повторный запуск требует ручного удаления только этой
target:

```bash
psql -h db -U ba -d postgres -c 'DROP DATABASE IF EXISTS "ba_restore_manual" WITH (FORCE);'
```

Перед `DROP` убедиться, что имя не совпадает с рабочей БД, `postgres`,
`template0/template1` или `ba_restore_check`. Автоматического удаления
target при ошибке нет.

## 3. Ротация ключа

Старые артефакты остаются читаемыми, пока доступны старый key ID и его
passphrase. Штатный путь — явный одноразовый запуск с настройками старого
ключа (не менять постоянный production env):

```bash
BACKUP_KEY_ID=v1 \
BACKUP_PASSPHRASE_FILE=/run/backup-secret/backup_passphrase_v1 \
python manage.py restore_backup --file /path/to/old.dump.enc \
  --target-db ba_restore_old_key
```

Для legacy raw-GPG артефактов без `BAENC` заголовка предусмотрен явный
opt-in при restore (`allow_legacy=True`); readiness такие артефакты не
считает production-бэкапом. После истечения retention старые ключи можно
вывести из эксплуатации.

## 4. Ограничения

- Restore проверяет структуру и наличие данных, но не выполняет полный
  application-level smoke на всех сценариях.
- WAL/PITR не реализованы.
- Восстановление на staging/production или поверх существующих данных
  требует отдельного согласования владельца и предварительного бэкапа.
- `restore.sh` не принимает passphrase в argv: используются только
  `BACKUP_PASSPHRASE`/`BACKUP_PASSPHRASE_FILE` процесса.

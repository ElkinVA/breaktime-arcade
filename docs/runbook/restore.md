# Проверка и восстановление БД

Нормативная основа: BA-PLAT-4.2 §2.5. Реализована проверка последнего
полного (в том числе зашифрованного) дампа в отдельную БД. Полноценный
production restore, PITR и восстановление из внешнего S3 остаются
ограничениями (`ARCADE-BACKUP-TARGET-001`).

## 1. Проверка последнего бэкапа

```bash
make backup
make restore-check
```

`restore-check` / `infra/scripts/restore.sh`:

1. находит последний **завершённый** `BackupRun(type=full)` (или явный
   `--file`, для которого есть запись с непустым `sha256`); незавершённые
   encryption/upload-шаги и отсутствующий файл не считаются готовыми;
2. отклоняет отсутствующий, пустой (0 байт) или недоступный артефакт;
3. сверяет SHA-256 ciphertext с `BackupRun.sha256` **до** любых операций с
   БД и повторно после `pg_restore`;
4. для `.dump.enc` расшифровывает GnuPG в приватный временный файл,
   проверяет `plaintext_sha256` из `meta` и удаляет расшифрованную копию
   после проверки; отсутствие/неверная passphrase или повреждённый ciphertext
   дают failed, а не частичный restore;
5. создаёт отдельную БД `ba_restore_check` (`DROP ... WITH (FORCE)` для
   зависших подключений);
6. выполняет `pg_restore --no-owner --no-privileges --exit-on-error` и
   проверяет exit code каждой команды;
7. проверяет наличие таблиц, обязательных таблиц (`django_migrations`,
   `accounts_user/profile`, `catalog_game`, `catalog_game_version/translation`,
   `gameplay_session/result`, `gameplay_leaderboard_entry`, `crm_backup_run`)
   и непустоту `django_migrations`;
8. сохраняет в `BackupRun.meta` путь, id полного прогона, ciphertext SHA-256,
   `encrypted`/`decrypted_sha256` (для зашифрованного дампа), `table_count`,
   `required_tables`, `migration_count`;
9. удаляет `ba_restore_check` (best-effort) и сохраняет
   `BackupRun(type=restore_check)` и `verified_at` только при успехе.

Параллельные запуски сериализуются session-level advisory lock PostgreSQL
(`pg_try_advisory_lock`). Второй процесс не трогает `ba_restore_check` и
завершается с `BackupRun(status=failed)`.

Успех означает структурную проверку восстановления, а не проверку
целостности всех данных: пустой по содержимому, но структурно корректный
дамп пройдёт.

## 2. Запуск через контейнер

```bash
docker compose -f compose.yml -f compose.dev-lite.yml exec -T web \
  /app/infra/scripts/restore.sh
```

`restore.sh` — тонкая безопасная обёртка над `manage.py restore_check`; она
не принимает passphrase в argv и не перезаписывает рабочую БД. Для
зашифрованного дампа контейнер должен получить `BACKUP_PASSPHRASE` или
`BACKUP_PASSPHRASE_FILE` из своего окружения.

## 3. Ручное восстановление в отдельную БД

Для расследования можно расшифровать копию и использовать `pg_restore` в
**новую** БД, не перезаписывая `ba`. Секрет не передавать в argv:

```bash
# только в контролируемом окружении; не выполнять на рабочей БД
pg_restore -h db -U ba -d ba_restore_manual --no-owner --no-privileges \
  /path/to/decrypted.dump
```

После проверки временную БД удалить только по согласованию. Не выполнять
`DROP DATABASE ba` и не использовать `--clean` на рабочей БД.

## 4. Ограничения

- `restore.sh` восстанавливает только локальный PostgreSQL dump в
  `ba_restore_check`, не media/секреты/всё окружение.
- Скачивание ciphertext из внешнего S3 и production restore не реализованы;
  target/passphrase/region/RPO/RTO остаются за владельцем.
- WAL/PITR и immutable storage не настроены.
- Проверка restore требует отдельного согласования, если затрагивает
  staging/production или существующие данные.

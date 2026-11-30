# Резервное копирование

Нормативная основа: BA-PLAT-4.2 §2.5. Реализованы полный `pg_dump`,
шифрование at rest и абстракция S3-совместимой доставки. Реальный внешний
target, WAL/PITR, immutable storage и ежемесячный restore drill остаются
заблокированы параметрами владельца (`ARCADE-BACKUP-TARGET-001`) и не
считаются production DR.

## 1. Ручной бэкап

```bash
make backup
```

Команда запускает профиль `backup` и `python manage.py backup_run`:

- `pg_dump --format=custom --compress=9` во временный каталог `0700`;
- при заданной `BACKUP_PASSPHRASE`/`BACKUP_PASSPHRASE_FILE` — шифрование
  GnuPG symmetric AES-256 (MDC integrity) в `ba-<UTC>.dump.enc`; plaintext
  удаляется после успешного шифрования;
- без passphrase — `ba-<UTC>.dump` только если encryption не обязательна;
- SHA-256 и size записываются в `BackupRun`; файл получает режим `0600`;
- при заданной `BACKUP_TARGET_URI=s3://bucket/prefix` — загрузка ciphertext
  через boto3 с `ChecksumAlgorithm=SHA256`, проверка `ContentLength` и
  обязательная сверка `ChecksumSHA256`;
- `BACKUP_COMMAND_TIMEOUT_SECONDS` (по умолчанию 3600) ограничивает
  зависшие `pg_dump`/`pg_restore`/`gpg`, чтобы worker не ждал бесконечно;
- ротация локальных файлов старше `BACKUP_RETENTION_DAYS`.

`BACKUP_ENCRYPTION_REQUIRED`/`BACKUP_UPLOAD_REQUIRED` включают fail-closed:
production задаёт оба значения жёстко, поэтому отсутствие passphrase или
target — failed-прогон, а не локальный «успех». В dev/staging upload может
быть выключен до получения внешнего target; staging всё равно требует
шифрование.

`BACKUP_DIR` не должен быть symbolic link или каталогом, доступным на
запись группе/другим; иначе прогон fail-closed.

Парольная фраза:

- передаётся gpg только через stdin, не через argv/env;
- `BACKUP_PASSPHRASE_FILE`, если используется, должен быть обычным файлом с
  режимом `0600` или строже;
- не выводится в логи, `BackupRun.error_message` и runbook.

Не выводить содержимое `.env`, пароль БД, passphrase или S3 credentials.
`pg_dump` использует `DATABASE_URL`/`POSTGRES_*` из окружения.

## 2. Проверка наличия и целостности

Внутри `web`:

```bash
docker compose -f compose.yml -f compose.dev-lite.yml exec -T web \
  python manage.py shell -c "from apps.crm.models.backup import BackupRun; print(list(BackupRun.objects.filter(type='full').order_by('-started_at').values('status','size_bytes','sha256','file_path','remote_uri'))[:5])"
```

Ожидается успешная запись с непустыми `size_bytes`, `sha256`, `file_path`;
для production — также `remote_uri` и `meta.encrypted=true`.
`/readyz` возвращает 503, если последний завершённый бэкап отсутствует,
старше `BA_BACKUP_STALE_HOURS`, файл физически отсутствует или не выполнены
обязательные encryption/upload шаги.

## 3. Восстановление

```bash
make restore-check
# или напрямую в контейнере:
docker compose -f compose.yml -f compose.dev-lite.yml exec -T web \
  /app/infra/scripts/restore.sh
```

Скрипт безопасно восстанавливает только в отдельную БД `ba_restore_check` и
не перезаписывает рабочую БД. Подробности — в `restore.md`.

## 4. Ограничения

- Реальный S3 target, регион, credentials, passphrase custody, retention и
  окно restore drill не предоставлены владельцем.
- `make backup` не доказывает доставку, пока `BACKUP_TARGET_URI` пуст;
  production без target и passphrase намеренно fail-closed.
- WAL-архив/PITR, immutable/object-lock storage, синхронизация медиа и
  удалённая ротация не реализованы.
- `restore.sh` восстанавливает локальный ciphertext в `ba_restore_check`,
  а не скачивает объект из S3 и не заменяет production database.
- Старые plaintext-дампы, созданные до этого пакета, автоматически не
  удаляются и не шифруются: это данные, требующие отдельного решения владельца.
- GnuPG входит в runtime-образ; его отсутствие делает encryption/decryption
  fail-closed.

#!/usr/bin/env bash
# restore.sh — безопасное восстановление бэкапа в явно указанную новую БД.
#
# Usage:
#   TARGET_DB=ba_restore_manual /app/infra/scripts/restore.sh [--file PATH]
#   TARGET_DB=ba_restore_manual /app/infra/scripts/restore.sh --remote-key KEY
#
# TARGET_DB обязателен. Рабочая БД, postgres и template-базы запрещены.
# Passphrase читается только из BACKUP_PASSPHRASE/BACKUP_PASSPHRASE_FILE
# внутри процесса; в argv не передаётся. Для production off-site restore
# target должен быть настроен (ARCADE-BACKUP-TARGET-001).
set -euo pipefail
cd /app

TARGET_DB="${TARGET_DB:-}"
if [ -z "$TARGET_DB" ]; then
    echo "FAIL: TARGET_DB обязателен (явно указанная новая/пустая БД)" >&2
    exit 2
fi

exec python manage.py restore_backup --target-db "$TARGET_DB" "$@"

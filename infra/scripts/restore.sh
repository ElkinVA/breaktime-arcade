#!/usr/bin/env bash
# restore.sh — безопасная обёртка проверки/восстановления бэкапа (§2.5).
#
# Восстанавливает дамп только в отдельную БД ba_restore_check и проверяет
# структуру; рабочая БД не перезаписывается. Для зашифрованного .dump.enc
# использует BACKUP_PASSPHRASE / BACKUP_PASSPHRASE_FILE из окружения
# контейнера; секрет не передаётся в argv.
set -euo pipefail
cd /app
exec python manage.py restore_check "$@"

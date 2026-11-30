# ARCADE-BACKUP-OFFSITE-001 — encrypted backup / restore readiness

**Дата:** 2026-11-30
**Статус:** **IMPLEMENTED (technical code portion); not production-ready; not
owner-accepted.** Production off-site delivery and DR remain BLOCKED on
`ARCADE-BACKUP-TARGET-001`.
**Нормативная основа:** BA-PLAT-4.2 §2.5; BA-ENV-1.1.

## 1. Что реализовано

- Полный `pg_dump --format=custom --compress=9` выполняется во временный
  каталог `0700`; plaintext не остаётся после успешного шифрования.
- Шифрование at rest: GnuPG symmetric AES-256 с integrity-protected MDC.
  GnuPG уже входит в runtime-образ (используется при установке PostgreSQL
  client). Самописная криптографическая схема не применяется.
- Парольная фраза берётся из `BACKUP_PASSPHRASE` или
  `BACKUP_PASSPHRASE_FILE`; файл должен быть обычным и иметь режим не шире
  `0600`; значение передаётся gpg только через stdin. Оно не попадает в
  argv, env дочернего процесса, логи, `BackupRun.error_message` или runbook.
- `BackupRun.sha256`/`size_bytes`/`file_path` описывают именно сохранённый
  артефакт (ciphertext). `meta` содержит `encrypted`, `cipher`,
  `plaintext_sha256`, `plaintext_size_bytes`; для upload — `remote` с URI,
  bucket/key, size, hash и признаком проверенной S3 checksum.
- Абстракция `BackupTarget` и `S3BackupTarget`: `s3://bucket/prefix`,
  boto3-клиент из существующих `S3_ENDPOINT/REGION/ACCESS_KEY/SECRET_KEY`,
  `put_object` + `head_object`, обязательная проверка `ContentLength` и
  сверка `ChecksumSHA256`; при `BACKUP_UPLOAD_REQUIRED` отсутствие
  подтверждённой checksum переводит прогон в failed. Credentials не
  логируются.
- Fail-closed:
  - production жёстко требует encryption и upload (`prod.py`), а не
    доверяет копии `.env`;
  - missing passphrase/target, пустой dump, пустой/отсутствующий результат
    шифрования, upload failure, size/hash mismatch → `BackupRun(status=failed)`;
  - `/readyz` учитывает только завершённый бэкап с существующим непустым
    артефактом и обязательными encryption/upload-шагами;
  - stale/missing/incomplete backup → `503`.
- `run_restore_check`:
  - проверяет ciphertext SHA-256 до и после restore;
  - расшифровывает `.dump.enc` в приватный temporary-файл, сверяет
    `plaintext_sha256`, удаляет расшифрованную копию в `finally`;
  - отсутствие/неверная passphrase, повреждённый ciphertext или пустой
    plaintext → failed без запуска restore;
  - восстанавливает только в `ba_restore_check`, не перезаписывает рабочую БД;
  - сериализуется advisory lock.
- `infra/scripts/restore.sh` теперь непустой и является безопасной
  обёрткой `manage.py restore_check`; секрет в argv не передаётся.

## 2. Изменённые файлы

- `apps/crm/services/backup.py` — encrypt/upload/restore flow, completion
  semantics, fail-closed validation.
- `apps/crm/services/backup_crypto.py` — GnuPG AES-256/MDC, passphrase
  handling.
- `apps/crm/services/backup_remote.py` — upload abstraction and S3 target.
- `config/settings/base.py`, `prod.py`, `staging.py` — backup settings;
  production requirements are not env-overridable.
- `infra/scripts/restore.sh` — real wrapper.
- `.env.example`, `.env.staging.example`, `mypy.ini`.
- `tests/unit/test_backup_offsite.py`, `tests/unit/test_quality_002_backup.py`.
- `docs/runbook/backup.md`, `docs/runbook/restore.md`.

## 3. Фактические проверки

### Targeted tests

`tests/unit/test_backup_offsite.py` + `tests/unit/test_quality_002_backup.py`:
**42 passed, 0 failed** (fresh invocation, web container).

Full fresh-DB gate (`make test-fresh`): **1506 passed, 21 skipped, 1 warning, exit 0, 1302.79 s**.

Покрыто: encryption roundtrip, plaintext absent, missing passphrase,
missing required target, upload success/failure, S3 size/checksum
verification, corrupted ciphertext, wrong passphrase, restart/restore
roundtrip, missing artifact readiness, passphrase file mode, no secret in
logs/argv, `restore.sh` non-empty/executable, existing backup/restore
regressions.

### Live dev evidence

- `python manage.py backup_run` via source-mounted `web`:
  - `status=success`, `encrypted=True`, `remote=False`;
  - artifact `/app/var/backups/ba-20261129T234923Z.dump.enc`, mode `0600`,
    size **364706**; plaintext size **543824**;
  - new plaintext `.dump` not created for this run.
- `python manage.py restore_check` — **success**, `verified_at`
  `2026-11-29 23:50:04 UTC`.
- `/app/infra/scripts/restore.sh` — **success**, `verified_at`
  `2026-11-29 23:50:31 UTC`.
- `make backup` through the source-mounted `backup` profile — **success**;
  final artifact size **365282**, `encrypted=True`, `remote=False`; final
  `make restore-check` — **success**, `verified_at`
  `2026-11-30 00:19:52 UTC`. (An earlier run produced 365050 bytes and
  restored successfully at `00:01:19 UTC`.)
- `https://portal.test:8443/readyz` and `127.0.0.1:8000/readyz` — `ready`,
  `backup: ok`.

The live run used the source-mounted `web` container and source-mounted
`backup`/`restore-check` dev services; the separately built runtime image was
not rebuilt for this package. This is explicitly not a claim that an old
image already contains the change.

### Static gates

- `ruff check` and `ruff format --check` on the full project: **563 files,
  clean**.
- `mypy`: **416 source files, clean** (boto3 import stubs configured as
  ignored).
- JS: `node --check` clean; **47/47 JS tests passed**.
- `makemigrations --check --dry-run`: no changes.

## 4. Независимые проверки

- `code-reviewer` (text-only, read-only): **VERDICT accept**, 8 minor findings.
  No blockers/majors. Fixed before closeout: PostgreSQL children no longer
  inherit backup secrets; partial gpg output is removed; command timeouts and
  stdin isolation added; unexpected restore-check exceptions now finish the
  run as failed. Remaining minor: no re-hash on every `/readyz`, same-second
  filename collision, untracked root file (preserved, not committed).
- `security-auditor` (text-only, read-only): **AUDIT accept**, with two major
  findings to fix before any production/staging DR claim. Fixed: advisory lock
  now uses one held cursor/session across acquire→work→unlock (pool-safe);
  restore-check refuses to run when the configured working DB is named
  `ba_restore_check`; child process environments are minimal allowlists;
  pre-created symlink/output-directory checks; `ChecksumAlgorithm=SHA256` and
  required checksum for mandatory upload; `--force-mdc`; HTTPS-only
  `S3_ENDPOINT` outside DEBUG; passphrase file opened with `O_NOFOLLOW`;
  unexpected restore exceptions fail closed. Residual: `/readyz` does not
  re-hash every artifact, 25 h alert threshold differs from 48 h readiness
  threshold, no real S3 provider, and old plaintext dev dumps remain.

## 5. Не проверено / ограничения

- **No real external storage target**: no S3 endpoint/bucket/region/
  credentials, no remote delivery, no download-from-remote, no
  immutable/object-lock retention and no restore from the external copy.
- **No passphrase custody/rotation procedure exercised by the owner**; dev
  passphrase is generated locally.
- No WAL/PITR, RPO ≤15 min or RTO ≤4 h evidence; no media/package sync; no
  monthly restore drill.
- `restore.sh` restores a local dump only into `ba_restore_check`; it does not
  replace the productive database and does not fetch from S3.
- Legacy plaintext dumps created before this package remain in dev; they were
  not deleted or automatically encrypted because they are data.
- GnuPG is a runtime prerequisite; a missing binary fails closed.
- No production/staging deployment or browser E2E was run.
- Clean full fresh-DB gate was green (**1506 passed, 21 skipped, exit 0,
  1302.79 s**); production readiness still requires the owner target and a
  successful external restore drill.

## 6. Следующий шаг

Owner must provide `ARCADE-BACKUP-TARGET-001` parameters: target URI/bucket,
region/endpoint, credentials or workload identity, passphrase custody and
rotation, retention/immutability, RPO/RTO and restore-drill window. Only then
can remote delivery and restore from off-site storage be verified. WAL/PITR
and immutable storage remain separate P0 DR work.

## 7. Продолжение 2026-11-30 (resume)

- Добавлен versioned `BAENC` v1 header с несекретным `key_id`; GnuPG
  encrypt/decrypt потоковые через stdin/stdout, passphrase — через pipe
  (passphrase-fd), не в argv/env/файлах. Неизвестный key ID/версия,
  повреждённый tag и неверная фраза fail-closed; расшифрованный dump
  удаляется.
- `run_full_backup` проверяет `pg_restore --list` до шифрования, пишет
  приватный partial-артефакт, fsync-ит его и публикует final имя только после
  успешного upload/проверки; при сбое partial/final удаляются, предыдущая
  копия сохраняется. Stale `RUNNING` переводится в failed.
- `BackupTarget` расширен `head/verify/download`; S3 upload не перезаписывает
  существующий key (`IfNoneMatch="*"`), проверяет size/ChecksumSHA256,
  download сверяет ожидаемые size/SHA-256. URI не содержит credentials/query.
- `/readyz` различает local/remote/restore слои; production startup требует
  target/passphrase/безопасный URI и не позволяет выключить проверку через
  скопированный `.env`. `backup=missing` не ready.
- `restore.sh` вызывает `restore_backup` с обязательным `TARGET_DB`; рабочая
  БД/`postgres`/template запрещены, произвольная существующая цель не
  перезаписывается; перед DROP/CREATE выполняется `pg_restore --list`;
  поддержан `--remote-key` через storage abstraction.
- Реальный disposable-PostgreSQL roundtrip: pg_dump → GnuPG → test-fake
  upload → download → restore в новую БД → проверка конкретных `Genre`/`User`
  записей. Test fake не является production off-site storage.
- Проверки: **111 targeted backup/core tests passed** (включая реальный
  disposable-PostgreSQL roundtrip с известными записями), full fresh-DB gate
  **1523 passed, 11 skipped, 0 failed**, ruff/format 568 files, mypy 418,
  makemigrations no changes, Docker build с build-time `collectstatic` прошёл.
- Остаются BLOCKED: реальный target/provider/credentials, passphrase custody
  и rotation procedure владельца, immutable/retention, WAL/PITR, реальный
  внешний restore drill, RPO/RTO. Production off-site backup не READY.

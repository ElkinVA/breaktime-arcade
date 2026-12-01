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
  `put_object` + `head_object(..., ChecksumMode="ENABLED")`, обязательная
  проверка `ContentLength` и сверка `ChecksumSHA256` с SHA-256 локального
  ciphertext; `ContentLength` не считается integrity-доказательством. При
  `BACKUP_UPLOAD_REQUIRED` отсутствие подтверждённой checksum переводит
  прогон в failed. Credentials и signed URL не логируются.
- Имя объекта/файла содержит полный UUID `BackupRun` (не секундный
  timestamp и не префикс UUIDv7): две попытки в одну миллисекунду получают
  разные имена, повторный upload не перезаписывает чужой объект.
- Старые локальные raw-GPG артефакты без `BAENC`-заголовка остаются
  восстановимыми через явный `restore_backup --file`: legacy-файл не
  проходит проверку key ID, но SHA-256, GnuPG MDC и `pg_restore --list`
  обязательны; readiness и автоматический выбор требуют `BAENC` v1.
- Fail-closed:
  - production жёстко требует encryption и upload (`prod.py`), а не
    доверяет копии `.env`;
  - missing passphrase/target, пустой dump, пустой/отсутствующий результат
    шифрования, upload failure, size/hash mismatch → `BackupRun(status=failed)`;
  - `/readyz` учитывает только завершённый бэкап с существующим непустым
    артефактом и обязательными encryption/upload-шагами;
  - при обязательных off-site и restore-verification флагах restore-слой
    засчитывает только restore из удалённого объекта этого `BackupRun`
    (`restore_source="remote"`, совпадающий `remote_key`, свежий
    `verified_at`); локальный restore-check не закрывает production gate;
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
  semantics, fail-closed validation, explicit-DB restore.
- `apps/crm/services/backup_crypto.py` — GnuPG AES-256/MDC, passphrase
  handling, `BAENC` v1 + legacy raw-GPG read path.
- `apps/crm/services/backup_remote.py` — upload/head/verify/download
  abstraction and S3 target.
- `apps/crm/management/commands/restore_backup.py` — explicit restore command.
- `config/settings/base.py`, `prod.py`, `staging.py`,
  `config/settings/backup_validation.py` — backup settings/startup validation.
- `apps/core/health.py` — layered backup readiness.
- `infra/scripts/restore.sh` — real wrapper requiring `TARGET_DB`.
- `Dockerfile`, `compose.yml`, `compose.dev-lite.yml`,
  `.github/workflows/ci.yml`, `.env.example`, `.env.staging.example`,
  `mypy.ini` — build/test/runtime wiring for the backup path.
- `tests/unit/test_backup_offsite.py`, `test_backup_hardening.py`,
  `test_backup_config_validation.py`, `test_quality_002*.py`,
  `tests/integration/test_backup_roundtrip.py`.
- `docs/runbook/backup.md`, `docs/runbook/restore.md`, status/registry docs.
- `autonomy/orchestrator.py` — formatting-only repair of a pre-existing
  `ruff format` failure on the verified base (see §7); no behavior change.

## 3. Фактические проверки (clean branch)

### Targeted tests

```bash
pytest tests/unit/test_backup_offsite.py tests/unit/test_backup_hardening.py \
  tests/unit/test_backup_config_validation.py tests/unit/test_quality_002.py \
  tests/unit/test_quality_002_backup.py tests/integration/test_backup_roundtrip.py -q
```

**92 passed, 0 failed, exit 0** (web container, source-mounted clean worktree).

Покрыто: encryption roundtrip, plaintext absent, missing passphrase,
missing required target, upload success/failure, S3 `head_object` checksum
mode pass-through, absent checksum and checksum mismatch, retries in the same
second producing distinct object names, corrupted ciphertext, wrong
passphrase, unknown key ID/tamper, explicit legacy raw-GPG restore, archive
corruption before database work, remote-restore evidence gate (local-only
rejected, matching remote accepted, wrong key/backup rejected, strict
three-way URI consistency including missing/mismatched `remote_uri`, missing/
stale/unconfigured target degraded, local-only dev preserved), real
disposable-PostgreSQL roundtrip with
known `Genre`/`User` values, missing artifact readiness, passphrase file mode,
no secret in logs/argv, `restore.sh` non-empty/executable, existing
backup/restore regressions.

The real roundtrip uses `run_full_backup` → GnuPG → test-fake `BackupTarget`
upload/download → `run_restore` into a new database and verifies concrete
rows; the fake is not production off-site storage.

### Full fresh-DB gate

`pytest --create-db` (web container, source-mounted clean worktree):
**1424 passed, 18 skipped, 1 warning, exit 0, 553.09 s**.

### Static gates

- `ruff check` on `apps config tests devcontrol autonomy scripts`: **clean**.
- `ruff format --check` on the same paths: **543 files already formatted**.
- `mypy`: **418 source files, clean** (boto3/botocore stubs configured as
  ignored).
- `python manage.py check`: no issues.
- `makemigrations --check --dry-run`: no changes.
- JS: `npm run test:js` — **47/47 passed**.

### Docker build

Docker build clean worktree — **успешно, exit 0**, image
`ba-backup-offsite-clean:test`, manifest
`sha256:947cd560ef1fd6a8fe230d834b640de14d1866633f74a10220de8561256cd905`;
build-time `collectstatic` выполнен на `config.settings.base` (production
startup validation не блокирует сборку образа).

### CI

CI на точном head SHA должен запускаться Draft PR (quality/frontend/e2e/
image/django-next). В среде выполнения нет `gh`/GitHub token, поэтому Draft
PR не создан автоматически: ветка запушена, CI runs для точного SHA — **0**.
Владельцу нужно открыть Draft PR по compare URL; до зелёного CI работа не
считается технически принятой.

### Earlier live dev evidence (historical)

The earlier continuation worktree produced a successful local
`backup_run`/`restore_check`/`restore.sh` and `readyz` with `backup: ok`
(local-only mode, `remote=False`). That evidence is retained as history; the
clean branch was verified by the tests/gates above, not by claiming an old
runtime image contains the change.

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
  credentials, no real remote delivery and no restore from the external copy.
  Upload/download/checksum code is exercised only through test fakes.
- **No passphrase custody/rotation procedure exercised by the owner**; dev
  passphrase is generated locally.
- No WAL/PITR, RPO ≤15 min or RTO ≤4 h evidence; no media/package sync; no
  monthly restore drill.
- `restore.sh` restores an explicit local file or remote key only into the
  caller-provided new/empty `TARGET_DB`; it refuses the primary DB, does not
  overwrite an existing DB, and has no automatic target selection.
- Legacy plaintext dumps created before this package remain in dev; they were
  not deleted or automatically encrypted because they are data.
- GnuPG is a runtime prerequisite; a missing binary fails closed.
- No production/staging deployment or browser E2E was run.
- Production readiness still requires the owner target and a successful
  external restore drill; see §8 for the clean-branch gate.

## 6. Следующий шаг

Owner must provide `ARCADE-BACKUP-TARGET-001` parameters: target URI/bucket,
region/endpoint, credentials or workload identity, passphrase custody and
rotation, retention/immutability, RPO/RTO and restore-drill window. Only then
can remote delivery and restore from off-site storage be verified. WAL/PITR
and immutable storage remain separate P0 DR work.

## 7. Продолжение 2026-11-30 (resume на ветке-продолжении)

Ниже — результаты ветки-продолжения до чистого переноса. Они сохранены как
история; актуальные проверки clean-ветки — в §8.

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
- Проверки на ветке-продолжении: **111 targeted backup/core tests passed**
  (включая реальный disposable-PostgreSQL roundtrip с известными записями),
  full fresh-DB gate **1523 passed, 11 skipped, 0 failed**, ruff/format 568
  files, mypy 418, makemigrations no changes, Docker build с build-time
  `collectstatic` прошёл. Эти цифры относятся к ветке-продолжению; clean-base
  результаты — в §3.
- Остаются BLOCKED: реальный target/provider/credentials, passphrase custody
  и rotation procedure владельца, immutable/retention, WAL/PITR, реальный
  внешний restore drill, RPO/RTO. Production off-site backup не READY.

## 8. Clean-base port и финальные исправления (2026-12-01)

- **Base:** verified remote `origin/main`
  `b59cc120dc6abb8978a478535362571d502773f6`. Отдельная ветка
  `infra/ARCADE-BACKUP-OFFSITE-001-main`; локальный `main` и несвязанные
  коммиты не использовались.
- Перенесены только backup-относящиеся файлы. Дополнительно включён
  formatting-only fix `autonomy/orchestrator.py`: base CI quality job падал
  именно на `ruff format --check` (run `46021947486`, job `140583529073`);
  логика файла не менялась.
- Финальные targeted-исправления:
  - S3 `head()` вызывает `head_object(..., ChecksumMode="ENABLED")`;
    обязательный upload без `ChecksumSHA256` и mismatch checksum fail-closed;
  - имя объекта/partial содержит полный UUID `BackupRun`; retry в ту же
    секунду/миллисекунду не перезаписывает чужой backup;
  - legacy raw-GPG локальные артефакты поддерживаются только явным
    `restore_backup --file`; readiness/auto-select остаются strict `BAENC` v1;
  - production restore layer принимает только успешный restore из
    off-site объекта текущего `BackupRun` с совпадающим `remote_key`;
    локальный restore-check не закрывает remote-restore gate.
- Итоговые проверки clean-ветки — в §3. Production off-site/DR остаётся
  BLOCKED на `ARCADE-BACKUP-TARGET-001`; успешный fake-target roundtrip не
  является доказательством реального off-site restore.

## 9. Remote restore evidence gate (2026-12-01, review fix)

- `run_restore(..., remote_key=...)` сохраняет в успешной записи
  `restore_source="remote"`, `remote_key`, `remote_uri` и `backup_run_id`;
  локальный путь сохраняет `restore_source="local"`. Второй механизм
  восстановления не вводился — используется существующий
  `BackupTarget.download`/`run_restore`.
- Когда одновременно включены `BACKUP_UPLOAD_REQUIRED` и
  `BACKUP_REQUIRE_RESTORE_VERIFICATION`, readiness выбирает только успешный
  restore с `restore_source="remote"` для последнего `BackupRun` и проверяет
  `backup_run_id`, непустой `remote_key`, точное совпадение
  `last.remote_uri == last.meta.remote.uri == restore.meta.remote_uri`,
  наличие и возраст `verified_at`, настроенность target. Отсутствующий URI
  даёт `missing`, расхождение — `wrong_copy`; локальный restore-check даёт
  `local_only` (или `missing`), устаревший evidence — `stale`,
  отсутствующий target — `unconfigured`; любой не-`ok` оставляет общий
  readiness `degraded` → HTTP 503.
- Local-only dev/staging (`BACKUP_UPLOAD_REQUIRED=False`) по-прежнему
  принимает локальный restore-check; production-поведение не ослаблено.
- Регрессионные тесты: локальный restore не закрывает production gate;
  правильный remote restore закрывает; чужой ключ, чужой `backup_run_id`,
  отсутствующий/несовпадающий `remote_uri` (с любой стороны), устаревший
  evidence и ненастроенный target оставляют degraded; local-only режим
  сохранён. Реальный disposable-PostgreSQL roundtrip проверяет запись
  `restore_source="remote"` и readiness `ok`.
- Проверки после исправления: targeted **92 passed**; full fresh-DB
  **1424 passed, 18 skipped, 0 failed, 553.09 s**; ruff/format, mypy, check,
  migrations, JS, Docker build — см. §3.

## 10. CI Quality fixes (2026-12-01, PR #4)

- **Redaction root cause.** The CI quality job uses database password `ba`.
  `_redact()` replaced every substring, so a legitimate PostgreSQL error
  `bad archive` became `[redacted]d archive` and the archive-validation test
  failed. The same helper also served gpg stderr. Fix: shared
  `apps/crm/services/redaction.py` keeps exact replacement for long secrets
  and uses token boundaries for secrets shorter than 8 characters, so
  `password=ba`/URL credentials are still removed while ordinary words such as
  `bad archive` survive. Regression tests cover the shared helper, the backup
  error path with a short DB password, and the existing long-secret cases.
- **PostgreSQL client compatibility.** The CI runner can expose an older
  `pg_restore` through `/usr/bin` even after installing
  `postgresql-client-18`, while `pg_dump` writes custom-archive format 1.16.
  CI now prepends `/usr/lib/postgresql/18/bin` to `GITHUB_PATH` and verifies
  `pg_dump`/`pg_restore`/`psql` binaries before tests. A regression test runs
  both `--version` commands and requires the same major version, at least 18.
- Verification: targeted **92 passed**; full fresh-DB **1424 passed,
  18 skipped, 0 failed**; CI-like full suite with short DB password `ba`
  **1424 passed, 18 skipped, 0 failed**; ruff/format/mypy/check/migrations/JS/
  Docker build green. At the time of the fix commit, remote GitHub CI was the
  final acceptance gate; it has since passed (§10.1).

### 10.1 CI closeout (2026-12-01)

- **PR #4:** https://github.com/ElkinVA/breaktime-arcade/pull/4 — **OPEN /
  DRAFT**; merge not performed.
- **Base:** `main` @ `b59cc120dc6abb8978a478535362571d502773f6` (unchanged).
- **Head at implementation closeout:** `7f3b512e9095d2a19df70dd304d2deda78eb89dd`
  (`3912c06` CI fix + empty `7f3b512` retrigger).
- **GitHub Actions run:** `46601149621` —
  https://github.com/ElkinVA/breaktime-arcade/actions/runs/46601149621
  — **completed successfully**. All five jobs SUCCESS:
  - quality — https://github.com/ElkinVA/breaktime-arcade/actions/runs/46601149621/job/142482372717
  - frontend — https://github.com/ElkinVA/breaktime-arcade/actions/runs/46601149621/job/142482372637
  - e2e — https://github.com/ElkinVA/breaktime-arcade/actions/runs/46601149621/job/142482372239
  - image — https://github.com/ElkinVA/breaktime-arcade/actions/runs/46601149621/job/142482372757
  - django-next — https://github.com/ElkinVA/breaktime-arcade/actions/runs/46601149621/job/142482372740
- **Final documentation-closeout head:** `1993b1d6b296cc2e8a320145f532b1c4f0e6c39f`
  (`44e9807` report closeout + empty `1993b1d` retrigger).
- **Final closeout run:** `46604334113` —
  https://github.com/ElkinVA/breaktime-arcade/actions/runs/46604334113
  — **completed successfully**. All five jobs SUCCESS: **quality, frontend,
  e2e, image, django-next**.
- A prior run `46599760884` had quality SUCCESS and a transient image
  failure; the exact `docker build` command succeeded locally. The closeout
  commit `44e9807` then had a transient e2e `make build` failure; retrigger
  `1993b1d` and run `46604334113` are fully green.
- Historical sequence preserved: `46599760884` (transient image) →
  `46601149621` on `7f3b512` (all green) → `44e9807`/`1993b1d` →
  `46604334113` on `1993b1d` (all green).
- `ARCADE-BACKUP-TARGET-001` remains **BLOCKED**; this closeout does not claim
  production off-site readiness. Test fakes are not a real provider.

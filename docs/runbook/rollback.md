# Rollback production application

**Нормативная основа:** BA-PLAT-4.2 §2.5, §2.20; BA-ENV-1.1.
**Статус:** реализован application rollback; реальный production deploy не
выполнялся. Это не инструкция по восстановлению данных.

## 1. Что откатывается

`infra/scripts/rollback.sh` возвращает **только образ приложения** на ранее
зарегистрированный успешный immutable tag `sha-<full Git SHA>` и пересобирает
статические файлы этим образом. Он не откатывает:

- PostgreSQL, схему, миграции и данные;
- Docker volumes (БД, media, runtime, ZIP);
- backup/off-site и restore;
- nginx-конфигурацию (она не версионируется вместе с образом);
- активные profile-сервисы `backup`/`restore-check`: rollback fail-closed,
  если любой из них работает, и не останавливает job; дождитесь завершения
  или остановите его вручную и повторите rollback. Остановленные profile-
  контейнеры не пересоздаются автоматически; следующий запуск выполняйте
  через `infra/scripts/profile.sh`, который берёт текущий immutable tag из
  successful history;
- продуктовые данные и пользовательские записи.

Безопасный порядок при проблемах: остановить выпуск, оценить версию схемы,
исправить вперёд или использовать отдельный backup/restore процесс PR #4.
Application rollback не является data rollback.

## 2. Состояние выпусков

`release.sh` пишет защищённую историю только после успешных health/smoke
проверок:

```text
/var/lib/breaktime-arcade/releases/releases.log   # 0600, каталог 0700
tag|sha|timestamp                                  # newest first, only successful
```

Незавершённый выпуск хранится отдельно:

```text
/var/lib/breaktime-arcade/releases/pending-release  # 0600, каталог 0700
tag|sha|last_known_good|phase|started_at
```

`phase`: `pre_migrate`, `migrating`, `post_migrate`, `switching`,
`post_services`, `committed`. Pending не попадает в successful history.
Неразрешённый pending блокирует новый release; rollback при pending выбирает
`last_known_good` (а не вторую строку истории). Повреждённый pending или
отсутствующий/несовместимый `last_known_good` — fail-closed.

`RELEASE_STATE_DIR` переопределяет каталог (тесты используют временный).
История и pending недоступны из Git; секретов не содержат. Без pending
rollback использует первую строку истории как текущий выпуск и вторую как
предыдущий успешный. Если state отсутствует, повреждён или в нём нет
подходящего выпуска, rollback отказывается.

Запись successful history и очистка pending выполняются последовательно:
сначала фиксируется успешный tag, затем pending помечается `committed` и
удаляется. Если процесс прерван между этими шагами, следующий release или
rollback распознаёт, что candidate уже есть в history с более поздним
timestamp, и очищает устаревший pending, не считая его failed release.

## 3. Предусловия

- `.env.production` заполнен и защищён (0600); release preflight проходит.
- Целевой образ `ba/app:sha-<sha>` (предыдущий успешный или
  `last_known_good` из pending) уже существует локально. Rollback никогда не
  собирает образ из текущего исходного кода и не подменяет отсутствующий
  образ.
- Стек запущен (nginx, DB, Redis); rollback пересоздаёт только app-сервисы.
  Nginx и TLS-сертификаты не перезапускаются и не валидируются повторно:
  используется уже работающий публичный вход.
- Нет активных `backup`/`restore-check` jobs. Rollback проверяет это до
  collectstatic, пересоздания сервисов, очистки pending и изменения history.
- Production backup contract полный: `release.sh`/`rollback.sh` проверяют
  target/passphrase/encryption/upload/restore flags до изменений.
  В файловом режиме `BACKUP_PASSPHRASE_HOST_FILE` — абсолютный путь на хосте
  (regular file, не symlink, mode <=0600), а `BACKUP_PASSPHRASE_FILE` —
  фиксированный контейнерный путь `/run/backup-secret/backup_passphrase`.
  Compose передаёт host-файл через secret только root-инициализатору; он
  материализует его как 0600-файл, принадлежащий app UID, в read-only volume,
  который монтируется только сервисам `web`, `worker`, `beat`, `backup`,
  `restore-check`. `zip-worker`, `browser-autotest` и `nginx` его не получают.
  В inline-режиме оба пути пусты и используется `BACKUP_PASSPHRASE`.
- Понимание, что текущий код мог применить миграции вперёд (см. §5 и §6).

## 4. Запуск

```bash
./infra/scripts/rollback.sh --confirm
```

Без `--confirm` скрипт завершается с кодом 2 и ничего не меняет. С
`--confirm` он:

1. парсит `.env.production` как данные, проверяет сокращённый runtime-
   contract и обязательный backup contract (TLS-файлы, SMTP и legal labels
   для переключения уже работающего приложения не требуются);
2. блокирует state lock, проверяет successful history и pending-state;
3. **до любых мутаций** проверяет через Compose, что `backup` и
   `restore-check` не находятся в состояниях running/restarting/paused;
   используется read-only `compose ps --all` с явными профилями, поэтому
   job обнаруживается, даже если обычная rollback-команда запущена без
   `--profile`, включая one-off `compose run`; активный job → fail-closed без
   остановки job и без изменения state. Проверка мгновенная; штатные
   cron/ручные запуски должны идти через `profile.sh`, который держит release
   lock. Произвольный `docker compose exec web … backup_run` вне wrapper
   невидим для этой проверки и не поддерживается;
4. определяет target: при неразрешённом pending — `last_known_good` из
   pending; иначе — предыдущий успешный tag из history;
5. проверяет наличие target image локально;
6. выставляет `IMAGE_TAG` target-образа;
7. проверяет `docker compose config` и материализует backup-secret volume
   root-инициализатором (0600, app UID); при ошибке init fail-closed до
   collectstatic/recreate;
8. пересобирает static manifest target-образом (без `--clear`);
9. пересоздаёт только `web`, `worker`, `zip-worker`, `browser-autotest` и
   один `beat` с `--no-deps --force-recreate`; profile-сервисы не
   запускаются и не останавливаются автоматически;
10. ждёт health и проверяет `/healthz` и локализованную главную страницу
    (`/en/`). `/readyz` намеренно не используется: его backup-readiness gate
    относится к PR #4 и не должен блокировать аварийный rollback приложения;
11. только после успешного health: при pending очищает pending и **не
    меняет successful history**; без pending удаляет текущий проблемный
    выпуск из history, предыдущий становится текущим.

Если любой шаг не прошёл, successful history не меняется; pending при его
наличии сохраняется для повторной попытки. Приложение может остаться на
смешанном/предыдущем образе, но unhealthy; это требует ручного разбора, а не
автоматического отката данных. Сразу после пересоздания `web` возможен
кратковременный 503, пока nginx не переразрешит `web-proxy` (окно до 30 с);
state при этом не меняется, повторный запуск rollback безопасен.

### 4.1. Profile services после rollback

Не запускайте `backup`/`restore-check` через base `compose.yml` без
production overlay. Используйте обёртку, которая берёт текущий успешный
immutable tag из protected history и проверяет backup contract:

```bash
./infra/scripts/profile.sh backup
./infra/scripts/profile.sh restore-check
```

Обёртка не использует `dev`/`latest`: `IMAGE_TAG` выставляется из
successful history, image проверяется локально, запускается только выбранный
profile (`run --rm`). Обёртка держит release lock на время job (до
`BACKUP_COMMAND_TIMEOUT_SECONDS`), поэтому concurrent release/rollback ждёт
или завершается сообщением о занятом lock. Остановленный profile-контейнер
не считается доказательством актуального образа; следующий запуск должен
идти через `profile.sh`, а не через stale Compose container.

`backup-secret-init` — отдельный профиль `backup-secret-init`; его запускает
только `prepare_backup_secret()` (`profile.sh`, `release.sh`, `rollback.sh`).
Обычный `compose --profile beat up --wait` его не выбирает: иначе уже
завершившийся one-shot делает итоговый код `up --wait` ненулевым.

### 4.2. Первый deployment

На пустом production state (нет successful history) используйте один раз:

```bash
./infra/scripts/release.sh --bootstrap
```

`--bootstrap` разрешён только при отсутствии успешных релизов. Он выполняет
тот же build/migrate/static/start, проверяет `/healthz`, home, static,
redirect и games-host, но **намеренно не требует `/readyz`**: до первого
запуска приложения backup ещё не может существовать. Backup contract при
этом уже обязателен. После bootstrap `/readyz` остаётся fail-closed
(`backup=missing`); выполните backup/restore через
`infra/scripts/profile.sh` и owner-provided target, затем проверьте
`/readyz`. Обычный (не `--bootstrap`) release требует `/readyz` 200.

`--bootstrap` записывает initial successful history, но не означает backup
readiness и не является Production Ready. Если bootstrap упал после
переключения сервисов, pending может иметь `last_known_good=none`;
автоматического возврата нет — требуется incident review и явное решение
оператора/владельца.

## 5. Failed release и pending-state

`release.sh` создаёт pending-state после build/infra/`check --deploy`, но до
первой попытки миграции. Фазы означают:

- `pre_migrate` — pending записан, миграция ещё не запускалась;
- `migrating` — команда миграции запущена; результат может быть частичным;
- `post_migrate` — миграция завершилась, приложение ещё не переключалось;
- `switching` — запускается пересоздание application services;
- `post_services` — новые сервисы уже запускались, идёт smoke;
- `committed` — успешный tag записан в history, pending ждёт очистки.

При ошибке после начала миграций или переключения сервисов скрипт **не
запускает автоматический rollback БД, миграций или приложения**. Successful
history не меняется, pending остаётся с точной фазой. Приложение может уже
работать на candidate или в смешанном состоянии — не считайте, что оно
осталось на старой версии.

Для восстановления:

1. Прочитайте pending (`tag`, `last_known_good`, `phase`, `started_at`) и
   определите, была ли миграция и переключались ли сервисы.
2. Если схема совместима с `last_known_good`, выполните
   `./infra/scripts/rollback.sh --confirm`: он выберет именно
   `last_known_good`, проверит image и health, затем очистит pending без
   изменения successful history.
3. Если `last_known_good` отсутствует (первый release), автоматический
   application return невозможен: rollback откажет. Нужен forward-fix или
   отдельное решение владельца.
4. Если миграция несовместима со старым кодом, application rollback
   запрещён; используйте forward-fix или отдельный backup/restore процесс
   PR #4.

Если ошибка произошла до миграции и переключения (preflight/build/infra/
`check --deploy`), pending не создаётся. Если pending повреждён или
указывает на отсутствующий `last_known_good`, release и rollback
завершаются fail-closed.

## 6. Совместимость с миграциями

Application rollback не откатывает схему. Возврат на предыдущий образ может
быть несовместим, если новый выпуск:

- добавил/переименовал/удалил колонки или таблицы, которые старый код не
  знает;
- добавил NOT NULL/UNIQUE/CHECK ограничения, которые старый код не соблюдает;
- выполнил backfill или преобразование данных, ожидаемое новым кодом;
- изменил формат данных, читаемый старым кодом иначе;
- применил destructive/renamed migration.

Перед rollback проверьте миграции, применённые после предыдущего выпуска, и
совместимость старого кода с текущей схемой. Если схема несовместима, rollback
приложения запрещён: нужен forward-fix или отдельное восстановление данных.
Никогда не используйте `migrate --fake`, `DROP DATABASE`, `pg_restore` или
удаление volumes как способ «откатить» приложение.

## 7. Связь с PR #4 (backup/restore)

- `rollback.sh` не вызывает `infra/scripts/restore.sh` и не вызывает
  `pg_restore`.
- Backup/restore, WAL/PITR, S3 DR и восстановление БД — отдельный scope PR #4.
- Если restore вернул БД к более старому состоянию, application release state
  больше не описывает фактическую БД. Перед rollback нужно вручную проверить
  схему/миграции и при необходимости пометить/пересоздать release state; не
  считать старый state доказательством совместимости.
- Изменения `compose.yml`, `config/settings/prod.py`, `Dockerfile` и
  `restore.sh` остаются в scope PR #4 и требуют отдельного согласования.

## 8. Ограничения production-проверки

Реальный DNS, TLS, SMTP, S3/CDN, сервер и ingress не предоставлены. Rollback
проверен автоматическими тестами с fake docker/curl и локальным nginx, но не
на настоящем production. Owner inputs перечислены в
`ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001_REPORT.md`.

**Не Production Ready.**

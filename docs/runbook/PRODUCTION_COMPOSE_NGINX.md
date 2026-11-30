# Production Compose и Nginx

**Статус:** конфигурация готова к проверке и развёртыванию оператором.
Фактического production-развёртывания, доменов, сертификатов и секретов в
репозитории нет.

## Файлы

| Файл | Назначение |
|---|---|
| `compose.yml` | базовый стек (общий для dev/staging/production) |
| `compose.prod.yml` | production overlay: settings, healthchecks, сети, порты, pinned images |
| `infra/nginx/prod.conf.j2` | production nginx-шаблон |
| `infra/nginx/prod.conf` | рендерится локально, в Git не хранится |
| `infra/scripts/production.sh` | проверка, рендер, запуск, остановка |
| `infra/scripts/render_prod_nginx.py` | подстановка `${...}` без изменения nginx `$variables` |
| `.env.prod.example` | контракт окружения без секретов |
| `config/settings/production_validation.py` | fail-closed проверка окружения при старте |

## 1. Окружение

```bash
cp production-environment.example .env.prod
chmod 600 .env.prod
```

Заполните все `<...>`-плейсхолдеры:

- `DJANGO_SECRET_KEY` — `openssl rand -hex 32`, не короче 50 символов;
- `PROD_DOMAIN`, `GAMES_DOMAIN`, `PORTAL_ORIGIN`, `CSRF_TRUSTED_ORIGINS`;
- `POSTGRES_*` и `DATABASE_URL` (пароль в URL — URL-encoded);
- `REDIS_*`/`CELERY_*` URL (внутренние имена сервисов Compose);
- `EMAIL_*`, `DEFAULT_FROM_EMAIL` — реквизиты вашего SMTP-провайдера;
- `TLS_CERT_DIR`, `SSL_CERT`, `SSL_KEY`, `GAMES_SSL_CERT`, `GAMES_SSL_KEY`;
- `IMAGE_TAG` — явный релизный тег, `UV_VERSION` — версия uv для сборки.

`DEBUG=True`, короткий/шаблонный секрет, пароль `ba`, плейсхолдерные домены,
широкий `TRUSTED_PROXY_IPS` и отсутствующие обязательные параметры
останавливают production-старт с перечнем проблем.

## 2. Сертификаты

Каталог `TLS_CERT_DIR` монтируется в контейнер как `/etc/nginx/certs:ro`.
Ожидаемая структура (имена задаются переменными `SSL_*`):

```text
certs/production/
  portal/fullchain.pem
  portal/privkey.pem
  games/fullchain.pem      # wildcard *.GAMES_DOMAIN
  games/privkey.pem
```

Сертификаты выдаёт оператор. Нужен публичный CA: browser-autotest должен
доверять цепочке, а healthcheck nginx проверяет TLS по имени `PROD_DOMAIN`
(самоподписанный сертификат для production не подойдёт). Файлы должны быть
читаемы UID контейнера nginx. Ключи и сертификаты не коммитить.

## 3. Проверка до запуска

```bash
./infra/scripts/production.sh config       # compose config + порты + рендер nginx
./infra/scripts/production.sh check-nginx  # nginx -t с вашими сертификатами
./infra/scripts/production.sh check-env    # строгая проверка Django settings
```

`config` подтверждает, что PostgreSQL и Redis не публикуют порты, а nginx
публикует только `PROD_HTTP_PORT`/`PROD_HTTPS_PORT`. `check-env` импортирует
`config.settings.prod` и завершается ошибкой при нарушении контракта.

Сборка образа:

```bash
./infra/scripts/production.sh build
```

## 4. Запуск и проверка

```bash
./infra/scripts/production.sh up
```

Скрипт валидирует окружение, рендерит nginx, проверяет конфиг и сертификаты,
запускает стек с профилем `beat`, ждёт healthy и проверяет:

```bash
curl -fsSk https://PROD_DOMAIN/healthz
curl -fsSk https://PROD_DOMAIN/readyz
```

`/healthz` — liveness Django. `/readyz` проверяет БД, cache, broker и i18n
(и backup, если `BA_BACKUP_CHECK_ENABLED=True`; включайте только после первого
проверенного бэкапа).

Полезные команды: `status`, `logs`, `url`.

## 5. Остановка

```bash
./infra/scripts/production.sh down
```

`down` останавливает контейнеры и **не удаляет** persistent volumes. Для
регулярного бэкапа используйте `infra/scripts/cron/backup.cron` (замените
`/path/to/breaktime-arcade` на фактический каталог).

## 6. Сеть и доверие прокси

- `db`, `redis-cache`, `redis-broker`, `redis-zip`, `redis-throttle` — только
  внутренняя сеть, порты не публикуются.
- `zip-worker` — только `zipnet` (redis-zip), без БД и секретов.
- nginx подключён к `edge` (публикуемые порты), `proxy` и `autotestnet`;
  к сети БД/Redis он не подключён.
- `proxy` — выделенная internal-сеть только для nginx и web. Значение
  `TRUSTED_PROXY_IPS` должно совпадать с `PROXY_SUBNET`; это единственная
  сеть, от которой Django принимает `X-Forwarded-For`. nginx перезаписывает
  заголовок через `$remote_addr`.

## 7. Что ещё не готово для реального deployment

- DNS, домены, публичные TLS-сертификаты и доступ к серверу — у оператора.
- Секреты, SMTP-провайдер и юридические версии (`TERMS_VERSION`/
  `PRIVACY_VERSION` всё ещё `draft`) не заданы.
- Нет registry/deployment pipeline; образ собирается на хосте.
- Monitoring/alerts (Prometheus/Grafana) в production compose не включены.
- Off-site backup/S3, WAL/PITR и проверка восстановления требуют настройки.
- Scheduled publish остаётся fail-closed и не включён.
- Production smoke/load и firewall настраиваются на сервере.

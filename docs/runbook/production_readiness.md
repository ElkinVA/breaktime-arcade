# Production readiness checklist и обязательные переменные

Обновлено 16 декабря 2026 года. Исходная проверка выполнена на коммите `8f1d7aa6e197ca59b79e31056087bcb32e02069f`.
Статус: **не Production Ready**. Production не разворачивался, DNS/TLS/public
80/443 не открывались. Документ фиксирует технические ворота, которые нужно
закрыть до публичного запуска, и не заменяет продуктовую/юридическую приёмку
владельца.

## 1. Источники истины

- `.env.production.example` — полный шаблон окружения без значений.
- `infra/scripts/production_lib.sh` — фактические preflight-проверки release и
  rollback (обязательность, форматы, длины, digest-пины).
- `compose.prod.yml` — production overlay, изоляция сетей, digest-пины db/nginx,
  secretless browser-autotest.
- `config/settings/prod.py` — production-настройки Django.
- `infra/nginx/prod.conf.j2` — публичный Nginx, runtime gate, CSP/HSTS.
- `docs/runbook/backup.md`, `docs/runbook/restore.md`, `docs/runbook/rollback.md`.
- `docs/runbook/production_backup_offsite.md` — off-site backup/restore drill.

При конфликте: ТЗ и код > этот чек-лист. Значения переменных здесь не
приводятся; секреты нельзя хранить в Git, отчётах, логах или командной строке.

### Проверка доменов до покупки и настройки DNS

Портал и игровые хосты могут обслуживаться одним Nginx на одном IP.
Для портала выбран `skipster.games`. Для игр нужен другой регистрируемый
домен. В `GAMES_DOMAIN` указывают его имя без схемы, порта и `*.`.
Каждая игра получает отдельный хост вида `<host_label>.<GAMES_DOMAIN>`.
Для этих хостов нужны wildcard-запись DNS и wildcard-сертификат с DNS-01.

Команда для проверки пары на Linux с `libpsl.so.5` использует встроенный
список публичных суффиксов. Она не требует доступа к DNS или секретам,
не создаёт конфигурацию и не проверяет доступность имени у регистратора.
В примере `.test` служит только для демонстрации.

```bash
python3 infra/scripts/render_prod_nginx.py --check-domains skipster.games runtime.test
```

До изменения записей сохраните прежние значения и TTL. Проверьте оба имени
с указанием адреса целевого сервера через `curl --resolve`, цепочки TLS
и загрузку опубликованной версии игры. Согласуйте переключение и план
возврата. При выпуске проверка пары выполняется до изменения состояния
релиза и повторяется при генерации конфигурации Nginx.

### Проверка данных диагностики

При пустом `SENTRY_DSN` приложение не инициализирует Sentry. До включения
проверить регион проекта, получателей, сроки хранения и правила обработки.
Production Compose передаёт `SENTRY_RELEASE` из тега образа `sha-<40 hex>`.
Для проверки без сети запустить на собранном образе:

```bash
docker run --rm -i --network none --entrypoint python "ba/app:$IMAGE_TAG" - < tests/image_sentry_privacy.py
```

Фильтр в `config/sentry_privacy.py` оставляет класс исключения, функции и
номера строк кода проекта. Не передаются текст ошибки, исходники, локальные
переменные, запрос, адрес пользователя, аргументы задач, вложения и история
действий SDK. Вместо произвольного текста записи журнала остаётся общая метка.
Для выборочных транзакций остаются категория операции, технические идентификаторы
и время, без отдельных запросов и маршрутов. Распространение заголовков
трассировки отключено. Профили и прочие типы пакетов отбрасываются.

После подключения выполнить отдельный тест в согласованном проекте EU.
Проверить получение события, версию, содержимое полей и отсутствие тестовых
маркеров на стороне получателя. Тест контейнера проверяет только исходящий пакет.
Для клиентского кода отдельно проверить карты исходников и правила сбора.

## 2. Go/no-go checklist

Отмечать только после фактической проверки на целевом окружении.

### 2.1. Владелец и внешние ресурсы

- [ ] Владелец письменно разрешил публичный запуск и дал продуктовую приёмку.
- [ ] Проверены права на каждую опубликованную игру и её лицензии.
- [x] Владелец подтвердил домен портала `skipster.games` на REG.RU 14.12.2026.
- [ ] Зарегистрирован отдельный домен для игр по §2.4 ТЗ. На 14.12.2026 у владельца его пока нет.
      Поддомен `skipster.games` для размещения игр запрещён.
- [ ] Согласованы изменения DNS и план возврата прежних записей перед запуском.
- [ ] Есть CA-issued TLS для портала и wildcard/игровых хостов, срок действия
      и цепочка проверены; private key без passphrase, mode `0600`.
- [ ] Владелец выбрал production SMTP и подтвердил deliverability/SPF/DKIM/DMARC.
- [ ] Владелец выбрал off-site backup провайдера/регион/учётные данные и
      подтвердил retention/RPO/RTO.
- [ ] Владелец разрешил официальные npm/Playwright источники либо письменно
      утвердил зеркало и его provenance.
- [ ] Владелец принял решение о production browser publish gate и проверил его
      на изолированном контуре (не на рабочем staging).

### Название и контакты портала

- [ ] Проверить `PORTAL_NAME` в заголовках страниц, Open Graph, JSON-LD и темах писем. По умолчанию отображается Skipster Games. На главной прежний префикс Breaktime Arcade перед длинным тире заменяется при выводе. Остальные заголовки редактора сохраняются.
- [ ] Указать проверенный адрес `SUPPORT_EMAIL` или опубликовать адрес в переводе `footer.email`. Значение окружения имеет приоритет. При отсутствии пригодного адреса блок контактов скрыт. Наличие почтового ящика и получение писем проверяются отдельно.
- [ ] Для ответов на системные письма укажите действующий ящик в `SUPPORT_EMAIL`. Только этот параметр задаёт `Reply-To`. Адрес из перевода показываем на сайте. При пустом или непригодном `SUPPORT_EMAIL` почтовый клиент ответит отправителю. В закрытой среде проверьте в Mailpit подтверждение почты, восстановление пароля, смену адреса и уведомления о включении и отключении двухфакторной аутентификации. Проверьте обычный текст, HTML, адрес для ответов и совпадение ссылок в обеих версиях. Не копируйте действующие ссылки в отчёты.
- [ ] При использовании [Yandex Cloud Postbox](https://yandex.cloud/ru/docs/postbox/operations/send-email) указать `EMAIL_HOST=postbox.cloud.yandex.net`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=True`. Для входа по API-ключу передать через хранилище секретов идентификатор ключа в `EMAIL_USER` и секрет в `EMAIL_PASSWORD`. Проверить подтверждение домена отправителя в Postbox. Порт 465 требует другого режима TLS.
- [ ] После загрузки переводов выполнить `python manage.py mail_publication_check` в окружении портала. Команда проверяет конфигурацию SMTP с STARTTLS, отправителя и отображаемый адрес поддержки для каждого активного языка с учётом английского перевода. При расхождении опубликованных адресов и кеша проверьте публикацию переводов и повторите проверку после инвалидации словаря. Приоритет имеет `SUPPORT_EMAIL`. Команда не выводит адреса и не отправляет письма. Успешная проверка не подтверждает доступ к серверу, доставку или владение ящиком. На закрытом стенде с Mailpit ожидается отказ.
- [ ] При переходе со словарей v3 на v4 обновить все процессы портала и редактора до публикации переводов. Пока есть старые процессы, они очищают только кеш v3. После отката и перед повторным переходом на v4 сбросить кеш затронутых языков через `invalidate_language` и повторить проверку контактов.
- [ ] Проверить название в приложении для двухфакторной авторизации при новом подключении. Заданный ранее `TOTP_ISSUER` имеет приоритет. Пустое значение использует имя портала. Настройки уже подключённых устройств не переписываются.

### 2.2. Хост, сети, TLS

- [ ] Ресурсы хоста проверены под production-нагрузку; нет риска OOM при
      одновременных web/worker/beat/zip-worker/browser-autotest/backup.
- [ ] `PROD_BIND_IP` — реальный IPv4 интерфейса; public 80/443 ещё не открыты.
- [ ] `PROXY_SUBNET` — свободная private-сеть (network address, host bits zero);
      `TRUSTED_PROXY_IPS` совпадает с ней.
- [ ] Nginx не опубликован на internal/DB/Redis сети; БД и Redis не имеют
      публичных портов.
- [ ] `TLS_CERT_DIR` читается non-root nginx (UID 101, supplemental group 10002).
- [ ] Проверены `ssl -t`, реальные listener'ы и healthcheck `nc -z` (AD-001).

### 2.3. Django и безопасность

- [ ] `DEBUG=False`, `DJANGO_SETTINGS_MODULE=config.settings.prod`.
- [ ] `ALLOWED_HOSTS` содержит портал, `web`, `127.0.0.1` и игровой домен.
- [ ] `CSRF_TRUSTED_ORIGINS` содержит точный `PORTAL_ORIGIN`.
- [ ] `SECURE_SSL_REDIRECT`, secure/HttpOnly/SameSite cookies, HSTS 2 года,
      `SECURE_PROXY_SSL_HEADER` и CSP проверены на реальном HTTPS.
- [ ] `LEGAL_ENFORCE_APPROVED_VERSIONS=True`; `TERMS_VERSION`/`PRIVACY_VERSION`
      не `draft` и соответствуют опубликованным документам.
- [ ] `HIBP_ENABLED=True`; поведение при недоступности HIBP fail-closed.
- [ ] Публичные endpoints явно `AllowAny`, остальные — deny-by-default.
- [ ] CSRF, throttling, CSP, origin validation и permissions не ослаблены.

### 2.4. Данные и зависимости

- [ ] PostgreSQL 18 — отдельный production volume; миграции проверены
      `makemigrations --check --dry-run`, `showmigrations --plan`, `migrate --plan`.
- [ ] Redis cache (allkeys-lru), broker (noeviction+AOF), throttle и zip broker
      раздельны; URL указывают на разные instance.
- [ ] Backups создаются, читаются, шифруются и проверяются restore drill.
- [ ] В 03:00 UTC ежедневно выполняется полный бэкап. Первого числа в 04:00 UTC
      подтверждено автоматическое восстановление с внешнего хранилища на стенде.
      Проверить источник `remote`, дату и результат в журнале. До первой проверки
      выполнить ручной drill. Каждый квартал повторять ручную проверку.
- [ ] В независимом регионе или у другого провайдера доступны неизменяемые
      копии за 30 суток, физическая базовая копия и непрерывная цепочка WAL.
      Проверена ежедневная синхронизация версий медиа и пакетов игр.
- [ ] Смоделирована потеря узла. На отдельной машине восстановлены БД, медиа,
      ключи и пакеты, проверен запуск игры. Зафиксированы потеря данных до 15 минут
      (RPO) и возвращение сервиса за 4 часа или быстрее (RTO).
- [ ] Внешний монитор с интервалом 60 секунд обнаружил недоступность всего VPS. Подтверждены получение
      тревоги независимым адресатом и сообщение о восстановлении. Локальный
      Alertmanager и Mailpit на том же VPS не покрывают потерю узла.
      Доступность ≥99,5% рассчитывать за месяц по внешним измерениям.
- [ ] Проверена доставка обезличенной тестовой ошибки в Sentry EU.
      `release.sh --check` не подтверждает доставку, доступность или восстановление.
- [ ] Production backup contract реализован в
      `security/BA-OFFSITE-BACKUP-REWORK-001`: BAENC/GPG encryption,
      S3 upload с checksum/read-back, remote restore и fail-closed preflight.
      Реальный провайдер/bucket/credentials и production restore drill ещё не
      подключены — это owner-blocker, а не «настроено».
- [ ] `python manage.py check`, `ruff`, `mypy`, targeted tests и CI зелёные
      на точном release SHA.

### 2.5. Игровой runtime и публикация

- [ ] `auth_request` gate включён; опубликован только текущий version hash;
      candidate/draft/hidden/archived и чужой hash недоступны.
- [ ] Internal header `X-Internal-Runtime-Gate` и forwarded headers не
      позволяют обойти gate; host привязан к `GAMES_DOMAIN`.
- [ ] Пройден изолированный тест
      `tests/e2e/test_production_runtime_gate_e2e.py` на образе кандидата.
      При остановке Redis Cache текущая игра загружается, предыдущая версия
      возвращает 403. При остановке PostgreSQL или Gunicorn выдача прекращается.
      Подробности в §8. Останавливать сервисы можно только в тестовом контуре.
- [ ] До импорта проверены [жанры и языки стартовых пакетов](publish_version.md#first-import).
      После публикации проверены главная, поиск и старт каждой игры в гостевом
      браузере. Сохранены замеры первого и повторного запросов.
- [ ] Production browser gate: `BROWSER_AUTOTEST_ENABLED=True`,
      `PUBLISH_REQUIRE_BROWSER_AUTOTEST=True`, browser service доступен, TLS
      проверяется, отчёт привязан к точному `runtime_hash` и свежий.
- [ ] CRM manual publish path не имеет `force`; rollback использует
      `require_browser=False` только для ранее опубликованной версии.

### 2.6. Эксплуатация

- [ ] Release выполняется из чистого Git worktree через `release.sh`; `IMAGE_TAG`
      имеет вид `sha-<full-sha>`, не `latest`.
- [ ] Rollback — application-only, без изменения volumes/БД, проверен на
      предыдущем image digest.
- [ ] `/healthz` и `/readyz` проверяют реальные зависимости; алерты настроены.
- [ ] Логи не содержат секретов, токенов, hash'ей runtime и query-параметров.
- [ ] Backup/monitoring/Sentry (если включён) не отправляют PII и секреты.
- [ ] Проведена независимая security/code review финального diff.

## 3. Staging vs production

| Область | Staging | Production |
|---|---|---|
| Settings | `config.settings.staging` (imports prod) | `config.settings.prod` |
| DEBUG | `False` | `False` |
| Legal gate | `LEGAL_ENFORCE_APPROVED_VERSIONS=False` (draft preview) | `True`, fail-closed |
| Индексация | `BA_NOINDEX=True`, `X-Robots-Tag: noindex` | публичная индексация по SEO-политике |
| TLS | mkcert/self-signed, loopback/allowlist | CA-issued, public 80/443 |
| Доступ | Basic Auth на портале + IP allowlist; игровой origin без Basic Auth | публичный портал и игровые origin |
| Email | Mailpit sandbox | production SMTP + TLS |
| Browser gate | по умолчанию `False/False` (portal Basic Auth мешает harness) | по умолчанию `True/True` |
| Backup | локальная зашифрованная копия, внешняя загрузка по настройке | обязательны шифрование, внешнее хранение и проверка восстановления из внешнего источника |
| HSTS | Django наследует настройки production, проверить заголовок на HTTPS-ответе | 63 072 000 секунд, includeSubDomains/preload |
| Игровой домен | `games.staging.test`, loopback/allowlist | `GAMES_DOMAIN`, wildcard TLS |
| Наблюдаемость | Mailpit, Sentry при наличии DSN | Sentry EU после проверки доставки, SMTP/S3 alerts |
| Секреты | отдельные staging-секреты | отдельные production-секреты, другой secret store |

Staging нельзя считать доказательством production browser gate: текущий
staging включает Basic Auth на портале, а harness не имеет этих credentials.
Проверка обоих флагов должна выполняться в отдельном изолированном контуре
(синтетические игры/аккаунты), не переключением рабочего staging.

## 4. Обязательные переменные: ядро, домены, TLS

`Обяз.` — требуется `production_lib.sh` для release. `Owner` — требуется
решение/внешний ресурс владельца, а не просто генерация оператором.

| Переменная | Назначение | Обяз. | Безопасное создание/хранение | Staging | Owner |
|---|---|---|---|---|---|
| `DJANGO_SETTINGS_MODULE` | production settings | да | ровно `config.settings.prod` | `config.settings.staging` | нет |
| `DEBUG` | debug mode | да | ровно `False` | `False` | нет |
| `DJANGO_SECRET_KEY` | Django signing | да | ≥50 символов, `secrets.token_urlsafe(64)`, secret store | отдельный | нет |
| `DJANGO_ALLOWED_HOSTS` | Host allowlist | да | портал, `web`, `127.0.0.1`; без wildcard | свой | нет |
| `ADMIN_URL_PREFIX` | CRM path | да | случайный hex, не `crm/` | свой | нет |
| `PORTAL_ORIGIN` | canonical portal origin | да | `https://<PROD_DOMAIN>[:port]`, без slash | staging origin | да (домен) |
| `PROD_DOMAIN` | portal domain | да | lowercase FQDN, не `.test/.local` | staging domain | да |
| `GAMES_DOMAIN` | game origin suffix | да | lowercase FQDN, отличается от `PROD_DOMAIN` | staging games domain | да |
| `BA_GAMES_FRAME_SRC` | CSP frame-src | да | `https://*.<GAMES_DOMAIN>[:port]` | staging | да (домен) |
| `CSRF_TRUSTED_ORIGINS` | CSRF allowlist | да | содержит точный `PORTAL_ORIGIN` | staging | нет |
| `PROXY_SUBNET` | internal nginx→web network | да | свободная private IPv4 CIDR, network address | отдельная | нет |
| `TRUSTED_PROXY_IPS` | trusted proxy chain | да | равно `PROXY_SUBNET` для direct-nginx | отдельная | нет |
| `PROD_BIND_IP` | public listener IP | да | IPv4 интерфейса; не `0.0.0.0` без необходимости | loopback | да (инфра) |
| `PROD_HTTP_PORT` | public HTTP | да | 80, если владелец разрешил redirect | 18444/loopback | да |
| `PROD_HTTPS_PORT` | public HTTPS | да | 443, если владелец разрешил | 18444 | да |
| `TLS_CERT_DIR` | host cert directory | да | absolute path, вне Git, mode ограничен | mkcert | да (TLS) |
| `SSL_CERT` / `SSL_KEY` | portal cert/key | да | под `/etc/nginx/certs/`, CA-issued, key без passphrase | mkcert | да |
| `GAMES_SSL_CERT` / `GAMES_SSL_KEY` | games cert/key | да | wildcard/точные SAN, отдельный key | mkcert | да |

## 5. Обязательные переменные: данные, email, legal, secrets

| Переменная | Назначение | Обяз. | Безопасное создание/хранение | Staging | Owner |
|---|---|---|---|---|---|
| `POSTGRES_DB` | database name | да | `breaktime`/аналогично, без секрета | `ba_staging` | нет |
| `POSTGRES_USER` | DB user | да | отдельный production user | `ba` | нет |
| `POSTGRES_PASSWORD` | DB password | да | ≥16 символов, random, secret store | отдельный | нет |
| `DATABASE_URL` | app DB DSN | да | `postgres://...`, password URL-encoded | свой | нет |
| `REDIS_CACHE_URL` | cache Redis | да | `redis://redis-cache:6379/1`, internal only | свой | нет |
| `REDIS_BROKER_URL` | Celery broker | да | `redis://redis-broker:6379/2`, noeviction+AOF | свой | нет |
| `CELERY_BROKER_URL` | Celery broker alias | да | совпадает с broker | свой | нет |
| `REDIS_THROTTLE_URL` | throttle Redis | да | отдельный instance | свой | нет |
| `CELERY_ZIP_BROKER_URL` | zip broker | да | `redis://redis-zip:6379/0` | свой | нет |
| `EMAIL_HOST` | SMTP host | да | имя или IP без схемы и порта | `mailpit` | да (SMTP) |
| `EMAIL_PORT` | SMTP port | да | порт STARTTLS, обычно 587 | 1025 | да |
| `EMAIL_USER` | SMTP user | условно | если провайдер требует; secret store | пусто | да |
| `EMAIL_PASSWORD` | SMTP password | условно | если `EMAIL_USER` задан; secret store | пусто | да |
| `EMAIL_USE_TLS` | SMTP TLS | да | `True` для production | `False` (Mailpit) | нет |
| `DEFAULT_FROM_EMAIL` | From address | да | `no-reply@<portal-domain>` | staging | да (домен) |
| `TERMS_VERSION` | published terms label | да | реальная опубликованная версия, не `draft` | draft допустим | да (legal) |
| `PRIVACY_VERSION` | published privacy label | да | реальная опубликованная версия, не `draft` | draft допустим | да (legal) |
| `NICKNAME_HMAC_KEY` | nickname HMAC | да | ≥32 символов, random, secret store | отдельный | нет |
| `HIBP_ENABLED` | breach check | да | `True`; fail-closed при сбое | `True` | да (политика) |
| `BA_BACKUP_CHECK_ENABLED` | readiness backup check | да | явно `True` в production | `True` | нет |
| `LEGAL_TERMS_URL` / `LEGAL_PRIVACY_URL` | legal links | нет | относительные пути по умолчанию | свои | да (legal) |
| `TOTP_ISSUER` | TOTP issuer label | нет | отображаемое имя, не секрет | staging | нет |

## 6. Backup contract и off-site

| Переменная | Назначение | Обяз. | Безопасное создание/хранение | Staging | Owner |
|---|---|---|---|---|---|
| `BACKUP_ENCRYPTION_REQUIRED` | fail-closed encryption | да, `True` | production forced; реализовано | локально | нет |
| `BACKUP_UPLOAD_REQUIRED` | off-site upload | да, `True` | production forced; реализовано | нет | да (провайдер) |
| `BACKUP_REQUIRE_RESTORE_VERIFICATION` | restore proof | да, `True` | production forced; реализовано | нет | нет |
| `BACKUP_TARGET_URI` | `s3://bucket/prefix` | да | credential-free URI; без query/userinfo | нет | да |
| `BACKUP_PASSPHRASE` | inline encryption key | один из двух | 16..1024 символов, secret store, не в argv | генерируется | да (хранение) |
| `BACKUP_PASSPHRASE_FILE` | container passphrase path | один из двух | ровно `/run/backup-secret/backup_passphrase` | нет | нет |
| `BACKUP_PASSPHRASE_HOST_FILE` | host passphrase file | при file mode | absolute path, regular file, mode `0600`, не symlink | нет | да |
| `BACKUP_KEY_ID` | key rotation label | да | `v1`, `v2`, …; не секрет; связывать с key store | `v1` | нет |
| `BACKUP_COMMAND_TIMEOUT_SECONDS` | command timeout | нет | 3600 по умолчанию | свой | нет |
| `BACKUP_RETENTION_DAYS` | local rotation | нет | 30 production, 14 staging | 14 | да (политика) |
| `BACKUP_MIN_LOCAL_BACKUPS` | minimum local recovery set | нет | 3 по умолчанию; не удаляется retention | 3 | да (политика) |
| `BACKUP_VERIFY_MAX_AGE_HOURS` | remote object freshness | нет | 48 по умолчанию | свой | нет |
| `BACKUP_RESTORE_MAX_AGE_HOURS` | restore drill freshness | нет | 2160 (90 дней) по умолчанию | свой | да (политика) |
| `BACKUP_RESTORE_STALE_HOURS` | stale restore RUNNING cleanup | нет | 24 по умолчанию; источник защищён | свой | нет |
| `BA_BACKUP_STALE_HOURS` | readiness alert | нет | 48 по умолчанию | 48 | нет |
| `S3_ENDPOINT` | S3-compatible endpoint | да | только `https://`, без credentials/query | нет | да |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | static S3 creds | да | secret store; least privilege; оба обязательны | нет | да |
| `S3_CONNECT_TIMEOUT_SECONDS` / `S3_READ_TIMEOUT_SECONDS` | bounded S3 client | нет | 10/120 по умолчанию | свои | нет |
| `S3_MAX_ATTEMPTS` | bounded retries | нет | 3 по умолчанию | свои | нет |
| `S3_MAX_SINGLE_PUT_BYTES` | single PUT cap | нет | 5 GB (5 000 000 000 bytes); больше — fail-closed | свой | да (объём) |
| `S3_REGION`, `S3_BUCKET` | S3 location | нет | не секрет; bucket versioning/object lock | нет | да |

**Важно:** в ветке `security/BA-OFFSITE-BACKUP-REWORK-001`
`run_full_backup()` выполняет encryption/upload/verification, а
`restore_backup` — remote download/decrypt/restore в новую БД. Production
preflight требует явные `BACKUP_KEY_ID`, `S3_ENDPOINT`, `S3_ACCESS_KEY`,
`S3_SECRET_KEY`, passphrase и target. Реальные owner-значения, bucket
lifecycle/object lock и production restore drill ещё не предоставлены,
поэтому production backup status остаётся **BLOCKED**, а не «настроено».

## 7. Build, supply chain, browser gate

| Переменная | Назначение | Обяз. | Безопасное создание/хранение | Staging | Owner |
|---|---|---|---|---|---|
| `RELEASE_GIT_REF` | clean release ref | да | ветка `main` или `release/*`, для detached HEAD требуется имя тега или `refs/tags/<имя>`. Ссылка должна указывать на HEAD | не production | нет |
| `UV_VERSION` | uv pin | да | конкретная версия, не floating | свой | нет |
| `PYTHON_IMAGE` | Python base | да | `image@sha256:<digest>`, не `latest` | может быть tag | да (digest) |
| `NODE_IMAGE` | Node base | да | `image@sha256:<digest>`, не `latest` | может быть tag | да (digest) |
| `IMAGE_TAG` | release image | да (release.sh) | `sha-<full-git-sha>`, не `latest` | `staging` | нет |
| `PUBLISH_REQUIRE_BROWSER_AUTOTEST` | publish gate | да, `True` | plain flag; production default True | `False` сейчас | да (gate) |
| `BROWSER_AUTOTEST_ENABLED` | run browser test | да, `True` | plain flag; production default True | `False` сейчас | да |
| `BROWSER_AUTOTEST_URL` | browser service | нет | default `http://browser-autotest:8100/run` | compose default | нет |
| `BROWSER_AUTOTEST_TIMEOUT_SECONDS` | run deadline | нет | 30 по умолчанию, ≤ web timeout | свой | нет |
| `BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS` | stale evidence | нет | 7 дней по умолчанию (604800) | свой | да (политика) |
| `BROWSER_AUTOTEST_INSECURE_TLS` | allow self-signed | нет; если задана — `False` | preflight отклоняет `true` в production | `true` в dev | нет |
| `BROWSER_AUTOTEST_RESOLVER` | test DNS | нет | `nginx` в compose | `nginx` | нет |
| `SENTRY_DSN` / `SENTRY_ENV` | error reporting | нет | HTTPS DSN, фильтр `DiagnosticTransport`, среда production или staging | staging | да |
| `CDN_BASE_URL` | media CDN | нет | только HTTPS, если задан | пусто | да |
| `DB_POOL_ENABLED` / `DB_POOL_MIN` / `DB_POOL_MAX` | DB pool | нет | 2/8 по умолчанию; согласовать с нагрузкой | свой | нет |

Browser gate на production по умолчанию включён в `config/settings/prod.py`.
Публикация требует: `passed=True`, `kind=browser`, `playwright=True`, точный
`runtime_hash`, полный набор `portal_page/sdk_handshake/page_errors`, вложенные
`static` и `browser` с тем же hash, свежий `generated_at` и отсутствие errors.
Stale (по умолчанию >7 дней), future/invalid timestamp, отчёт другого hash,
неполный или failed отчёт отклоняются как `V_AUTOTEST_FAILED`.

`generated_at` формирует browser-autotest service. Если его часы опережают
web-узел более чем на 5 минут, публикации будут fail-closed; это не обход, а
простой. Нужен NTP/clock-skew alert на browser-контейнере и web-узле.

Supply chain на целевом SHA:

- Python: `uv sync --frozen` + `uv.lock`; `UV_VERSION` обязателен и проверяется.
- npm: `package-lock.json` с `registry.npmjs.org` и `integrity`; Dockerfile
  использует `npm ci` (исправлено в этом пакете), а не floating `npm install`.
- Base images: db/nginx/redis pin'ятся digest'ами; Python/Node digest обязателен
  в production preflight.
- Playwright: Python package из `uv.lock`; Chromium ставится на build из
  официального Playwright CDN. Нужен allowlist CDN и проверка версии; зеркало
  допустимо только с письменным approval и зафиксированным provenance.
- `Dockerfile.vps`/`compose.vps*.yml` — server-local overlays вне Git; содержат
  зеркала (`registry.npmmirror.com`) как обходной путь. В production их нельзя
  использовать без проверки/approval; tracked Dockerfile остаётся эталоном.
- `.dockerignore` исключает `.env*`, `certs/`, `creds/`, бэкапы, отчёты, `.git`
  и тесты; build context не должен содержать секретов.

## 8. Runtime gate: измерения staging и обязательная e2e-проверка

Исторические замеры на staging для коммита `8f1d7aa` через
`auth_request` + Nginx + Django. Для каждого кандидата в релиз повторить
замеры на его сборке и сохранить результат вместе с идентификатором коммита.

- 200 последовательных запросов существующего asset: p50 ≈ 6.0 ms,
  p95 ≈ 8.5 ms, p99 ≈ 11.9 ms.
- 100 уникальных вложенных asset: p50 ≈ 5.9 ms, p95 ≈ 7.4 ms, p99 ≈ 10.7 ms
  (404 на отсутствующих файлах, gate всё равно выполняется).
- 8 параллельных клиентов × 50 запросов: p50 ≈ 21.5 ms, p95 ≈ 68.7 ms,
  p99 ≈ 76.8 ms.
- 50 повторов одного asset: каждый запрос дал отдельный gate 204; approval
  cache отсутствует. Счётчик gate-запросов вырос ровно на 771 при 771
  запросе, то есть один gate на asset.
- В изолированном тесте `tests/e2e/test_production_runtime_gate_e2e.py`
  при остановке Redis текущая игра должна оставаться доступной, а старая
  версия должна возвращать HTTP 403. При остановке PostgreSQL или Gunicorn
  Nginx должен прекратить выдачу игры. Приложить результат CI к релизу.
- Кэширование не включено: безопасная инвалидация при publish/unpublish/
  rollback/rights изменениях не доказана. Оставляем fail-closed и измеренную
  capacity; кэш — отдельное решение после нагрузочного теста.

## 9. Backup/restore: факты и решение владельца

Локальный backup staging: `ba-20261212T061554Z.dump`, 324 220 B,
SHA-256 `c28f42f5c25be16a1d636026bd7ab166a7e01a553caf0aac475e759db7cbac16`,
`pg_restore -l` — 560 строк. Реальный restore в отдельную
`ba_restore_gate_20261212` прошёл; проверены `django_migrations` (97),
`accounts_user` (9), `catalog_game` (7), `catalog_game_version` (9),
`catalog_game_translation` (12), `gameplay_session` (34),
`gameplay_result` (3), `gameplay_leaderboard_entry` (1),
`crm_backup_run` (3), published games (3). Временная БД удалена; staging БД
не изменялась.

Оценка хранения (консервативно, dump ≈ 2–5% размера БД):

| Размер БД | Один dump | 30 daily | 90 daily | 30 daily + 12 monthly |
|---|---:|---:|---:|---:|
| 10 GB | 0.3–0.5 GB | 9–15 GB | 27–45 GB | 12–21 GB |
| 50 GB | 1.5–2.5 GB | 45–75 GB | 135–225 GB | 60–105 GB |
| 200 GB | 6–10 GB | 180–300 GB | 540–900 GB | 240–420 GB |

Рекомендуемый минимум: 30 daily + 12 monthly, versioning + object lock,
отдельный регион/аккаунт, client-side encryption. Суточный dump без WAL оставляет риск
потери суток данных. Для RPO ≤15 минут требуется PITR и контроль задержки архива.

Off-site target minimum: S3-compatible HTTPS, versioning, object lock/immutable
retention, lifecycle, MFA delete, least-privilege access key, separate
credential store, quarterly restore drill with checksum and app-level smoke.
Ключ шифрования хранится отдельно от backup; passphrase file mode `0600`;
ротация по `BACKUP_KEY_ID`; restore сначала в temp DB, затем проверка
структуры/количеств и только потом согласованное восстановление.

## 10. Остаточные blockers

1. Для внешних копий требуется подключить хранилище и проверить его политику
   через `backup_policy_check`. Затем загрузить зашифрованную копию и подтвердить
   восстановление из внешнего источника в отдельную БД по
   [инструкции](production_backup_offsite.md). Локальная проверка подтверждает
   только восстановление локального файла.
2. Production browser gate не проверялся на production-топологии; staging
   flags намеренно `False`.
3. Production SMTP/DNS/TLS/owner credentials не предоставлены.
4. SSH key hygiene и cloud-init `NOPASSWD` — owner decision/ops.
5. Официальные npm/Playwright источники либо approved mirrors.
6. Независимая security review финального diff и CI на точном SHA.
7. Продуктовая/юридическая приёмка и права на игры — только владелец.

## 11. Следующий шаг

После получения owner-решений: заполнить `.env.production` из secret store,
выполнить `release.sh` на чистом release SHA в отдельном production compose
project, проверить `/healthz`/`/readyz`, runtime gate, browser gate, backup
upload/restore и rollback. До этого статус — **не Production Ready**.

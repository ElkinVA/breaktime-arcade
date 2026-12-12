# Production build и supply chain

Дата: 2026-12-12. Исходный commit: `8f1d7aa6e197ca59b79e31056087bcb32e02069f`.
Документ фиксирует воспроизводимый план сборки и provenance. Production build
в рамках этого пакета не запускался.

## 1. Что уже зафиксировано

- Python: `uv.lock`; `Dockerfile` выполняет `uv sync --frozen`; `UV_VERSION`
  обязателен и проверяется `production_lib.sh`.
- npm: `package-lock.json` (lockfileVersion 3) содержит точные версии,
  `resolved` на `https://registry.npmjs.org` и `integrity`; в этом пакете
  Dockerfile переведён с floating `npm install` на `npm ci`.
- Base images: production preflight требует `PYTHON_IMAGE`/`NODE_IMAGE` с
  `@sha256:` и запрещает `:latest`; `compose.prod.yml` пинит digest'ами
  PostgreSQL и Nginx, base compose — Redis.
- `.dockerignore` исключает `.git`, `.env*`, `certs/`, `creds/`, бэкапы,
  отчёты, тесты, `technical_specification/` и локальные скрипты.
- `compose.prod.yml` использует готовый `ba/app:${IMAGE_TAG}`; `release.sh`
  выставляет `IMAGE_TAG=sha-<full-git-sha>` и собирает из clean worktree.
- Browser: Python Playwright пакет приходит из `uv.lock`; Chromium ставится
  на build через `python -m playwright install --with-deps
  chromium-headless-shell`.

## 2. Reproducible build plan

1. Клонировать/использовать clean worktree на точном release SHA.
2. Проверить `git status --porcelain` — пусто; `git rev-parse HEAD` — 40 hex.
3. Заполнить `.env.production` из secret store; не коммитить.
4. Убедиться, что `PYTHON_IMAGE`, `NODE_IMAGE` — digest-pinned; `UV_VERSION`
   — конкретная версия; `RELEASE_GIT_REF` совпадает с HEAD.
5. Запустить `infra/scripts/release.sh` (preflight → build → migrate/static →
   smoke). Не использовать ручной `docker compose build` в обход preflight.
6. Записать `IMAGE_TAG`, image digest (`docker image inspect --format
   '{{index .RepoDigests 0}}'`), git SHA и результат smoke в release evidence.
7. Для повторной сборки использовать те же lock-файлы и digest-пины; при
   изменении любого из них — новый release SHA, не переиспользовать старый tag.
8. Дополнительно (рекомендуется): `docker sbom`/`syft` или `docker scout` для
   SBOM и проверки известных CVE; политика обновления base images — отдельный
   регулярный процесс.

## 3. Официальные источники и сетевые домены

Минимально необходимые источники:

- Docker Hub (`docker.io`) или настроенный registry mirror для base images;
- PyPI (`pypi.org`, `files.pythonhosted.org`) для `uv` и Python packages;
- `registry.npmjs.org` для npm packages из lockfile;
- официальный Playwright CDN для Chromium (точный host зависит от версии
  Playwright; проверить по `playwright install --dry-run` и зафиксировать в
  release evidence);
- Debian apt (`deb.debian.org`, `security.debian.org`) и
  `apt.postgresql.org` для PostgreSQL 18 client;
- при использовании Sentry/SMTP/S3 — соответствующие HTTPS endpoints.

Если сеть VPS требует зеркала, зеркало должно быть письменно утверждено
владельцем, с фиксированным URL, TLS и проверкой checksum/provenance. В Git
нельзя добавлять непроверенные зеркала.

Фактическая проверка на этом VPS: прямой `npm ci` с `registry.npmjs.org`
завершился ETIMEDOUT; тот же `npm ci` с временным `registry.npmmirror.com`
установил 32 пакета и собрал `static/dist/app.css` (26 608 байт). Это
подтверждает lockfile, но не отменяет требования owner-approval для mirror в
production build.

## 4. Server-local overlays

`Dockerfile.vps`, `compose.vps.yml`, `compose.vps-staging.yml` находятся вне
Git и являются обходным путём для конкретного VPS. В `Dockerfile.vps`
используются `registry.npmmirror.com` и Playwright mirror. Риски:

- provenance зеркал не подтверждён;
- зеркало может отдавать другие версии/содержимое;
- сборка перестаёт быть воспроизводимой по tracked Dockerfile;
- staging-образ и production-образ могут расходиться.

Решение: production собирать tracked `Dockerfile` с официальных источников
(или с approved mirror, зафиксированного в отдельном ops-документе). Overlay
не добавлять в Git без review; не считать staging-сборку доказательством
production provenance.

## 5. Build secrets и context

- Build args не должны содержать секретов: только image refs, `UV_VERSION`,
  `INSTALL_DEV`.
- `DJANGO_SECRET_KEY=build-only` используется только для `collectstatic` и не
  является production-секретом.
- `.dockerignore` должен оставаться в силе; перед сборкой проверить, что в
  context нет `.env`, `certs/`, `creds/`, дампов и отчётов.
- Не передавать private keys/passphrase в build args, layers или logs.
- После сборки проверить, что в image нет `.env*`, `creds/`, `certs/`,
  backup-файлов и тестовых данных.

## 6. Проверки перед production

- [ ] `npm ci` проходит на чистом lockfile.
- [ ] `uv sync --frozen` проходит.
- [ ] `python manage.py check`, `makemigrations --check --dry-run`.
- [ ] Targeted tests + CI на точном SHA.
- [ ] Image digest и SBOM записаны.
- [ ] Playwright Chromium версия совпадает с ожидаемой; browser smoke проходит
      в production-топологии.
- [ ] Нет непроверенных зеркал в tracked-файлах.
- [ ] Owner утвердил источники/зеркала и digest-пины.

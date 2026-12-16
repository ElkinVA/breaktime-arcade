#!/usr/bin/env bash
# Run the release image on disposable volumes, with no host ports or deployment env.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
project="ba-drill-$(openssl rand -hex 8)"
tag=${IMAGE_TAG:-ci}
overrides=()
if [[ -n ${BA_TEST_DB:-} ]]; then
    overrides=(-f "$PWD/scripts/ci/compose.yml")
fi
stack() {
    docker compose -p "$project" --env-file .env.staging --profile browser-autotest \
        -f compose.yml -f compose.staging.yml -f qa.yml "${overrides[@]}" "$@"
}
cleanup() {
    cd "$work"
    if [[ -f qa.yml ]]; then
        stack --profile '*' down -v
    fi
    rm -rf -- "$work"
}
trap cleanup EXIT
mkdir -p "$work"/{infra/nginx,infra/scripts,certs,zips}
cp compose{,.staging}.yml "$work/"
cp infra/scripts/gen_staging_env.sh "$work/infra/scripts/"
cp infra/nginx/{staging.conf.j2,staging-robots.txt,autotest.conf.template} "$work/infra/nginx/"
for game in neon_snake whos_undercover whos_undercover_live; do
    python3 "games-src/$game/pack.py" --output "$work/zips/$game.zip"
done
cd "$work"
touch .env
STAGING_DOMAIN=staging.test STAGING_GAMES_DOMAIN=games.staging.test STAGING_PORT=18444 \
    bash infra/scripts/gen_staging_env.sh >/dev/null
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 2 \
    -subj /CN=staging.test -addext 'subjectAltName=DNS:staging.test,DNS:*.games.staging.test' \
    -keyout certs/staging.test-key.pem -out certs/staging.test.pem
# The enclosing temporary directory is mode 0700. Allow container UIDs to read fixtures.
chmod 644 certs/*
pin=$(openssl x509 -in certs/staging.test.pem -pubkey -noout | openssl pkey -pubin -outform der |
    openssl dgst -sha256 -binary | base64 -w0)
cat >>.env.staging <<ENV

BROWSER_AUTOTEST_CERT_SPKI=$pin
BROWSER_AUTOTEST_ENABLED=True
PUBLISH_REQUIRE_BROWSER_AUTOTEST=True
BROWSER_AUTOTEST_TIMEOUT_SECONDS=45
ENV
set -a
. ./.env.staging
set +a
export IMAGE_TAG="$tag"
export GAMES_DOMAIN_REGEX='games\.staging\.test'
envsubst '${STAGING_DOMAIN} ${STAGING_ALLOW_IP} ${SSL_CERT} ${SSL_KEY} ${GAMES_DOMAIN_REGEX} ${PORTAL_ORIGIN}' <infra/nginx/staging.conf.j2 >infra/nginx/staging.conf
cat >qa.yml <<EOF
services:
  web:
    volumes:
      - ./zips:/qa-zips:ro
  nginx:
    image: nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6
    ports: !reset []
  mailpit:
    ports: !reset []
networks:
  edge:
    ipam: !reset {}
  internal:
    ipam: !reset {}
  autotestnet:
    ipam: !reset {}
  zipnet:
    ipam: !reset {}
EOF
stack config --format json | python3 -c '
import sys,json
services=json.load(sys.stdin)["services"]
assert all(not service.get("ports") for service in services.values())
'
stack up -d --no-build --wait --wait-timeout 300 web zip-worker nginx autotest-gateway browser-autotest
# Use loopback in nginx's namespace so the probe also exercises the IP allowlist.
docker run --rm -i --network "container:$(stack ps -q nginx)" \
    -v "$work/certs/staging.test.pem:/test.pem:ro" --entrypoint python "ba/app:$IMAGE_TAG" - <<'PY'
import http.client
import socket
import ssl

context = ssl.create_default_context(cafile="/test.pem")
def fetch(host, path):
    c = http.client.HTTPSConnection(host, 8443, context=context, timeout=5)
    c._create_connection = lambda addr, *args: socket.create_connection(("127.0.0.1", addr[1]), 5)
    c.request("GET", path)
    response = c.getresponse()
    response.read()
    c.close()
    return response.status

assert fetch("staging.test", "/en/") == 401
for host in ("staging.test", "preview.games.staging.test", "neon-snake.games.staging.test"):
    for prefix in ("draft-runtime", "candidate-runtime/00000000-0000-4000-8000-000000000000"):
        assert fetch(host, f"/{prefix}/DRILL_TICKET_42/index.html") == 404
print("Portal protected and six external preview requests denied")
PY
stack logs --no-log-prefix nginx | python3 -c '
import sys
logs = sys.stdin.read()
assert logs.count("\"status\":404") >= 6, "missing nginx access records"
assert "DRILL_TICKET_42" not in logs, "preview ticket in nginx logs"
'
stack exec -T web python manage.py shell -c "$(cat <<'PY'
import hashlib
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.utils import timezone

from apps.catalog.models import Game, GameVersion, Genre
from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services.browser_client import run_browser_autotest
from apps.pipeline.services.candidate_runtime import runtime_url
from apps.pipeline.services.importer import import_package
from apps.pipeline.services.publishing import autotest_passed

assert settings.BROWSER_AUTOTEST_ENABLED and settings.PUBLISH_REQUIRE_BROWSER_AUTOTEST
assert not settings.BROWSER_AUTOTEST_INSECURE_TLS
for code in ("arcade", "casual"):
    Genre.objects.get_or_create(code=code)
for path in sorted(Path("/qa-zips").glob("*.zip")):
    data = path.read_bytes()
    result = import_package(data, original_filename=path.name)
    assert result.ok and result.version, path.name
    version = result.version
    version.refresh_from_db()
    assert version.package_hash == hashlib.sha256(data).hexdigest()
    assert version.e2e_report["runtime_hash"] == version.runtime_hash
    assert autotest_passed(version, require_browser=True)
    print("Imported", path.name, flush=True)

rows = list(GameVersion.objects.all())
assert len(rows) == GameVersionCandidate.objects.count() == 3
for i, version in enumerate(rows):
    assert not autotest_passed(version, now=timezone.now()+timedelta(days=8))
    wrong = deepcopy(version)
    wrong.e2e_report = rows[i-1].e2e_report
    assert not autotest_passed(wrong)
    missing = deepcopy(version)
    missing.e2e_report["browser"]["checks"] = []
    assert not autotest_passed(missing)
    url = runtime_url(version.candidate)
    check = run_browser_autotest(
        host_label=version.game.host_label, runtime_hash=version.runtime_hash,
        game_id=version.game.technical_id, game_version=version.semver,
        portal_origin=settings.PORTAL_ORIGIN, games_domain=settings.GAMES_DOMAIN,
        timeout_seconds=45, runtime_url=url,
    )
    assert check.passed
    assert url.split("/")[-2] not in str(check.report)
    print("Verified private candidate", version.game.technical_id, flush=True)
assert not Game.objects.filter(status="published").exists()
connection.close()
connection.close_pool()
PY
)"

set -euo pipefail
umask 077

: "${APP_IMAGE:?}" "${DB_IMAGE:?}" "${CACHE_IMAGE:?}" "${PROXY_IMAGE:?}" "${SOCKET_DIR:?}" "${MINUTES:?}"
[[ $SOCKET_DIR =~ ^/tmp/ba-s4-[0-9a-f]{24}$ ]]
[[ $SCENARIO =~ ^s[1234]$ ]]
[[ $CATALOG_TERMS =~ ^[01]$ ]]
[[ $POOL_MAX =~ ^[234]$ ]]
[[ $MINUTES =~ ^([1-9]|[12][0-9]|30)$ ]]
for img in "$APP_IMAGE" "$DB_IMAGE" "$CACHE_IMAGE" "$PROXY_IMAGE"; do
    [[ $img =~ ^sha256:[0-9a-f]{64}$ ]]
done
tag=$APP_IMAGE
db_image=$DB_IMAGE
redis_img=$CACHE_IMAGE
nginx_img=$PROXY_IMAGE
drill_docker(){ sudo -n docker "$@"; }
label="ba.s4=${SOCKET_DIR##*/}"
mkdir -m 700 "$SOCKET_DIR"
cleanup(){
    # Never copy raw nginx diagnostics (paths, request details) to the client.
    if [ -n "${proxy:-}" ]; then
        drill_docker logs "$proxy" 2>&1 | awk '
            /upstream prematurely closed/ {closed++}
            /Connection reset by peer/ {reset++}
            /Connection refused/ {refused++}
            /worker_connections are not enough/ {capacity++}
            /upstream timed out/ {timeout++}
            END {printf "nginx closed=%d reset=%d refused=%d capacity=%d timeout=%d\n",
                  closed, reset, refused, capacity, timeout}
        ' >&2 || true
    fi
    for container in "${app:-}" "${proxy:-}" "${cache:-}" "${tmpdb:-}"; do
        if [ -n "$container" ]; then drill_docker stop -t 5 "$container" >/dev/null 2>&1 || true; fi
    done
    unlink "$SOCKET_DIR/edge/s4.sock" 2>/dev/null || true
    rmdir "$SOCKET_DIR/edge" "$SOCKET_DIR"
    remaining=$(drill_docker ps -aq --filter "label=$label")
    test -z "$remaining"
    echo "Temporary drill containers and sockets removed" >&2
}
trap cleanup EXIT
mkdir -m 733 "$SOCKET_DIR/edge"
tmpdb=$(drill_docker run --label "$label" --rm -d \
    --network none --cpus 1 --memory 640m \
    --tmpfs /var/lib/postgresql:rw,size=300m \
    -e POSTGRES_DB=rank_drill -e POSTGRES_USER=ba -e POSTGRES_HOST_AUTH_METHOD=trust "$db_image")
cache=$(drill_docker run --label "$label" --rm -d \
    --network "container:$tmpdb" --cpus 0.4 --memory 128m \
    "$redis_img" redis-server --bind 127.0.0.1 --save "" --appendonly no)
for i in $(seq 1 45); do
    if drill_docker exec "$tmpdb" pg_isready -U ba -d rank_drill -h 127.0.0.1 >/dev/null; then
        break
    fi
    sleep 1
done
drill_docker exec "$tmpdb" pg_isready -U ba -d rank_drill -h 127.0.0.1 >&2
proxy=$(drill_docker run --label "$label" \
    --mount "type=bind,src=$SOCKET_DIR/edge,dst=/edge" --rm -d --memory 128m --cpus 0.45 \
    --network "container:$tmpdb" \
    --tmpfs /tmp:rw,uid=101,gid=101 \
    --entrypoint sh "$nginx_img" -c 'while [ ! -f /tmp/start ]; do sleep 0.3; done; exec nginx -c /tmp/nginx.conf -g "daemon off;"')
python3 - <<'PY' | drill_docker exec -i "$proxy" sh -c 'cd /tmp && tar -xf - && touch start'
import tempfile, tarfile, subprocess, sys
from pathlib import Path

with tempfile.TemporaryDirectory() as name:
    p = Path(name)
    subprocess.run(
        [
            "openssl",
            "req",
            "-new",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            "key.pem",
            "-out",
            "cert.pem",
        ],
        cwd=p,
        check=True,
        stderr=subprocess.DEVNULL,
    )
    (p / "nginx.conf").write_text("""
worker_processes 1;
pid /tmp/pid;
error_log stderr error;
events { worker_connections 512; }
http {
    access_log off;
    client_body_temp_path /tmp/body;
    proxy_temp_path /tmp/proxy;
    fastcgi_temp_path /tmp/fastcgi;
    uwsgi_temp_path /tmp/uwsgi;
    scgi_temp_path /tmp/scgi;
    keepalive_timeout 65;
    gzip on;
    gzip_min_length 1024;
    gzip_types text/css text/javascript application/javascript application/json image/svg+xml;
    upstream django {
        server 127.0.0.1:8000;
        keepalive 16;
        # Drop idle sockets before Gunicorn's two-second keepalive expires.
        keepalive_timeout 1s;
    }
    server {
        listen unix:/edge/s4.sock ssl;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_certificate /tmp/cert.pem;
        ssl_certificate_key /tmp/key.pem;
        location = /ping { return 204; }
        location / {
            proxy_pass http://django;
            proxy_http_version 1.1;
            proxy_read_timeout 90s;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-Proto https;
            proxy_set_header X-Forwarded-For $http_x_drill_ip;
            proxy_set_header X-Forwarded-Host $host;
            proxy_set_header X-Request-ID $request_id;
            proxy_set_header Connection "";
            proxy_hide_header X-Drill-Proxy;
            add_header X-Drill-Proxy $request_time always;
            add_header X-Upstream-Headers $upstream_header_time always;
            add_header X-Drill-Secure $ssl_protocol always;
        }
    }
}
""")
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as tar:
        for f in p.iterdir():
            tar.add(f, arcname=f.name)
PY
cert=$(drill_docker exec "$proxy" cat /tmp/cert.pem|base64 -w0)

app=${SOCKET_DIR##*/}
timeout "$((MINUTES*60+240))" sudo -n docker run --label "$label" --name "$app" \
    -e DRILL_WSGI="$DRILL_WSGI" -e CATALOG_TERMS="$CATALOG_TERMS" -e SCENARIO="$SCENARIO" -e MINUTES="$MINUTES" \
    --rm -i \
    --network "container:$tmpdb" --memory 1024m --cpus 2 \
    -e CELERY_BROKER_URL=redis://127.0.0.1:6379/2 \
    -e REDIS_CACHE_URL=redis://127.0.0.1:6379/1 -e REDIS_THROTTLE_URL=redis://127.0.0.1:6379/0 \
    --entrypoint python -e TEST_TLS_CERT="$cert" -e DB_POOL_MIN=2 -e DB_POOL_MAX="$POOL_MAX" \
    -e CELERY_ZIP_BROKER_URL=redis://127.0.0.1:6379/3 \
    -e DJANGO_SETTINGS_MODULE=config.settings.staging -e DJANGO_ALLOWED_HOSTS=127.0.0.1,portal.test \
    -e DATABASE_URL=postgres://ba:ba@127.0.0.1:5432/rank_drill \
    -e DJANGO_SECRET_KEY="$(openssl rand -hex 48)" \
    "$tag" -uc "$FIXTURE"

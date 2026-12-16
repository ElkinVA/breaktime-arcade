#!/usr/bin/env bash
# Synthetic drill only. No network, host mounts, credentials or existing clusters.
set -euo pipefail
docker run --rm -i --network none --user postgres --tmpfs /tmp:rw,size=1g,mode=1777 \
  --entrypoint bash postgres:18 -seu <<'DRILL'
set -o pipefail
cd /tmp
export PGHOST=/tmp PGPORT=55432 PGUSER=postgres PGDATABASE=postgres
sql() { psql -X -At -v ON_ERROR_STOP=1 -c "$1"; }
trap 'tail -n 25 /tmp/*.log >&2 || true' ERR
mkdir archive
initdb -D source -A trust >/dev/null
cat >>source/postgresql.conf <<'CONF'
listen_addresses = ''
unix_socket_directories = '/tmp'
port = 55432
archive_mode = on
archive_command = 'test ! -f /tmp/archive/%f && cp %p /tmp/archive/%f.tmp && mv /tmp/archive/%f.tmp /tmp/archive/%f'
CONF
pg_ctl -D source -l /tmp/source.log -w start
sql 'CREATE TABLE markers(id int PRIMARY KEY); INSERT INTO markers VALUES (1)'
pg_basebackup -D base --wal-method=stream --checkpoint=fast
pg_verifybackup base
sql 'SELECT pg_switch_wal()'
sql 'INSERT INTO markers VALUES (2)'
segment=$(sql "SELECT pg_walfile_name(pg_create_restore_point('before_loss'))")
[[ $segment =~ ^[0-9A-F]{24}$ ]]
test ! -e "base/pg_wal/$segment"
sql 'INSERT INTO markers VALUES (3)'
test "$(sql 'SELECT array_agg(id ORDER BY id) FROM markers')" = '{1,2,3}'
sql 'SELECT pg_switch_wal()'
for i in {1..100}; do
  if test -s "archive/$segment"; then break; fi
  sleep 0.2
done
test -s "archive/$segment"
pg_ctl -D source -m fast -w stop

export PGPORT=55433
cat >>base/postgresql.auto.conf <<'CONF'
port = 55433
hot_standby = off
archive_mode = off
restore_command = 'echo %f >>/tmp/requests && cp /tmp/archive/%f %p'
recovery_target_name = 'before_loss'
recovery_target_action = 'promote'
CONF
touch base/recovery.signal
# A missing WAL segment must prevent promotion, even with the base backup intact.
cp -a base broken
mv "archive/$segment" withheld
pg_ctl -D broken -l /tmp/broken.log -W start
for i in {1..150}; do
  if grep -q 'database system is shut down' broken.log && test ! -e broken/postmaster.pid; then break; fi
  sleep 0.2
done
test ! -e broken/postmaster.pid
grep -q 'recovery ended before configured recovery target was reached' broken.log
grep -Fxq "$segment" requests
mv withheld "archive/$segment"
pg_ctl -D base -l /tmp/recovered.log -w -t 30 start
for i in {1..150}; do
  if pg_isready -q; then break; fi
  sleep 0.2
done
test "$(sql 'SELECT pg_is_in_recovery()')" = f
test "$(sql 'SELECT array_agg(id ORDER BY id) FROM markers')" = '{1,2}'
sql 'INSERT INTO markers VALUES (4)'
pg_ctl -D base -m fast -w stop
echo "PASS missing WAL rejected, recovered rows 1 and 2, excluded row 3, accepted write ($SECONDS s)"
DRILL

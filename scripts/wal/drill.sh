#!/usr/bin/env bash
# Disposable PostgreSQL 18 only. No host ports, mounts or existing data.
set -Eeuo pipefail
trap 'echo "FAILED at line $LINENO" >&2' ERR
cd "$(dirname "$0")"
image=${BA_TEST_DB:-postgres:18@sha256:b9f6b8ff03b62f3cfd9d9ba3fe56226a9991c79d3fb46fd46536263bf02be553}
delay=${1:-15}
[[ "$delay" =~ ^[1-9][0-9]{0,3}$ ]] && ((delay <= 3600)) || exit 2
slot=drill_wal
source ./monitor.sh
observer=
network=$(docker network create --internal "wal-lab-$(date +%s)-$$")
nodes=()
cleanup() {
  for id in "${nodes[@]}"; do docker stop -t 3 "$id" >/dev/null 2>&1 || true; done
  docker network rm "$network" >/dev/null
}
trap cleanup EXIT
node() {
  local id
  id=$(docker run -d --rm --init --user postgres --network "$1" --memory 512m --cpus 1 \
    --tmpfs /tmp:rw,size=384m,mode=1777 --entrypoint sleep "$image" infinity)
  nodes+=("$id")
  printf -v "$2" %s "$id"
}
node "$network" source_id
node "$network" receiver_id
src() { docker exec -i "$source_id" "$@"; }
sink() { docker exec -i "$receiver_id" "$@"; }
sql() { src psql -XqAt -v ON_ERROR_STOP=1 -h /tmp -d postgres -c "$1" </dev/null; }
observe() { src psql -XqAt -U observer -v ON_ERROR_STOP=1 -h /tmp -d postgres -v wal_slot="$slot" <observe.sql; }
sample() { awk -v name="ba_wal_$1" '$1 == name {print $2}' <<<"$stats"; }
addr=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$source_id")
src bash -seu <<'SOURCE'
cd /tmp
initdb -D primary --wal-segsize=1 -A trust >/dev/null
echo "host replication receiver samenet trust" >>primary/pg_hba.conf
echo "listen_addresses='*'
unix_socket_directories='/tmp'
wal_sender_timeout='8s'
wal_keep_size=0
max_slot_wal_keep_size='128MB'" >>primary/postgresql.conf
pg_ctl -D primary -l /tmp/primary.log -w start
SOURCE
sql "CREATE ROLE receiver LOGIN REPLICATION; CREATE ROLE observer LOGIN IN ROLE pg_monitor"
tar -cf - collect.sh observe.sql | src tar -C /tmp -xf -
src env PGHOST=/tmp PGUSER=observer PGDATABASE=postgres bash /tmp/collect.sh "$slot" /tmp
src grep -Fx 'ba_wal_slot_usable 0' /tmp/skipster_wal.prom
stats=$(observe)
test "$(sample slot_usable)" = 0
sql "CREATE TABLE markers(id integer PRIMARY KEY); INSERT INTO markers VALUES (1)"
sql "SELECT slot_name FROM pg_create_physical_replication_slot('$slot',true)"
sink mkdir /tmp/archive
start_receiver() {
  docker exec -d "$receiver_id" bash -c 'echo $$ > /tmp/pid; exec pg_receivewal -h "$1" -U receiver -D /tmp/archive --slot="$2" --synchronous --no-loop --status-interval=1 > /tmp/stream.log 2>&1' bash "$addr" "$slot"
}
await_flush() {
  local goal=$1
  for _ in {1..60}; do
    if [[ $(sql "SELECT count(*) FROM pg_stat_replication r JOIN pg_replication_slots s ON s.active_pid=r.pid WHERE s.slot_name='$slot' AND r.state='streaming' AND r.flush_lsn >= '$goal'") = 1 ]]; then return; fi
    sleep 0.5
  done
  sink tail /tmp/stream.log
  return 1
}
stop_receiver() {
  # Simulate a receiver crash even if the network loss left it blocked in libpq.
  # The PID namespace and archive belong exclusively to this disposable node.
  sink bash -ec 'p=$(cat /tmp/pid)
    if test -e "/proc/$p/comm"; then
      grep -qx pg_receivewal "/proc/$p/comm"
      kill -KILL "$p" || test ! -e "/proc/$p"
      for i in {1..50};do if ! test -d "/proc/$p";then break;fi;sleep 0.1;done
      test ! -d "/proc/$p"
    fi
    for file in /proc/[0-9]*/comm; do
      if grep -qx pg_receivewal "$file" 2>/dev/null; then exit 1; fi
    done
    echo "receiver stopped, no concurrent writer"'
}
start_receiver
sql "SELECT pg_switch_wal()"
await_flush "$(sql 'SELECT pg_current_wal_flush_lsn()')"
sink pg_basebackup -h "$addr" -U receiver -D /tmp/base -X stream --checkpoint=fast
sink pg_verifybackup /tmp/base
# A switch can leave the flush position before zero padding at the file boundary.
sql "SELECT pg_create_restore_point('baseline')"
await_flush "$(sql 'SELECT pg_current_wal_flush_lsn()')"
stats=$(observe)
test "$(sample streaming)" = 1
echo "$stats"
if ((delay >= 900)); then start_monitor; fi
echo "baseline streaming, verified physical base"
# Sever the receiver's only network path. Keep writing on the source.
docker network disconnect "$network" "$receiver_id"
lost=$SECONDS
for _ in {1..25}; do
  stats=$(observe)
  if [[ $(sample streaming) = 0 ]]; then break; fi
  sleep 1
done
echo "$stats"
test "$(sample streaming)" = 0
test "$(sample slot_usable)" = 1
stop_receiver
if [[ -n $observer ]]; then publish_stats; fi
echo "stream loss visible after $((SECONDS-lost)) seconds"
sql 'SELECT pg_switch_wal()'
for n in 2 3 4; do
  sql "INSERT INTO markers VALUES ($n)"
  if [[ $n = 3 ]]; then middle=$(sql 'SELECT pg_walfile_name(pg_current_wal_flush_lsn())'); fi
  sql 'SELECT pg_switch_wal()'
done
[[ "$middle" =~ ^[0-9A-F]{24}$ ]]
stats=$(observe)
test "$(sample retained_bytes)" -ge 3145728
sink test ! -e "/tmp/archive/$middle"
echo "backlog while disconnected"
echo "$stats"
warned=0
risk=0
while (( SECONDS-lost < delay )); do
  remaining=$((delay-(SECONDS-lost)))
  if ((remaining > 0)); then sleep "$((remaining>30?30:remaining))"; fi
  sql 'INSERT INTO markers VALUES (10); DELETE FROM markers WHERE id=10'
  stats=$(observe)
  test "$(sample streaming)" = 0
  test "$(sample slot_usable)" = 1
  test "$(sample inactive_seconds)" -gt 0
  if [[ -n $observer ]]; then
    publish_stats
    if ((warned == 0 && SECONDS-lost >= 100)); then
      check_alerts down
      warned=$((SECONDS-lost))
    fi
    if ((risk == 0 && SECONDS-lost >= 690)); then
      check_alerts risk
      risk=$((SECONDS-lost))
    fi
  fi
  echo "offline elapsed=$((SECONDS-lost)) inactive=$(sample inactive_seconds) retained=$(sample retained_bytes)"
done
if [[ -n $observer ]]; then
  ((warned > 0 && warned < 300 && risk > 0 && risk < 900))
  echo "PASS observed alerts by seconds $warned and $risk"
fi
docker network connect "$network" "$receiver_id"
start_receiver
await_flush "$(sql 'SELECT pg_current_wal_flush_lsn()')"
sink test -s "/tmp/archive/$middle"
sql 'INSERT INTO markers VALUES (5)'
target=$(sql 'SELECT clock_timestamp()')
sleep 0.2
sql 'INSERT INTO markers VALUES (6)'
tail_lsn=$(sql 'SELECT pg_current_wal_flush_lsn()')
await_flush "$tail_lsn"
tail_segment=$(sql "SELECT pg_walfile_name('$tail_lsn')")
sink test -s "/tmp/archive/$tail_segment.partial"
test "$(sql 'SELECT array_agg(id ORDER BY id) FROM markers')" = '{1,2,3,4,5,6}'
stats=$(observe)
test "$(sample streaming)" = 1
if [[ -n $observer ]]; then
  publish_stats
  for _ in {1..40}; do
    if check_alerts healthy 2>/dev/null; then break; fi
    sleep 1
  done
  check_alerts healthy
fi
stop_receiver
echo "reconnected, target=$target, omitted=$middle, partial=$tail_segment"
echo "$stats"
docker network disconnect "$network" "$receiver_id"
docker stop -t 2 "$source_id" >/dev/null
unset 'nodes[0]'
echo "source removed"
# Import only the base and received WAL into two empty, networkless nodes.
recover() {
  local mode=$1 isolated
  node none isolated
  sink tar -C /tmp -cf - base archive | docker exec -i "$isolated" tar -C /tmp -xf -
  docker exec -i "$isolated" bash -seu -- "$mode" "$middle" "$target" "$tail_segment" <<'REPLAY'
cd /tmp
trap 'tail -20 /tmp/replay.log >&2 || true' ERR
pg_verifybackup base
test ! -e "base/pg_wal/$2"
test ! -e "base/pg_wal/$4"
test ! -e "archive/$2.partial"
test ! -e "archive/$4"
test -s "archive/$4.partial"
if [[ $1 = gap ]]; then mv "archive/$2" withheld; fi
cat >>base/postgresql.auto.conf <<CONF
listen_addresses=''
hot_standby=off
restore_command='echo %f >>/tmp/requests; cp /tmp/archive/%f %p || (cp /tmp/archive/%f.partial %p && echo %f >>/tmp/partial)'
recovery_target_time='$3'
recovery_target_action='promote'
CONF
touch base/recovery.signal
export PGHOST=/tmp PGDATABASE=postgres
if [[ $1 = gap ]]; then
  pg_ctl -D base -l /tmp/replay.log -W start
  for _ in {1..150}; do
    if grep -q 'database system is shut down' replay.log && test ! -e base/postmaster.pid; then break; fi
    sleep 0.2
  done
  test ! -e base/postmaster.pid
  grep -Fxq "$2" requests
  grep -q 'recovery ended before configured recovery target was reached' replay.log
  echo "PASS missing middle segment rejected before promotion"
else
  pg_ctl -D base -l /tmp/replay.log -w -t 30 start
  for _ in {1..150}; do
    if pg_isready -q; then break; fi
    sleep 0.2
  done
  grep -Fxq "$2" requests
  grep -Fxq "$4" requests
  grep -Fxq "$4" partial
  test "$(psql -XAt -v ON_ERROR_STOP=1 -c 'SELECT pg_is_in_recovery(), array_agg(id ORDER BY id) FROM markers')" = 'f|{1,2,3,4,5}'
  psql -X -v ON_ERROR_STOP=1 -c 'INSERT INTO markers VALUES (7)'
  pg_ctl -D base -m fast -w stop
  echo "PASS recovered rows 1-5 by time, omitted row 6, accepted new write"
fi
REPLAY
}
recover gap
recover complete
echo "PASS isolated WAL continuity drill in $SECONDS seconds"

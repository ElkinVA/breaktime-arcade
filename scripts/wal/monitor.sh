# Optional long drill only. Use a dedicated observer and the actual alert rules.
start_monitor() {
  observer=$(docker run --rm -d --network "$network" --network-alias observer --user 65534:65534 \
    --read-only --tmpfs /tmp:rw,size=8m,mode=1777 --memory 96m \
    "${BA_TEST_PYTHON:-python:3.14-slim-bookworm@sha256:b295aff0442bf828c71e01c8e6f4eab2076635fd84acc31099132efda6baffb7}" \
    python -m http.server 8000 --directory /tmp)
  nodes+=("$observer")
  publish_stats
  prometheus=$(docker run --rm -d --network "$network" --network-alias monitor \
    --memory 256m --cpus 0.5 --tmpfs /prometheus:rw,size=64m,mode=1777 \
    -v "$PWD:/lab:ro" \
    "${BA_TEST_PROM:-prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996}" \
    --config.file=/lab/prometheus.lab.yml --storage.tsdb.path=/prometheus)
  nodes+=("$prometheus")
  for _ in {1..30}; do
    if check_alerts healthy 2>/dev/null; then return; fi
    sleep 1
  done
  check_alerts healthy
  return 1
}
publish_stats() {
  docker exec -i "$observer" sh -ec 'cat >/tmp/sample && mv /tmp/sample /tmp/wal.txt' <<<"$stats"
}
check_alerts() {
  docker exec -i "$observer" python - "$1" <<'PY'
import json, sys, urllib.request
def get(path):
    with urllib.request.urlopen("http://monitor:9090/api/v1/"+path, timeout=3) as r:
        return json.load(r)["data"]
assert get("query?query=up")["result"][0]["value"][1]=="1"
rules=get("rules")["groups"][0]["rules"]
assert len(rules)==5 and all(r["health"]=="ok" and r["evaluationTime"]>0 for r in rules)
firing={r["name"] for r in rules if r["state"]=="firing"}
if sys.argv[1]=="healthy":
    assert not firing and all(r["state"]=="inactive" for r in rules)
    assert get("query?query=ba_wal_streaming")["result"][0]["value"][1]=="1"
else:
    assert "SkipsterWALDisconnected" in firing, firing
    assert "SkipsterWALObserverMissing" not in firing, firing
    if sys.argv[1]=="risk":
        assert "SkipsterWALRecoveryWindow" in firing, firing
print("live Prometheus",sys.argv[1],sorted(firing))
PY
}

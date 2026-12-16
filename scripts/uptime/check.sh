#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 check.py
docker run --rm --network none --entrypoint promtool \
  -v "$PWD:/check:ro" -w /check \
  "${BA_TEST_PROM:-prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996}" \
  test rules alerts.test.yml

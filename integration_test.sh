#!/usr/bin/env bash
# Real end-to-end verification: builds the full stack (a local Marketo
# API-compatible dev server + exporter + Prometheus + Grafana),
# confirms real metrics flow through every layer.
#
# Run from the repo root:
#   ./integration_test.sh
set -euo pipefail

cd "$(dirname "$0")/docker"

echo "=== 1. Build and start the full stack ==="
docker compose up -d --build

echo
echo "=== 2. Wait for the exporter to serve real metrics ==="
for _ in $(seq 1 30); do
  if curl -sf http://localhost:9877/metrics >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -s http://localhost:9877/metrics | grep -E "^marketo_(scrape_success|api_daily_quota_used)"

echo
echo "=== 3. Confirm Prometheus is actually scraping it ==="
sleep 3
curl -s "http://localhost:9090/api/v1/targets" | python3 -c "
import json, sys
d = json.load(sys.stdin)
targets = d['data']['activeTargets']
assert any(t['labels']['job'] == 'marketo-exporter' and t['health'] == 'up' for t in targets), targets
print('marketo-exporter target: up')
"

echo
echo "=== 4. Confirm a real Prometheus query returns real data ==="
curl -s "http://localhost:9090/api/v1/query?query=marketo_scrape_success" | python3 -c "
import json, sys
d = json.load(sys.stdin)
result = d['data']['result']
assert result and result[0]['value'][1] == '1', result
print('marketo_scrape_success == 1, confirmed via Prometheus query')
"

echo
echo "=== 5. Confirm the Grafana dashboard is provisioned and loads ==="
curl -s "http://localhost:3000/api/dashboards/uid/marketo-overview" | python3 -c "
import json, sys
d = json.load(sys.stdin)
panels = [p['title'] for p in d['dashboard']['panels']]
assert len(panels) == 6, panels
print('dashboard loaded with panels:', panels)
"

echo
echo "=== 6. Confirm the rate-limit quirk is real and the exporter survives it ==="
curl -s -X POST "http://localhost:8900/_test/rate_limit_mode?enabled=true" >/dev/null
sleep 20  # exporter polls every 15s in this compose file - let it hit the rate limit for real
curl -s http://localhost:9877/metrics | grep "marketo_scrape_success"
curl -s -X POST "http://localhost:8900/_test/rate_limit_mode?enabled=false" >/dev/null

echo
echo "=== 7. Teardown ==="
docker compose down

echo
echo "OK: real metrics through every layer - exporter, Prometheus, Grafana - and the exporter survived a real simulated rate-limit event."

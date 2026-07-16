# marketo-exporter

A Prometheus exporter for Marketo - API rate-limit/quota usage,
campaign errors, and sync/bulk-export health, on a Grafana dashboard.
Marketo has no infrastructure-as-code story (it's a SaaS marketing
tool, not something you provision), so instead this project treats it
as a dependency to *observe*, the same way you'd watch any other
third-party API your platform depends on.

```text
   Marketo REST API
         │
         ▼
  marketo_exporter (Python, Prometheus client)
         │
         ▼
     Prometheus  ──▶  Grafana dashboard
```

## Design principle: read-only, by design

**Every call this exporter makes is a `GET` request.**
`src/marketo_exporter/client.py` has no methods for `POST`/`PUT`/
`DELETE` at all - not a convention, a structural fact about the code.
An observability tool has no legitimate reason to write to the system
it's observing.

**Endpoints used**, all read-only:

| Endpoint | Purpose |
|---|---|
| `GET /identity/oauth/token` | OAuth2 client_credentials auth |
| `GET /rest/v1/stats/usage.json` | Daily API call usage |
| `GET /rest/v1/activities/pagingtoken.json` | Paging token for activity queries |
| `GET /rest/v1/activities.json` | Campaign run error activities (type 39) |
| `GET /rest/v1/campaigns.json` | Campaign list |
| `GET /rest/v1/bulk/leads/export/{id}/status.json` | Bulk export job status (optional) |

## The metrics

| Metric | Type | What it tells you |
|---|---|---|
| `marketo_api_daily_quota_used` / `_total` | Gauge | How close you are to the daily API limit |
| `marketo_api_requests_total{endpoint,status}` | Counter | This exporter's own call volume and error rate |
| `marketo_api_request_duration_seconds{endpoint}` | Histogram | API latency |
| `marketo_campaign_errors_total{campaign_name}` | Counter | Campaign flow-step failures |
| `marketo_last_successful_sync_timestamp` | Gauge | Time since the last completed bulk export |
| `marketo_scrape_success` | Gauge (1/0) | Whether the exporter itself is healthy |

## A real, documented API quirk this exporter handles

Marketo's REST API returns HTTP `200 OK` even when a request is
rejected - for rate limiting (error `606`), daily quota (`607`), or an
expired token (`602`). The actual outcome is in the response body's
`success` field, not the HTTP status:

```json
{ "requestId": "e42b#14272d07d78", "success": false, "errors": [{ "code": "606", "message": "Max rate limit exceeded" }] }
```

A client checking only the HTTP status would treat a throttled request
as if it succeeded. `client.py` checks `success`, not status - and on
an expired token, transparently refreshes and retries once. Both
behaviors are covered by automated tests. See
[`docs/02-Marketo-API-Rate-Limits-Explained.md`](./docs/02-Marketo-API-Rate-Limits-Explained.md)
for the full detail, including why the default poll interval (5
minutes) is deliberately conservative - this exporter's own polling
counts against the same shared daily quota as every other integration
on the account.

## Learn the concepts

| Chapter | Covers |
|---|---|
| [01 - Why Observe a SaaS Dependency](./docs/01-Why-Observe-a-SaaS-Dependency.md) | What this is (and isn't) for, and the real value over Marketo's own UI |
| [02 - Marketo API Rate Limits Explained](./docs/02-Marketo-API-Rate-Limits-Explained.md) | The 606/607/602 error codes, the 200-OK quirk, why polling interval matters |
| [03 - How This Exporter Works](./docs/03-How-This-Exporter-Works.md) | Architecture, verified endpoint shapes, real captured test output |

## Running it

```bash
pip install -e .

export MARKETO_IDENTITY_URL="https://<munchkin-id>.mktorest.com/identity"
export MARKETO_REST_URL="https://<munchkin-id>.mktorest.com/rest"
export MARKETO_CLIENT_ID="..."
export MARKETO_CLIENT_SECRET="..."
export DAILY_QUOTA_TOTAL="50000"   # from Admin > Integration > Web Services

marketo-exporter
# serves metrics on :9877/metrics
```

**Use a read-only-scoped Marketo API role.** Marketo supports custom
API-only user roles with restricted permissions - create one scoped to
read access on Leads/Campaigns/Activities and nothing else, so this
exporter's credentials can't do anything destructive even in
principle.

## Local development and testing

This repo includes a local Marketo-API-compatible development server
(`dev_server/`) that reproduces the real request/response shapes
described above, including the rate-limit and token-expiry behavior -
so the exporter's logic can be developed and verified without live
credentials.

```bash
./integration_test.sh
```

**Real captured output** (from an actual run of the full stack - exporter, Prometheus, Grafana):

```
=== 2. Wait for the exporter to serve real metrics ===
marketo_scrape_success 1.0
marketo_api_daily_quota_used 1234.0

=== 3. Confirm Prometheus is actually scraping it ===
marketo-exporter target: up

=== 4. Confirm a real Prometheus query returns real data ===
marketo_scrape_success == 1, confirmed via Prometheus query

=== 5. Confirm the Grafana dashboard is provisioned and loads ===
dashboard loaded with panels: ['Exporter Health', 'Daily API Quota Used', 'Time Since Last Successful Sync', 'Campaign Errors (rate, 5m)', 'Marketo API Requests by Endpoint/Status', 'API Request Duration (p95)']

=== 6. Confirm the rate-limit quirk is real and the exporter survives it ===
marketo_scrape_success 0.0   (during the simulated rate-limit window)
marketo_scrape_success 1.0   (recovers cleanly on the next poll)
```

**`pytest tests/`** - 9 passing, including the two behaviors above verified independently at the client level.

## License

MIT

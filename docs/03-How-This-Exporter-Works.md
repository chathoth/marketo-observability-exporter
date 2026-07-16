# 03 - How This Exporter Works

## Architecture

```
      Marketo REST API
             │
             ▼
  marketo_exporter/client.py       -- Marketo REST API client, GET-only
             │
             ▼
  marketo_exporter/collectors.py   -- translates API responses into Prometheus metrics
             │
             ▼
  marketo_exporter/exporter.py     -- the poll loop + /metrics HTTP server
             │
             ▼
         Prometheus                -- scrapes /metrics on an interval
             │
             ▼
          Grafana                  -- the dashboard (docker/grafana/dashboards/marketo-overview.json)
```

`client.py` is deliberately Prometheus-agnostic (a plain, reusable API
client) - request counting/timing is wrapped at the call site in
`exporter.py`, not baked into the client, so the client stays testable
and usable on its own.

## Which endpoint shapes were freshly verified vs. well-established convention

Building this repo, the OAuth2 token flow, the `{requestId, success,
result}`/`{success: false, errors}` envelope, the usage endpoint, and
the Activities API were all freshly checked against Adobe's current
Marketo developer documentation (see chapter 2 for the rate-limit
specifics) - not assumed from memory. The campaigns list endpoint
(`/rest/v1/campaigns.json`) and the bulk export status endpoint
pattern are based on stable, long-standing Marketo REST API
conventions that didn't get a fresh doc fetch during this build -
worth a quick check against current docs before pointing this at a
production instance for the first time.

## The metrics

| Metric | Type | Source |
|---|---|---|
| `marketo_api_daily_quota_used` / `_total` | Gauge | `stats/usage.json` + configured `DAILY_QUOTA_TOTAL` |
| `marketo_api_requests_total{endpoint,status}` | Counter | every call this exporter makes |
| `marketo_api_request_duration_seconds{endpoint}` | Histogram | every call this exporter makes |
| `marketo_campaign_errors_total{campaign_name}` | Counter | Activities API, activity type 39 (Campaign Run Error) |
| `marketo_last_successful_sync_timestamp` | Gauge | bulk export job status, if `BULK_EXPORT_ID` is set |
| `marketo_scrape_success` | Gauge (1/0) | whether the last poll cycle completed without error |

## Verified behavior

The client's handling of Marketo's real API quirks was verified with
automated tests, not just written on faith - see `tests/` and
`CONTRIBUTING.md` for how to run them:

```
9 passed
```

The full stack (exporter → Prometheus → Grafana) was verified end to
end with `./integration_test.sh`:

- the exporter serves real metrics on `/metrics`
- Prometheus's scrape target for the exporter reports healthy (`up`)
- a live Prometheus query returns real, current metric values
- the Grafana dashboard is provisioned and loads with all 6 panels
- when a rate-limit rejection occurs, `marketo_scrape_success` drops
  to `0` for that cycle, but the exporter process does **not** crash -
  it logs the rejection and recovers cleanly on the next successful
  poll. That's the behavior you want from something polling a
  rate-limited third-party API unattended.

## Back to

[01 - Why Observe a SaaS Dependency](./01-Why-Observe-a-SaaS-Dependency.md) · [Root README](../README.md)

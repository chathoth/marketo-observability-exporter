# 02 - Marketo API Rate Limits Explained

## Two limits, verified against Adobe's current developer docs

- **Error 606 - Max Rate Limit Exceeded**: more than 100 calls in the
  past 20 seconds.
- **Error 607 - Daily Quota Reached**: exceeded the subscription's
  daily call allowance (resets midnight CST). The exact ceiling varies
  by subscription - commonly around 50,000/day on standard plans, but
  can be much lower on smaller ones. Marketo's own usage endpoint
  reports calls *used*, not the ceiling itself - this repo's
  `DAILY_QUOTA_TOTAL` env var has to be set from what your Marketo
  Admin console actually shows.

Both are **account-wide**, shared across every integration hitting
that instance - not per-integration. This exporter's polling competes
for the same quota as every other system talking to Marketo.

## The real, verified quirk: HTTP 200 even on failure

Marketo's REST API returns HTTP `200 OK` for both success and most
error cases. The actual outcome is in the JSON body's `success` field:

```json
// success
{ "requestId": "e42b#14272d07d78", "success": true, "result": [...] }

// failure - still HTTP 200
{ "requestId": "e42b#14272d07d78", "success": false, "errors": [{ "code": "606", "message": "Max rate limit exceeded" }] }
```

A client that only checks the HTTP status code would treat a rejected,
rate-limited request as if it succeeded. `src/marketo_exporter/client.py`
checks `data.get("success")`, not the HTTP status, for exactly this
reason - verified with automated tests asserting the raw HTTP status
really is 200 on a rejected request, and that the client still
correctly raises:

```
raw = httpx.get(".../stats/usage.json", headers={"Authorization": "Bearer ..."})
assert raw.status_code == 200
assert raw.json()["success"] is False
```

## Token expiry works the same way

Error `602` (access token expired) also comes back as HTTP 200 with
`success: false`. The client handles this transparently: on a 602, it
clears its cached token and retries once with a freshly-fetched one -
verified with an automated test that forces a real 602 response and
confirms the *same* call succeeds on retry.

## Why the default poll interval is conservative

This exporter defaults to polling every 5 minutes
(`POLL_INTERVAL_SECONDS=300`), not aggressively. One poll cycle makes
roughly 4-6 real API calls (usage, paging token, activities, campaigns,
optionally a bulk export status check). At 5 minutes, that's on the
order of 1,200-1,700 calls/day - a small fraction of a typical quota,
but real, and shared with every other integration on the account.
Polling every few seconds instead would meaningfully eat into that
shared quota for no real benefit - trends and alerting don't need
second-level resolution.

## Next

[03 - How This Exporter Works](./03-How-This-Exporter-Works.md)

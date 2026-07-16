"""
collectors.py

Translates Marketo API responses into Prometheus metric updates. Pure
functions here - no HTTP calls, no polling loop (that's exporter.py) -
kept separate so the translation logic is unit-testable on its own.
"""

import time

from prometheus_client import Counter, Gauge, Histogram

MARKETO_API_QUOTA_USED = Gauge(
    "marketo_api_daily_quota_used", "API calls used today, per Marketo's usage endpoint"
)
MARKETO_API_QUOTA_TOTAL = Gauge(
    "marketo_api_daily_quota_total", "Configured daily API call quota (not exposed by Marketo's API - set via DAILY_QUOTA_TOTAL)"
)
MARKETO_API_REQUESTS = Counter(
    "marketo_api_requests_total", "Requests made by this exporter to the Marketo API", ["endpoint", "status"]
)
MARKETO_API_REQUEST_DURATION = Histogram(
    "marketo_api_request_duration_seconds", "Duration of requests made by this exporter to the Marketo API", ["endpoint"]
)
MARKETO_CAMPAIGN_ERRORS = Counter(
    "marketo_campaign_errors_total", "Campaign run errors observed via the Activities API", ["campaign_name"]
)
MARKETO_LAST_SUCCESSFUL_SYNC = Gauge(
    "marketo_last_successful_sync_timestamp", "Unix timestamp of the last successfully-completed bulk export job observed"
)
MARKETO_SCRAPE_SUCCESS = Gauge(
    "marketo_scrape_success", "1 if the last poll cycle completed without error, 0 otherwise"
)


def record_usage(usage_response: dict, quota_total: int) -> None:
    result = usage_response.get("result") or []
    if not result:
        return
    today = result[0]
    MARKETO_API_QUOTA_USED.set(today.get("total", 0))
    MARKETO_API_QUOTA_TOTAL.set(quota_total)


def record_campaign_errors(activities_response: dict) -> int:
    """Increments the error counter once per activity in this response.
    Relies on the caller passing only NEW activities (via a persisted
    nextPageToken across polls) - re-passing the same activities twice
    would double-count, by design this isn't deduplicated here."""
    result = activities_response.get("result") or []
    for activity in result:
        campaign_name = activity.get("primaryAttributeValue", "unknown")
        MARKETO_CAMPAIGN_ERRORS.labels(campaign_name=campaign_name).inc()
    return len(result)


def record_bulk_export_status(status_response: dict) -> None:
    result = status_response.get("result") or []
    if not result:
        return
    job = result[0]
    if job.get("status") == "Completed":
        MARKETO_LAST_SUCCESSFUL_SYNC.set(time.time())

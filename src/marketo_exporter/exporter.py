"""
exporter.py

The poll loop: on each interval, calls the Marketo API for usage,
new campaign-error activities, and (optionally) a tracked bulk export
job's status, updates Prometheus metrics, and serves them on /metrics.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Callable, TypeVar

from prometheus_client import start_http_server

from . import collectors
from .client import MarketoAPIError, MarketoClient, MarketoConfig, MarketoRateLimitError
from .config import ExporterConfig, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("marketo_exporter")

T = TypeVar("T")


class PollState:
    def __init__(self):
        self.next_page_token: str | None = None


def _timed_call(endpoint: str, fn: Callable[[], T]) -> T:
    """Wraps a single client call with the request-count/duration
    metrics - kept here rather than inside client.py so the client
    stays a plain, reusable API client with no Prometheus dependency."""
    start = time.monotonic()
    status = "success"
    try:
        result = fn()
        return result
    except MarketoRateLimitError:
        status = "rate_limited"
        raise
    except MarketoAPIError:
        status = "error"
        raise
    finally:
        collectors.MARKETO_API_REQUEST_DURATION.labels(endpoint=endpoint).observe(time.monotonic() - start)
        collectors.MARKETO_API_REQUESTS.labels(endpoint=endpoint, status=status).inc()


def poll_once(client: MarketoClient, config: ExporterConfig, state: PollState) -> None:
    try:
        usage = _timed_call("usage", client.get_usage)
        collectors.record_usage(usage, quota_total=config.daily_quota_total)

        if state.next_page_token is None:
            since = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
            state.next_page_token = _timed_call(
                "activities_pagingtoken", lambda: client.get_paging_token(since)
            )

        activities = _timed_call(
            "activities",
            lambda: client.get_activities(state.next_page_token, [config.campaign_error_activity_type_id]),
        )
        new_count = collectors.record_campaign_errors(activities)
        if activities.get("nextPageToken"):
            state.next_page_token = activities["nextPageToken"]
        if new_count:
            logger.info("recorded %d new campaign error activities", new_count)

        if config.bulk_export_id:
            status = _timed_call(
                "bulk_export_status", lambda: client.get_bulk_export_status(config.bulk_export_id)
            )
            collectors.record_bulk_export_status(status)

        collectors.MARKETO_SCRAPE_SUCCESS.set(1)

    except MarketoRateLimitError as e:
        logger.warning("Marketo rate limit hit (%s): %s - skipping the rest of this cycle", e.code, e.message)
        collectors.MARKETO_SCRAPE_SUCCESS.set(0)
    except MarketoAPIError as e:
        logger.error("Marketo API error (%s): %s", e.code, e.message)
        collectors.MARKETO_SCRAPE_SUCCESS.set(0)
    except Exception:
        logger.exception("unexpected error during poll")
        collectors.MARKETO_SCRAPE_SUCCESS.set(0)


def run(config: ExporterConfig | None = None) -> None:
    config = config or load_config()
    client = MarketoClient(
        MarketoConfig(
            identity_url=config.identity_url,
            rest_url=config.rest_url,
            client_id=config.client_id,
            client_secret=config.client_secret,
        )
    )
    state = PollState()

    start_http_server(config.listen_port)
    logger.info(
        "marketo_exporter listening on :%d, polling every %ds",
        config.listen_port,
        config.poll_interval_seconds,
    )

    while True:
        poll_once(client, config, state)
        time.sleep(config.poll_interval_seconds)


if __name__ == "__main__":
    run()

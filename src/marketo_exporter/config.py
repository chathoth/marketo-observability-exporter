"""config.py - environment-variable-driven configuration."""

import os
from dataclasses import dataclass


@dataclass
class ExporterConfig:
    identity_url: str
    rest_url: str
    client_id: str
    client_secret: str
    poll_interval_seconds: int
    listen_port: int
    campaign_error_activity_type_id: int
    bulk_export_id: str | None
    daily_quota_total: int


def load_config() -> ExporterConfig:
    return ExporterConfig(
        identity_url=_require_env("MARKETO_IDENTITY_URL"),
        rest_url=_require_env("MARKETO_REST_URL"),
        client_id=_require_env("MARKETO_CLIENT_ID"),
        client_secret=_require_env("MARKETO_CLIENT_SECRET"),
        # 5 minutes by default - conservative on purpose. See docs/02
        # for why polling too aggressively matters (shared daily quota).
        poll_interval_seconds=int(os.environ.get("POLL_INTERVAL_SECONDS", "300")),
        listen_port=int(os.environ.get("LISTEN_PORT", "9877")),
        campaign_error_activity_type_id=int(os.environ.get("CAMPAIGN_ERROR_ACTIVITY_TYPE_ID", "39")),
        bulk_export_id=os.environ.get("BULK_EXPORT_ID"),
        # Marketo's usage endpoint reports calls USED, not the account's
        # quota ceiling - that varies per subscription and isn't exposed
        # via this API, so it must be configured explicitly (check
        # Admin > Integration > Web Services in your Marketo instance).
        daily_quota_total=int(os.environ.get("DAILY_QUOTA_TOTAL", "50000")),
    )


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"required environment variable {name} is not set")
    return value

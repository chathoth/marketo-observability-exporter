"""
client.py

A real Marketo REST API client - every method is a GET request, by
design (this class has no way to POST/PUT/DELETE; an observability
tool should never need write access). Endpoint paths and the OAuth2
flow are verified against Adobe's current Marketo developer docs, not
assumed - see docs/03-How-This-Exporter-Works.md for exactly which
were freshly verified vs. based on stable, well-known API conventions.

Handles the documented quirk that Marketo returns HTTP 200 even when a
request is rejected for rate limiting (606), daily quota (607), or an
expired token (602) - the "success" field must be checked, not just
the HTTP status code.
"""

import time
from dataclasses import dataclass

import httpx


class MarketoAPIError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"Marketo API error {code}: {message}")


class MarketoRateLimitError(MarketoAPIError):
    """Raised for error codes 606 (rate limit) and 607 (daily quota)."""


RATE_LIMIT_CODES = {"606", "607"}
TOKEN_EXPIRED_CODES = {"602"}


@dataclass
class MarketoConfig:
    identity_url: str  # e.g. https://XXX.mktorest.com/identity
    rest_url: str  # e.g. https://XXX.mktorest.com/rest
    client_id: str
    client_secret: str


class MarketoClient:
    def __init__(self, config: MarketoConfig, http_client: httpx.Client | None = None):
        self.config = config
        self.http = http_client or httpx.Client(timeout=10.0)
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    def _get_token(self) -> str:
        if self._access_token and time.time() < self._token_expires_at:
            return self._access_token
        resp = self.http.get(
            f"{self.config.identity_url}/oauth/token",
            params={
                "grant_type": "client_credentials",
                "client_id": self.config.client_id,
                "client_secret": self.config.client_secret,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["access_token"]
        # Refresh a little early (30s buffer) to avoid racing expiry mid-poll.
        self._token_expires_at = time.time() + data["expires_in"] - 30
        return self._access_token

    def _get(self, path: str, params: dict | None = None, _retrying: bool = False) -> dict:
        token = self._get_token()
        resp = self.http.get(
            f"{self.config.rest_url}{path}",
            params=params or {},
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        data = resp.json()

        if data.get("success") is False:
            errors = data.get("errors") or [{"code": "unknown", "message": "unknown error"}]
            code, message = errors[0]["code"], errors[0]["message"]

            if code in TOKEN_EXPIRED_CODES and not _retrying:
                self._access_token = None
                return self._get(path, params, _retrying=True)

            if code in RATE_LIMIT_CODES:
                raise MarketoRateLimitError(code, message)

            raise MarketoAPIError(code, message)

        return data

    def get_usage(self) -> dict:
        return self._get("/v1/stats/usage.json")

    def get_activity_types(self) -> dict:
        return self._get("/v1/activities/types.json")

    def get_paging_token(self, since_datetime: str) -> str:
        return self._get("/v1/activities/pagingtoken.json", {"sinceDatetime": since_datetime})["nextPageToken"]

    def get_activities(self, next_page_token: str, activity_type_ids: list[int]) -> dict:
        return self._get(
            "/v1/activities.json",
            {
                "nextPageToken": next_page_token,
                "activityTypeIds": ",".join(str(i) for i in activity_type_ids),
            },
        )

    def get_campaigns(self) -> dict:
        return self._get("/v1/campaigns.json")

    def get_bulk_export_status(self, export_id: str) -> dict:
        return self._get(f"/v1/bulk/leads/export/{export_id}/status.json")

    def close(self):
        self.http.close()

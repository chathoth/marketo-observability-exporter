"""
dev_server/app.py

A local Marketo-API-compatible development/test server. Reproduces
the real, documented API shapes verified against Adobe's current
Marketo developer docs:
- OAuth2 client_credentials token endpoint
- the {requestId, success, result} / {requestId, success: false,
  errors: [...]} envelope
- the well-known quirk: Marketo returns HTTP 200 even when a request
  is rejected for rate limiting (error code 606) or an expired token
  (602) - the client MUST check the "success" field, not just the
  HTTP status.

Includes a small admin API (under /_test/) for driving rate-limit and
token-expiry scenarios during local development and automated tests.
"""

import time
import uuid
from typing import Optional

from fastapi import FastAPI, Header, Query, Response

app = FastAPI(title="dev-marketo")

VALID_CLIENT_ID = "dev-client-id"
VALID_CLIENT_SECRET = "dev-client-secret"
ISSUED_TOKEN = "dev-access-token"

STATE = {
    "rate_limited": False,
    "daily_quota_used": 1234,
    "daily_quota_total": 50000,
    "expire_token_once": False,
}

CAMPAIGNS = [
    {"id": 1001, "name": "Welcome Nurture Stream", "type": "trigger", "active": True},
    {"id": 1002, "name": "Q3 Webinar Follow-up", "type": "batch", "active": True},
    {"id": 1003, "name": "Lead Score Sync", "type": "trigger", "active": False},
]

ACTIVITY_TYPES = [
    {"id": 39, "name": "Campaign Run Error", "description": "A smart campaign flow step failed"},
    {"id": 1, "name": "New Lead", "description": "A new lead was created"},
]

ACTIVITIES = [
    {
        "marketoGUID": str(uuid.uuid4()),
        "leadId": 5001,
        "activityDate": "2026-07-16T10:00:00Z",
        "activityTypeId": 39,
        "primaryAttributeValue": "Q3 Webinar Follow-up",
        "attributes": [{"name": "Reason", "value": "Email send failed - invalid address"}],
    },
    {
        "marketoGUID": str(uuid.uuid4()),
        "leadId": 5002,
        "activityDate": "2026-07-16T10:05:00Z",
        "activityTypeId": 39,
        "primaryAttributeValue": "Welcome Nurture Stream",
        "attributes": [{"name": "Reason", "value": "Flow step timed out"}],
    },
]

BULK_EXPORT_JOBS = {
    "export-job-001": {"exportId": "export-job-001", "status": "Completed", "createdAt": "2026-07-16T09:00:00Z"},
}


def _envelope(result=None, errors=None):
    request_id = f"dev#{uuid.uuid4().hex[:10]}"
    if errors:
        return {"requestId": request_id, "success": False, "errors": errors}
    return {"requestId": request_id, "success": True, "result": result}


def _rate_limit_check():
    """Returns an error envelope (still HTTP 200) if rate-limit mode is on."""
    if STATE["rate_limited"]:
        return _envelope(errors=[{"code": "606", "message": "Max rate limit exceeded"}])
    return None


def _check_auth(authorization: Optional[str]):
    if STATE["expire_token_once"]:
        STATE["expire_token_once"] = False
        return _envelope(errors=[{"code": "602", "message": "Access token invalid or expired"}])
    if not authorization or authorization != f"Bearer {ISSUED_TOKEN}":
        return _envelope(errors=[{"code": "602", "message": "Access token invalid or expired"}])
    return None


# --- Admin API (test control only) ---


@app.post("/_test/rate_limit_mode")
def set_rate_limit_mode(enabled: bool):
    STATE["rate_limited"] = enabled
    return {"rate_limited": STATE["rate_limited"]}


@app.post("/_test/expire_token_once")
def expire_token_once():
    """Makes the NEXT authenticated call fail with 602 (expired
    token), regardless of the token presented - lets tests exercise
    the client's token-refresh-and-retry path for real."""
    STATE["expire_token_once"] = True
    return {"ok": True}


@app.post("/_test/reset")
def reset_state():
    STATE["rate_limited"] = False
    STATE["daily_quota_used"] = 1234
    STATE["expire_token_once"] = False
    return {"ok": True}


# --- Identity / OAuth2 ---


@app.get("/identity/oauth/token")
def get_token(grant_type: str = Query(...), client_id: str = Query(...), client_secret: str = Query(...)):
    if grant_type != "client_credentials" or client_id != VALID_CLIENT_ID or client_secret != VALID_CLIENT_SECRET:
        return Response(status_code=401, content='{"error": "unauthorized_client"}', media_type="application/json")
    return {
        "access_token": ISSUED_TOKEN,
        "token_type": "bearer",
        "expires_in": 3599,
        "scope": "dev@example.com",
    }


# --- REST API v1 ---


@app.get("/rest/v1/stats/usage.json")
def get_usage(authorization: Optional[str] = Header(None)):
    if (err := _check_auth(authorization)) is not None:
        return err
    if (err := _rate_limit_check()) is not None:
        return err
    return _envelope(
        result=[
            {
                "date": time.strftime("%Y-%m-%d"),
                "total": STATE["daily_quota_used"],
                "users": [{"userId": "dev-api-user", "count": STATE["daily_quota_used"]}],
            }
        ]
    )


@app.get("/rest/v1/activities/types.json")
def get_activity_types(authorization: Optional[str] = Header(None)):
    if (err := _check_auth(authorization)) is not None:
        return err
    if (err := _rate_limit_check()) is not None:
        return err
    return _envelope(result=ACTIVITY_TYPES)


@app.get("/rest/v1/activities/pagingtoken.json")
def get_paging_token(sinceDatetime: str = Query(...), authorization: Optional[str] = Header(None)):
    if (err := _check_auth(authorization)) is not None:
        return err
    if (err := _rate_limit_check()) is not None:
        return err
    return {"nextPageToken": "dev-paging-token", "requestId": f"dev#{uuid.uuid4().hex[:10]}", "success": True}


@app.get("/rest/v1/activities.json")
def get_activities(
    nextPageToken: str = Query(...),
    activityTypeIds: str = Query(...),
    authorization: Optional[str] = Header(None),
):
    if (err := _check_auth(authorization)) is not None:
        return err
    if (err := _rate_limit_check()) is not None:
        return err
    requested_ids = {int(x) for x in activityTypeIds.split(",")}
    matching = [a for a in ACTIVITIES if a["activityTypeId"] in requested_ids]
    return {
        "requestId": f"dev#{uuid.uuid4().hex[:10]}",
        "success": True,
        "nextPageToken": "dev-paging-token",
        "moreResult": False,
        "result": matching,
    }


@app.get("/rest/v1/campaigns.json")
def get_campaigns(authorization: Optional[str] = Header(None)):
    if (err := _check_auth(authorization)) is not None:
        return err
    if (err := _rate_limit_check()) is not None:
        return err
    return _envelope(result=CAMPAIGNS)


@app.get("/rest/v1/bulk/leads/export/{export_id}/status.json")
def get_bulk_export_status(export_id: str, authorization: Optional[str] = Header(None)):
    if (err := _check_auth(authorization)) is not None:
        return err
    if (err := _rate_limit_check()) is not None:
        return err
    job = BULK_EXPORT_JOBS.get(export_id)
    if job is None:
        return _envelope(errors=[{"code": "1013", "message": "Export job not found"}])
    return _envelope(result=[job])

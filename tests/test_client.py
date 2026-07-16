import httpx
import pytest

from marketo_exporter.client import MarketoRateLimitError


def test_get_usage_returns_real_response(marketo_client):
    result = marketo_client.get_usage()
    assert result["success"] is True
    assert result["result"][0]["total"] == 1234


def test_get_campaigns(marketo_client):
    result = marketo_client.get_campaigns()
    assert result["success"] is True
    names = [c["name"] for c in result["result"]]
    assert "Welcome Nurture Stream" in names


def test_activities_returns_only_requested_type(marketo_client):
    token = marketo_client.get_paging_token("2026-01-01T00:00:00+00:00")
    result = marketo_client.get_activities(token, [39])
    assert result["success"] is True
    assert len(result["result"]) == 2
    assert all(a["activityTypeId"] == 39 for a in result["result"])


def test_rate_limit_raises_even_though_http_status_is_200(marketo_client, dev_marketo_server):
    """The core verified quirk: Marketo returns HTTP 200 even when
    rejecting a request for rate limiting. Confirm both things at
    once - the raw HTTP status really is 200, AND the client still
    correctly raises, proving it's checking the "success" field, not
    just the status code."""
    httpx.post(f"{dev_marketo_server}/_test/rate_limit_mode", params={"enabled": "true"})

    raw = httpx.get(
        f"{dev_marketo_server}/rest/v1/stats/usage.json",
        headers={"Authorization": "Bearer dev-access-token"},
    )
    assert raw.status_code == 200
    assert raw.json()["success"] is False

    with pytest.raises(MarketoRateLimitError) as exc_info:
        marketo_client.get_usage()
    assert exc_info.value.code == "606"


def test_expired_token_triggers_real_refresh_and_retry(marketo_client, dev_marketo_server):
    """Forces a real 602 on the next call and confirms the client
    transparently refreshes its token and retries - not just that the
    error is caught, but that the SAME call succeeds afterward."""
    httpx.post(f"{dev_marketo_server}/_test/expire_token_once")

    result = marketo_client.get_usage()

    assert result["success"] is True
    assert result["result"][0]["total"] == 1234

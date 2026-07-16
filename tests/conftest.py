"""
Starts the real dev_server FastAPI app on a real local port for the
test session, so tests make genuine HTTP calls over a real socket -
not an in-process ASGI shortcut. Matches this whole project's
verify-for-real discipline.
"""

import threading
import time

import httpx
import pytest
import uvicorn

from dev_server.app import app as dev_app
from marketo_exporter.client import MarketoClient, MarketoConfig

TEST_PORT = 8901
BASE_URL = f"http://127.0.0.1:{TEST_PORT}"


@pytest.fixture(scope="session", autouse=True)
def dev_marketo_server():
    config = uvicorn.Config(dev_app, host="127.0.0.1", port=TEST_PORT, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    for _ in range(50):
        try:
            httpx.get(f"{BASE_URL}/docs", timeout=0.5)
            break
        except httpx.ConnectError:
            time.sleep(0.1)
    else:
        raise RuntimeError("dev_server did not start in time")

    yield BASE_URL

    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(autouse=True)
def reset_dev_server_state(dev_marketo_server):
    httpx.post(f"{dev_marketo_server}/_test/reset")
    yield


@pytest.fixture
def marketo_client(dev_marketo_server):
    config = MarketoConfig(
        identity_url=f"{dev_marketo_server}/identity",
        rest_url=f"{dev_marketo_server}/rest",
        client_id="dev-client-id",
        client_secret="dev-client-secret",
    )
    client = MarketoClient(config)
    yield client
    client.close()

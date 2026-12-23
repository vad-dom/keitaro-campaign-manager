"""HTTP API tests for campaign creation (TDD harness)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.keitaro import KeitaroClient
from tests.conftest import sqlite_file_url


@pytest.fixture(scope="session")
def fastapi_app(tmp_path_factory: pytest.TempPathFactory):
    """Load FastAPI app once with isolated env (before ``app.main`` import)."""
    data_dir = tmp_path_factory.mktemp("http_api")
    db_file = data_dir / "app.sqlite3"
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("KEITARO_API_URL", "http://keitaro.test/")
    monkeypatch.setenv("KEITARO_API_KEY", "test-api-key")
    monkeypatch.setenv("DATABASE_URL", sqlite_file_url(db_file))
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    try:
        from app.main import app

        yield app
    finally:
        monkeypatch.undo()


@pytest.fixture
def keitaro_mock_transport() -> tuple[list[httpx.Request], httpx.MockTransport]:
    """Record Keitaro HTTP calls; default handler answers safe read-only stubs."""
    recorded: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        if request.method == "GET" and request.url.path == "/campaigns":
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    return recorded, httpx.MockTransport(handler)


@pytest.fixture
def api_client(
    fastapi_app,
    keitaro_mock_transport: tuple[list[httpx.Request], httpx.MockTransport],
):
    """TestClient with lifespan; Keitaro uses MockTransport (no real network).

    MockTransport is applied after lifespan startup: ``main.lifespan`` always
    builds ``KeitaroClient(settings)`` without a transport, and Starlette
    ``TestClient`` has no public hook to pass transport into lifespan beforehand.
    Replacing ``app.state.keitaro`` right after startup is the supported test path
    without changing application wiring.
    """
    _, transport = keitaro_mock_transport
    with TestClient(fastapi_app) as client:
        startup_client = fastapi_app.state.keitaro
        startup_client.close()
        fastapi_app.state.keitaro = KeitaroClient(
            fastapi_app.state.settings,
            transport=transport,
        )
        try:
            yield client
        finally:
            fastapi_app.state.keitaro.close()


def test_post_campaigns_endpoint_not_registered_baseline(
    api_client: TestClient,
) -> None:
    """Temporary baseline: route is absent today (HTTP 404).

    On step 2 replace this with a behavior test that must fail first because
    ``POST /api/campaigns`` is missing, then pass after implementation.
    """
    response = api_client.post(
        "/api/campaigns",
        json={"name": "test_campaign", "geo": "GM", "offer_id": 18_001},
    )
    assert response.status_code == 404


def test_api_client_reaches_app_and_mocks_keitaro(
    api_client: TestClient,
    keitaro_mock_transport: tuple[list[httpx.Request], httpx.MockTransport],
) -> None:
    recorded, _ = keitaro_mock_transport
    health = api_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    campaigns = api_client.get("/api/keitaro/campaigns")
    assert campaigns.status_code == 200
    assert campaigns.json()["count"] == 0
    assert len(recorded) == 1
    assert recorded[0].method == "GET"
    assert recorded[0].url.path == "/campaigns"

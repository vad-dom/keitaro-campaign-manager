"""HTTP API tests for campaign creation (step 2 validation)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from app.keitaro import KeitaroClient
from tests.conftest import sqlite_file_url

EXISTING_OFFER_ID = 18_001
DOMAIN_ID = 1813
GROUP_ID = 10332
SOURCE_ID = 836

_CAMPAIGN_BODY = {
    "name": "test_campaign",
    "geo": "GM",
    "offer_id": EXISTING_OFFER_ID,
}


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
    monkeypatch.setenv("KEITARO_DOMAIN_ID", str(DOMAIN_ID))
    monkeypatch.setenv("KEITARO_GROUP_ID", str(GROUP_ID))
    monkeypatch.setenv("KEITARO_TRAFFIC_SOURCE_ID", str(SOURCE_ID))
    try:
        from app.main import app

        yield app
    finally:
        monkeypatch.undo()


@contextmanager
def api_client(
    fastapi_app,
    keitaro_handler: Callable[[httpx.Request], httpx.Response],
) -> Iterator[tuple[TestClient, list[httpx.Request]]]:
    """``TestClient`` with lifespan and a single Keitaro ``MockTransport``."""
    keitaro_requests: list[httpx.Request] = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        keitaro_requests.append(request)
        return keitaro_handler(request)

    transport = httpx.MockTransport(recording_handler)
    with TestClient(fastapi_app) as client:
        startup_client = fastapi_app.state.keitaro
        startup_client.close()
        fastapi_app.state.keitaro = KeitaroClient(
            fastapi_app.state.settings,
            transport=transport,
        )
        try:
            yield client, keitaro_requests
        finally:
            fastapi_app.state.keitaro.close()


def handler_prerequisites_catalog(
    request: httpx.Request,
    *,
    offer_json: dict[str, object] | None = None,
    domains_json: list[dict[str, object]] | None = None,
) -> httpx.Response:
    if request.method == "POST":
        return httpx.Response(500, json={"error": "unexpected Keitaro write"})

    path = request.url.path
    if path == f"/offers/{EXISTING_OFFER_ID}":
        body = (
            offer_json
            if offer_json is not None
            else {"id": EXISTING_OFFER_ID, "name": "mock-offer"}
        )
        return httpx.Response(200, json=body)
    if path == "/domains":
        payload = domains_json if domains_json is not None else [{"id": DOMAIN_ID}]
        return httpx.Response(200, json=payload)
    if path == "/groups":
        return httpx.Response(200, json=[{"id": GROUP_ID}])
    if path == "/traffic_sources":
        return httpx.Response(200, json=[{"id": SOURCE_ID}])
    return httpx.Response(404)


def _assert_no_keitaro_posts(recorded: list[httpx.Request]) -> None:
    assert not any(request.method == "POST" for request in recorded)


def test_reject_invalid_request_fields_before_keitaro(fastapi_app) -> None:
    def keitaro_must_not_be_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(
            f"unexpected Keitaro request: {request.method} {request.url}"
        )

    with api_client(fastapi_app, keitaro_must_not_be_called) as (client, recorded):
        whitespace_name = client.post(
            "/api/campaigns",
            json={**_CAMPAIGN_BODY, "name": "   "},
        )
        assert whitespace_name.status_code == 422

        non_positive_offer = client.post(
            "/api/campaigns",
            json={**_CAMPAIGN_BODY, "offer_id": 0},
        )
        assert non_positive_offer.status_code == 422
        assert recorded == []


def test_reject_before_write_invalid_geo_or_missing_offer(fastapi_app) -> None:
    with api_client(
        fastapi_app,
        lambda req: handler_prerequisites_catalog(req),
    ) as (client, recorded_geo):
        response = client.post(
            "/api/campaigns",
            json={**_CAMPAIGN_BODY, "geo": "ZZ"},
        )
        assert response.status_code == 422
        _assert_no_keitaro_posts(recorded_geo)

    def missing_offer_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == f"/offers/{99_999}":
            return httpx.Response(404)
        if request.method == "POST":
            return httpx.Response(500)
        return handler_prerequisites_catalog(request)

    with api_client(fastapi_app, missing_offer_handler) as (client, recorded_offer):
        response = client.post(
            "/api/campaigns",
            json={**_CAMPAIGN_BODY, "offer_id": 99_999},
        )
        assert response.status_code == 422
        _assert_no_keitaro_posts(recorded_offer)


def test_geo_normalized_to_uppercase_before_create_step(fastapi_app) -> None:
    with api_client(
        fastapi_app,
        lambda req: handler_prerequisites_catalog(req),
    ) as (client, recorded):
        response = client.post(
            "/api/campaigns",
            json={**_CAMPAIGN_BODY, "geo": "gm"},
        )
        assert response.status_code == 501
        assert response.json() == {
            "detail": "Campaign creation is not implemented yet",
            "normalized_geo": "GM",
        }
        _assert_no_keitaro_posts(recorded)


def test_reject_before_write_configured_domain_missing(fastapi_app) -> None:
    with api_client(
        fastapi_app,
        lambda req: handler_prerequisites_catalog(req, domains_json=[]),
    ) as (client, recorded):
        response = client.post("/api/campaigns", json=_CAMPAIGN_BODY)
        assert response.status_code == 502
        _assert_no_keitaro_posts(recorded)


def test_invalid_offer_payload_from_keitaro_is_integration_error(fastapi_app) -> None:
    with api_client(
        fastapi_app,
        lambda req: handler_prerequisites_catalog(req, offer_json={}),
    ) as (client, recorded):
        response = client.post("/api/campaigns", json=_CAMPAIGN_BODY)
        assert response.status_code == 502
        assert response.json()["detail"] == "Keitaro returned an invalid offer response"
        _assert_no_keitaro_posts(recorded)


def test_harness_lists_campaigns_via_mock(fastapi_app) -> None:
    def campaigns_only(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/campaigns":
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    with api_client(fastapi_app, campaigns_only) as (client, recorded):
        assert client.get("/api/health").status_code == 200
        body = client.get("/api/keitaro/campaigns").json()
        assert body["count"] == 0
        assert len(recorded) == 1
        assert recorded[0].url.path == "/campaigns"

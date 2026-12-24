import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class KeitaroError(Exception):
    """Keitaro API or transport failure without sensitive details in the message."""


class KeitaroAuthError(KeitaroError):
    """Keitaro rejected the API key."""


class KeitaroHTTPError(KeitaroError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Keitaro returned HTTP {status_code}")


class KeitaroClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        base_url = settings.keitaro_api_url.rstrip("/")
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Api-Key": settings.keitaro_api_key},
            timeout=_DEFAULT_TIMEOUT,
            follow_redirects=False,
            transport=transport,
        )

    def list_campaigns(self) -> list[object]:
        return self._read_json_list("/campaigns")

    def get_offer(self, offer_id: int) -> dict[str, Any]:
        return self._read_json_object(f"/offers/{offer_id}")

    def list_domains(self) -> list[object]:
        return self._read_json_list("/domains")

    def list_campaign_groups(self) -> list[object]:
        return self._read_json_list("/groups", params={"type": "campaigns"})

    def list_traffic_sources(self) -> list[object]:
        return self._read_json_list("/traffic_sources")

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            return self._client.request(method, path, params=params)
        except httpx.TimeoutException as exc:
            logger.warning("Keitaro %s %s timed out", method, path)
            raise KeitaroError("Keitaro request timed out") from exc
        except httpx.RequestError as exc:
            logger.warning(
                "Keitaro %s %s connection error: %s",
                method,
                path,
                type(exc).__name__,
            )
            raise KeitaroError("Keitaro connection failed") from exc

    def _read_json_list(
        self,
        path: str,
        *,
        params: dict[str, str] | None = None,
    ) -> list[object]:
        response = self._request("GET", path, params=params)
        if response.status_code == 401:
            raise KeitaroAuthError("Keitaro authorization failed")
        if not (200 <= response.status_code < 300):
            raise KeitaroHTTPError(response.status_code)

        if not response.content:
            logger.warning("Keitaro GET %s returned empty body", path)
            raise KeitaroError("Keitaro returned an empty response")

        try:
            data = response.json()
        except ValueError as exc:
            logger.warning("Keitaro GET %s returned non-JSON body", path)
            raise KeitaroError("Keitaro returned an invalid response") from exc

        if not isinstance(data, list):
            logger.warning("Keitaro GET %s returned unexpected JSON type", path)
            raise KeitaroError("Keitaro returned an unexpected response shape")

        return data

    def _read_json_object(self, path: str) -> dict[str, Any]:
        response = self._request("GET", path)
        if response.status_code == 401:
            raise KeitaroAuthError("Keitaro authorization failed")
        if response.status_code == 404:
            raise KeitaroHTTPError(404)
        if not (200 <= response.status_code < 300):
            raise KeitaroHTTPError(response.status_code)

        if not response.content:
            logger.warning("Keitaro GET %s returned empty body", path)
            raise KeitaroError("Keitaro returned an empty response")

        try:
            data = response.json()
        except ValueError as exc:
            logger.warning("Keitaro GET %s returned non-JSON body", path)
            raise KeitaroError("Keitaro returned an invalid response") from exc

        if not isinstance(data, dict):
            logger.warning("Keitaro GET %s returned unexpected JSON type", path)
            raise KeitaroError("Keitaro returned an unexpected response shape")

        return data

    def close(self) -> None:
        self._client.close()

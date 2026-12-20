import logging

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
        try:
            response = self._client.get("/campaigns")
        except httpx.TimeoutException as exc:
            logger.warning("Keitaro GET /campaigns timed out")
            raise KeitaroError("Keitaro request timed out") from exc
        except httpx.RequestError as exc:
            logger.warning(
                "Keitaro GET /campaigns connection error: %s", type(exc).__name__
            )
            raise KeitaroError("Keitaro connection failed") from exc

        if response.status_code == 401:
            raise KeitaroAuthError("Keitaro authorization failed")

        if not (200 <= response.status_code < 300):
            raise KeitaroHTTPError(response.status_code)

        if not response.content:
            logger.warning("Keitaro GET /campaigns returned empty body")
            raise KeitaroError("Keitaro returned an empty response")

        try:
            data = response.json()
        except ValueError as exc:
            logger.warning("Keitaro GET /campaigns returned non-JSON body")
            raise KeitaroError("Keitaro returned an invalid response") from exc

        if not isinstance(data, list):
            logger.warning("Keitaro GET /campaigns returned unexpected JSON type")
            raise KeitaroError("Keitaro returned an unexpected response shape")

        return data

    def close(self) -> None:
        self._client.close()

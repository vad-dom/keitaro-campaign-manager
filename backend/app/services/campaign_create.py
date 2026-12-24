"""Campaign creation: input validation and prerequisites before any Keitaro write."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.geo import normalize_geo_code
from app.keitaro import KeitaroClient, KeitaroError, KeitaroHTTPError


class CreateCampaignRejected(Exception):
    """Invalid user input; map to HTTP 422."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


class CreateCampaignConfigurationError(Exception):
    """Configured catalog objects missing in Keitaro; map to HTTP 502."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


def _validate_offer_response(offer: dict[str, Any], expected_offer_id: int) -> None:
    raw_id = offer.get("id")
    if (
        not isinstance(raw_id, int)
        or isinstance(raw_id, bool)
        or raw_id <= 0
        or raw_id != expected_offer_id
    ):
        raise KeitaroError("Keitaro returned an invalid offer response")


def _catalog_contains_id(items: list[object], entity_id: int) -> bool:
    for item in items:
        if isinstance(item, dict) and item.get("id") == entity_id:
            return True
    return False


def validate_create_campaign_prerequisites(
    client: KeitaroClient,
    settings: Settings,
    *,
    geo: str,
    offer_id: int,
) -> str:
    """Validate GEO and read-only Keitaro checks before the first write.

    Returns normalized GEO (uppercase ISO code).
    """
    try:
        normalized_geo = normalize_geo_code(geo)
    except ValueError as exc:
        raise CreateCampaignRejected(str(exc)) from exc

    try:
        offer = client.get_offer(offer_id)
    except KeitaroHTTPError as exc:
        if exc.status_code == 404:
            raise CreateCampaignRejected(f"Offer {offer_id} not found") from exc
        raise
    _validate_offer_response(offer, offer_id)

    domains = client.list_domains()
    if not _catalog_contains_id(domains, settings.keitaro_domain_id):
        raise CreateCampaignConfigurationError(
            "Configured Keitaro domain is not available"
        )

    groups = client.list_campaign_groups()
    if not _catalog_contains_id(groups, settings.keitaro_group_id):
        raise CreateCampaignConfigurationError(
            "Configured Keitaro campaign group is not available"
        )

    sources = client.list_traffic_sources()
    if not _catalog_contains_id(sources, settings.keitaro_traffic_source_id):
        raise CreateCampaignConfigurationError(
            "Configured Keitaro traffic source is not available"
        )

    return normalized_geo

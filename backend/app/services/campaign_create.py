"""Campaign creation: validation, prerequisites, and Keitaro write sequence."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from app.config import Settings
from app.geo import normalize_geo_code
from app.keitaro import (
    KeitaroAuthError,
    KeitaroClient,
    KeitaroError,
    KeitaroHTTPError,
    KeitaroTimeoutError,
)

_GEO_REDIRECT_URL = "https://google.com"
_CAMPAIGN_TYPE = "position"
_OFFERS_STREAM_NAME = "Офферы"

ConfirmedIds = dict[str, int]
UnconfirmedRef = dict[str, object]
OperationStatus = Literal["partial", "unknown"] | None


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


@dataclass(frozen=True, slots=True)
class CreateCampaignResult:
    campaign_id: int
    geo_stream_id: int
    offers_stream_id: int


class CreateCampaignOperationError(Exception):
    """Partial or unknown create outcome; map to HTTP 502/504."""

    def __init__(
        self,
        detail: str,
        *,
        status: OperationStatus,
        confirmed_ids: ConfirmedIds,
        http_status: int = 502,
        unconfirmed: UnconfirmedRef | None = None,
    ) -> None:
        self.detail = detail
        self.status = status
        self.confirmed_ids = confirmed_ids
        self.http_status = http_status
        self.unconfirmed = unconfirmed
        super().__init__(detail)

    def response_content(self) -> dict[str, object]:
        content: dict[str, object] = {"detail": self.detail}
        if self.status is not None:
            content["status"] = self.status
        content.update(self.confirmed_ids)
        if self.unconfirmed is not None:
            content["unconfirmed"] = self.unconfirmed
        return content


def _http_status_for_error(exc: KeitaroError) -> int:
    return 504 if isinstance(exc, KeitaroTimeoutError) else 502


def _fail_indeterminate_write_post(
    exc: KeitaroError,
    *,
    confirmed_ids: ConfirmedIds,
) -> None:
    raise CreateCampaignOperationError(
        str(exc),
        status="unknown",
        confirmed_ids=dict(confirmed_ids),
        http_status=_http_status_for_error(exc),
    ) from exc


def _fail_post_refusal(
    detail: str,
    *,
    confirmed_ids: ConfirmedIds,
    exc: BaseException | None = None,
) -> None:
    if confirmed_ids:
        raise CreateCampaignOperationError(
            detail,
            status="partial",
            confirmed_ids=dict(confirmed_ids),
            http_status=502,
        ) from exc
    raise CreateCampaignOperationError(
        detail,
        status=None,
        confirmed_ids={},
        http_status=502,
    ) from exc


def _fail_confirmed_post_refusal(
    exc: KeitaroHTTPError,
    *,
    confirmed_ids: ConfirmedIds,
    resource: str,
) -> None:
    _fail_post_refusal(
        f"Keitaro returned HTTP {exc.status_code} creating {resource}",
        confirmed_ids=confirmed_ids,
        exc=exc,
    )


def _fail_unconfirmed_after_post(
    exc: KeitaroError,
    *,
    confirmed_ids: ConfirmedIds,
    object_key: str,
    object_id: int,
) -> None:
    raise CreateCampaignOperationError(
        str(exc),
        status="unknown",
        confirmed_ids=dict(confirmed_ids),
        http_status=_http_status_for_error(exc),
        unconfirmed={"object": object_key, "id": object_id},
    ) from exc


def _fail_stream_list_verification(
    exc: KeitaroError,
    *,
    confirmed_ids: ConfirmedIds,
) -> None:
    raise CreateCampaignOperationError(
        "Keitaro campaign stream list confirmation failed",
        status="unknown",
        confirmed_ids=dict(confirmed_ids),
        http_status=_http_status_for_error(exc),
    ) from exc


def _run_keitaro_post(
    post: Callable[[], dict[str, Any]],
    *,
    confirmed_ids: ConfirmedIds,
    resource: str,
) -> dict[str, Any]:
    try:
        return post()
    except KeitaroAuthError as exc:
        _fail_post_refusal(str(exc), confirmed_ids=confirmed_ids, exc=exc)
    except KeitaroHTTPError as exc:
        _fail_confirmed_post_refusal(
            exc, confirmed_ids=confirmed_ids, resource=resource
        )
    except KeitaroError as exc:
        _fail_indeterminate_write_post(exc, confirmed_ids=confirmed_ids)
    raise AssertionError("unreachable")


def _parse_post_id(
    response: dict[str, Any],
    *,
    label: str,
    confirmed_ids: ConfirmedIds,
) -> int:
    try:
        return _positive_object_id(response, label=label)
    except KeitaroError as exc:
        _fail_indeterminate_write_post(exc, confirmed_ids=confirmed_ids)
    raise AssertionError("unreachable")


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


def _positive_object_id(data: dict[str, Any], *, label: str) -> int:
    raw_id = data.get("id")
    if not isinstance(raw_id, int) or isinstance(raw_id, bool) or raw_id <= 0:
        raise KeitaroError(f"Keitaro returned an invalid {label} response")
    return raw_id


def _confirm_object_id(
    actual: dict[str, Any],
    expected_id: int,
    *,
    label: str,
) -> None:
    raw_id = actual.get("id")
    if (
        not isinstance(raw_id, int)
        or isinstance(raw_id, bool)
        or raw_id <= 0
        or raw_id != expected_id
    ):
        raise KeitaroError(f"Keitaro {label} confirmation failed: unexpected id")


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


def _campaign_post_body(settings: Settings, name: str) -> dict[str, Any]:
    return {
        "name": name,
        "type": _CAMPAIGN_TYPE,
        "domain_id": settings.keitaro_domain_id,
        "group_id": settings.keitaro_group_id,
        "traffic_source_id": settings.keitaro_traffic_source_id,
    }


def _geo_stream_post_body(campaign_id: int, normalized_geo: str) -> dict[str, Any]:
    return {
        "campaign_id": campaign_id,
        "name": f"Geo {normalized_geo}",
        "type": "regular",
        "schema": "redirect",
        "action_type": "http",
        "action_payload": _GEO_REDIRECT_URL,
        "position": 1,
        "filters": [
            {
                "name": "country",
                "mode": "accept",
                "payload": [normalized_geo],
            }
        ],
    }


def _offers_stream_post_body(campaign_id: int, offer_id: int) -> dict[str, Any]:
    return {
        "campaign_id": campaign_id,
        "name": _OFFERS_STREAM_NAME,
        "type": "default",
        "schema": "landings",
        "position": 2,
        "offers": [{"offer_id": offer_id, "share": 100, "state": "active"}],
    }


_FILTER_SIGNIFICANT_KEYS = ("name", "mode", "payload")


def _confirm_geo_stream_filters(
    actual_filters: object,
    expected_filters: object,
) -> None:
    if not isinstance(expected_filters, list) or not isinstance(actual_filters, list):
        raise KeitaroError("Keitaro geo stream confirmation failed")
    if len(actual_filters) != len(expected_filters):
        raise KeitaroError("Keitaro geo stream confirmation failed")
    for actual_item, expected_item in zip(
        actual_filters, expected_filters, strict=True
    ):
        if not isinstance(actual_item, dict) or not isinstance(expected_item, dict):
            raise KeitaroError("Keitaro geo stream confirmation failed")
        for key in _FILTER_SIGNIFICANT_KEYS:
            if actual_item.get(key) != expected_item.get(key):
                raise KeitaroError("Keitaro geo stream confirmation failed")


def _confirm_campaign_fields(
    actual: dict[str, Any],
    expected: dict[str, Any],
    *,
    campaign_id: int,
) -> None:
    _confirm_object_id(actual, campaign_id, label="campaign")
    for key in (
        "name",
        "type",
        "domain_id",
        "group_id",
        "traffic_source_id",
    ):
        if actual.get(key) != expected.get(key):
            raise KeitaroError("Keitaro campaign confirmation failed")


def _confirm_geo_stream(
    actual: dict[str, Any],
    expected: dict[str, Any],
    *,
    stream_id: int,
) -> None:
    _confirm_object_id(actual, stream_id, label="geo stream")
    for key in (
        "campaign_id",
        "name",
        "type",
        "schema",
        "position",
        "action_type",
        "action_payload",
    ):
        if actual.get(key) != expected.get(key):
            raise KeitaroError("Keitaro geo stream confirmation failed")
    _confirm_geo_stream_filters(actual.get("filters"), expected.get("filters"))


def _confirm_offers_stream(
    actual: dict[str, Any],
    expected: dict[str, Any],
    *,
    stream_id: int,
) -> None:
    _confirm_object_id(actual, stream_id, label="offers stream")
    for key in ("campaign_id", "name", "type", "schema", "position"):
        if actual.get(key) != expected.get(key):
            raise KeitaroError("Keitaro offers stream confirmation failed")
    expected_offers = expected.get("offers")
    actual_offers = actual.get("offers")
    if not isinstance(expected_offers, list) or not isinstance(actual_offers, list):
        raise KeitaroError("Keitaro offers stream confirmation failed")
    if len(actual_offers) != len(expected_offers):
        raise KeitaroError("Keitaro offers stream confirmation failed")
    for actual_item, expected_item in zip(actual_offers, expected_offers, strict=True):
        if not isinstance(actual_item, dict) or not isinstance(expected_item, dict):
            raise KeitaroError("Keitaro offers stream confirmation failed")
        for key in ("offer_id", "share", "state"):
            if actual_item.get(key) != expected_item.get(key):
                raise KeitaroError("Keitaro offers stream confirmation failed")


def _confirm_campaign_stream_order(
    streams: list[object],
    *,
    geo_stream_id: int,
    offers_stream_id: int,
) -> None:
    if len(streams) != 2:
        raise KeitaroError("Keitaro campaign stream list has unexpected length")
    first, second = streams[0], streams[1]
    if not isinstance(first, dict) or not isinstance(second, dict):
        raise KeitaroError("Keitaro campaign stream list has unexpected shape")
    if first.get("id") != geo_stream_id or first.get("position") != 1:
        raise KeitaroError("Keitaro campaign stream order confirmation failed")
    if second.get("id") != offers_stream_id or second.get("position") != 2:
        raise KeitaroError("Keitaro campaign stream order confirmation failed")


def create_campaign_with_streams(
    client: KeitaroClient,
    settings: Settings,
    *,
    name: str,
    normalized_geo: str,
    offer_id: int,
) -> CreateCampaignResult:
    """Create campaign and two streams after prerequisites succeeded."""
    confirmed_ids: ConfirmedIds = {}
    campaign_body = _campaign_post_body(settings, name)

    campaign_id = _parse_post_id(
        _run_keitaro_post(
            lambda: client.create_campaign(campaign_body),
            confirmed_ids=confirmed_ids,
            resource="campaign",
        ),
        label="campaign",
        confirmed_ids=confirmed_ids,
    )
    try:
        snapshot = client.get_campaign(campaign_id)
        _confirm_campaign_fields(snapshot, campaign_body, campaign_id=campaign_id)
    except KeitaroError as exc:
        _fail_unconfirmed_after_post(
            exc,
            confirmed_ids=confirmed_ids,
            object_key="campaign",
            object_id=campaign_id,
        )
    confirmed_ids["campaign_id"] = campaign_id

    geo_body = _geo_stream_post_body(campaign_id, normalized_geo)
    geo_stream_id = _parse_post_id(
        _run_keitaro_post(
            lambda: client.create_stream(geo_body),
            confirmed_ids=confirmed_ids,
            resource="geo stream",
        ),
        label="geo stream",
        confirmed_ids=confirmed_ids,
    )
    try:
        snapshot = client.get_stream(geo_stream_id)
        _confirm_geo_stream(snapshot, geo_body, stream_id=geo_stream_id)
    except KeitaroError as exc:
        _fail_unconfirmed_after_post(
            exc,
            confirmed_ids=confirmed_ids,
            object_key="geo_stream",
            object_id=geo_stream_id,
        )
    confirmed_ids["geo_stream_id"] = geo_stream_id

    offers_body = _offers_stream_post_body(campaign_id, offer_id)
    offers_stream_id = _parse_post_id(
        _run_keitaro_post(
            lambda: client.create_stream(offers_body),
            confirmed_ids=confirmed_ids,
            resource="offers stream",
        ),
        label="offers stream",
        confirmed_ids=confirmed_ids,
    )
    try:
        snapshot = client.get_stream(offers_stream_id)
        _confirm_offers_stream(snapshot, offers_body, stream_id=offers_stream_id)
    except KeitaroError as exc:
        _fail_unconfirmed_after_post(
            exc,
            confirmed_ids=confirmed_ids,
            object_key="offers_stream",
            object_id=offers_stream_id,
        )
    confirmed_ids["offers_stream_id"] = offers_stream_id

    try:
        stream_list = client.list_campaign_streams(campaign_id)
        _confirm_campaign_stream_order(
            stream_list,
            geo_stream_id=geo_stream_id,
            offers_stream_id=offers_stream_id,
        )
    except KeitaroError as exc:
        _fail_stream_list_verification(exc, confirmed_ids=confirmed_ids)

    return CreateCampaignResult(
        campaign_id=campaign_id,
        geo_stream_id=geo_stream_id,
        offers_stream_id=offers_stream_id,
    )

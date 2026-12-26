from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.db import check_database_connection
from app.keitaro import KeitaroError
from app.schemas import CreateCampaignRequest
from app.services.campaign_create import (
    CreateCampaignConfigurationError,
    CreateCampaignOperationError,
    CreateCampaignRejected,
    create_campaign_with_streams,
    validate_create_campaign_prerequisites,
)

router = APIRouter()


@router.get("/api/health")
def health(request: Request) -> dict[str, str]:
    engine = request.app.state.db_engine
    try:
        check_database_connection(engine)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="database connection failed",
        ) from exc
    return {"status": "ok", "database": "ok"}


@router.get("/api/keitaro/campaigns")
def keitaro_campaigns(request: Request) -> dict[str, object]:
    client = request.app.state.keitaro
    try:
        campaigns = client.list_campaigns()
    except KeitaroError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {"status": "ok", "count": len(campaigns)}


@router.post("/api/campaigns")
def create_campaign(request: Request, body: CreateCampaignRequest) -> JSONResponse:
    client = request.app.state.keitaro
    settings = request.app.state.settings
    try:
        normalized_geo = validate_create_campaign_prerequisites(
            client,
            settings,
            geo=body.geo,
            offer_id=body.offer_id,
        )
    except CreateCampaignRejected as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from exc
    except CreateCampaignConfigurationError as exc:
        raise HTTPException(status_code=502, detail=exc.detail) from exc
    except KeitaroError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    try:
        result = create_campaign_with_streams(
            client,
            settings,
            name=body.name,
            normalized_geo=normalized_geo,
            offer_id=body.offer_id,
        )
    except CreateCampaignOperationError as exc:
        return JSONResponse(
            status_code=exc.http_status,
            content=exc.response_content(),
        )
    except KeitaroError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return JSONResponse(
        status_code=201,
        content={
            "campaign_id": result.campaign_id,
            "geo_stream_id": result.geo_stream_id,
            "offers_stream_id": result.offers_stream_id,
        },
    )

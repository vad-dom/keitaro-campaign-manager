from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError

from app.db import check_database_connection
from app.keitaro import KeitaroAuthError, KeitaroError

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
    except KeitaroAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except KeitaroError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {"status": "ok", "count": len(campaigns)}

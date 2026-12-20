from fastapi import APIRouter, HTTPException, Request

from app.keitaro import KeitaroAuthError, KeitaroError, KeitaroHTTPError

router = APIRouter()


@router.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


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

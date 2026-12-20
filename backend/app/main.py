from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, load_settings
from app.keitaro import KeitaroClient
from app.logging_config import configure_logging
from app.routes import router

settings: Settings = load_settings()
configure_logging(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    keitaro = KeitaroClient(settings)
    app.state.settings = settings
    app.state.keitaro = keitaro
    try:
        yield
    finally:
        keitaro.close()


app = FastAPI(title="Keitaro Campaign Manager", lifespan=lifespan)
app.include_router(router)

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, load_settings
from app.db import create_db_engine, create_session_factory, dispose_db_engine
from app.keitaro import KeitaroClient
from app.logging_config import configure_logging
from app.routes import router

settings: Settings = load_settings()
configure_logging(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    keitaro = KeitaroClient(settings)
    app.state.settings = settings
    app.state.db_engine = engine
    app.state.session_factory = session_factory
    app.state.keitaro = keitaro
    try:
        yield
    finally:
        keitaro.close()
        dispose_db_engine(engine)


app = FastAPI(title="Keitaro Campaign Manager", lifespan=lifespan)
app.include_router(router)

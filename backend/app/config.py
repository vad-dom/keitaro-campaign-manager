import logging
import os

from pydantic import BaseModel, ConfigDict, ValidationError

_REQUIRED_KEITARO_URL = "KEITARO_API_URL must be set and non-empty"
_REQUIRED_KEITARO_KEY = "KEITARO_API_KEY must be set and non-empty"
_REQUIRED_DATABASE_URL = "DATABASE_URL must be set and non-empty"


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    keitaro_api_url: str
    keitaro_api_key: str
    database_url: str
    log_level: str


def load_settings() -> Settings:
    url = os.environ.get("KEITARO_API_URL", "").strip()
    key = os.environ.get("KEITARO_API_KEY", "").strip()
    database_url = os.environ.get("DATABASE_URL", "").strip()
    log_level = os.environ.get("LOG_LEVEL", "INFO").strip() or "INFO"

    errors: list[str] = []
    if not url:
        errors.append(_REQUIRED_KEITARO_URL)
    if not key:
        errors.append(_REQUIRED_KEITARO_KEY)
    if not database_url:
        errors.append(_REQUIRED_DATABASE_URL)

    if errors:
        raise ValueError("; ".join(errors))

    try:
        settings = Settings(
            keitaro_api_url=url,
            keitaro_api_key=key,
            database_url=database_url,
            log_level=log_level.upper(),
        )
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc

    if settings.log_level not in logging.getLevelNamesMapping():
        raise ValueError(
            f"LOG_LEVEL is not a valid logging level: {settings.log_level}"
        )

    return settings

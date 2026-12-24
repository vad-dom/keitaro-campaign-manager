import logging
import os

from pydantic import BaseModel, ConfigDict, Field, ValidationError

_REQUIRED_KEITARO_URL = "KEITARO_API_URL must be set and non-empty"
_REQUIRED_KEITARO_KEY = "KEITARO_API_KEY must be set and non-empty"
_REQUIRED_DATABASE_URL = "DATABASE_URL must be set and non-empty"

_DEFAULT_DOMAIN_ID = 1813
_DEFAULT_GROUP_ID = 10332
_DEFAULT_TRAFFIC_SOURCE_ID = 836


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    keitaro_api_url: str
    keitaro_api_key: str
    database_url: str
    log_level: str
    keitaro_domain_id: int = Field(gt=0)
    keitaro_group_id: int = Field(gt=0)
    keitaro_traffic_source_id: int = Field(gt=0)


def _positive_int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        value = default
    else:
        try:
            value = int(raw)
        except ValueError as exc:
            raise ValueError(f"{name} must be an integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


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
            keitaro_domain_id=_positive_int_env(
                "KEITARO_DOMAIN_ID", _DEFAULT_DOMAIN_ID
            ),
            keitaro_group_id=_positive_int_env("KEITARO_GROUP_ID", _DEFAULT_GROUP_ID),
            keitaro_traffic_source_id=_positive_int_env(
                "KEITARO_TRAFFIC_SOURCE_ID", _DEFAULT_TRAFFIC_SOURCE_ID
            ),
        )
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc

    if settings.log_level not in logging.getLevelNamesMapping():
        raise ValueError(
            f"LOG_LEVEL is not a valid logging level: {settings.log_level}"
        )

    return settings

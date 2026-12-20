"""Shared pytest fixtures for backend tests (minimal)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy.engine import Engine

from alembic import command
from app.db import create_db_engine, dispose_db_engine

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def sqlite_file_url(path: Path) -> str:
    return f"sqlite:////{path.as_posix().lstrip('/')}"


def apply_alembic_head(database_url: str) -> None:
    os.environ["DATABASE_URL"] = database_url
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    """File-backed SQLite with schema from Alembic migrations."""
    db_file = tmp_path / "pytest.sqlite3"
    url = sqlite_file_url(db_file)
    apply_alembic_head(url)
    eng = create_db_engine(url)
    yield eng
    dispose_db_engine(eng)

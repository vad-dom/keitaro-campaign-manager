"""SQLAlchemy engine, session factory, and SQLite connection settings."""

from __future__ import annotations

from collections.abc import Generator, Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

# Milliseconds; step 9 may tune after concurrent-access experiments.
SQLITE_BUSY_TIMEOUT_MS = 5000


def _set_sqlite_pragma(dbapi_connection: object, _connection_record: object) -> None:
    cursor = dbapi_connection.cursor()  # type: ignore[union-attr]
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
    finally:
        cursor.close()


def create_db_engine(database_url: str) -> Engine:
    """Create one process-wide Engine for SQLite (stdlib sqlite3 driver)."""
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
    )
    event.listen(engine, "connect", _set_sqlite_pragma)
    return engine


def dispose_db_engine(engine: Engine) -> None:
    engine.dispose()


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Session per request or standalone operation; explicit transaction boundaries."""
    return sessionmaker(
        bind=engine,
        autobegin=False,
        autoflush=False,
        expire_on_commit=False,
    )


def get_db_session(session_factory: sessionmaker[Session]) -> Generator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def immediate_write_transaction(engine: Engine) -> Iterator[Session]:
    """Run a short ORM write operation under SQLite BEGIN IMMEDIATE.

    Finish this transaction before making HTTP requests to Keitaro.
    """
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        try:
            with (
                Session(
                    bind=connection,
                    autobegin=False,
                    join_transaction_mode="rollback_only",
                ) as session,
                session.begin(),
            ):
                yield session
            connection.commit()
        except BaseException:
            connection.rollback()
            raise


def check_database_connection(engine: Engine) -> None:
    """Verify SQLite responds to a simple read."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

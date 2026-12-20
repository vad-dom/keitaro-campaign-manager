"""Pytest checks for SQLite schema, constraints, and write transactions."""

from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.db import SQLITE_BUSY_TIMEOUT_MS, immediate_write_transaction
from app.models import StreamEditor

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _migrate_file_db(db_file: Path) -> None:
    url = f"sqlite:////{db_file.as_posix().lstrip('/')}"
    os.environ["DATABASE_URL"] = url
    command.upgrade(Config(str(BACKEND_ROOT / "alembic.ini")), "head")


def insert_stream_editor(engine: Engine, stream_id: int, *, dirty: bool = True) -> None:
    with immediate_write_transaction(engine) as session:
        session.add(
            StreamEditor(
                stream_id=stream_id,
                campaign_id=10_001,
                draft_status="dirty" if dirty else "clean",
                publish_state="idle",
            )
        )


def list_list_offer_columns(
    stream_id: int,
    offer_id: int,
    *,
    base_position: int,
    draft_position: int,
    share: int = 50,
    state: str = "active",
) -> dict[str, object]:
    return {
        "stream_id": stream_id,
        "offer_id": offer_id,
        "base_placement": "list",
        "base_share": share,
        "base_state": state,
        "base_position": base_position,
        "confirmed_share": share,
        "confirmed_state": state,
        "placement": "list",
        "draft_share": share,
        "draft_state": state,
        "draft_position": draft_position,
        "base_pinned": 0,
        "base_pinned_share": None,
        "pinned": 0,
        "pinned_share": None,
        "offer_name": f"offer-{offer_id}",
    }


def insert_offer(engine: Engine, **columns: object) -> None:
    names = ", ".join(columns)
    placeholders = ", ".join(f":{key}" for key in columns)
    sql = text(f"INSERT INTO stream_offer ({names}) VALUES ({placeholders})")
    with engine.begin() as connection:
        connection.execute(sql, columns)


def offer_count(engine: Engine, stream_id: int) -> int:
    with engine.connect() as connection:
        return int(
            connection.execute(
                text("SELECT COUNT(*) FROM stream_offer WHERE stream_id = :sid"),
                {"sid": stream_id},
            ).scalar_one()
        )


# --- Foreign keys ---


def test_sqlite_without_foreign_keys_allows_orphan_offer(tmp_path: Path) -> None:
    db_file = tmp_path / "fk_off.sqlite3"
    _migrate_file_db(db_file)

    connection = sqlite3.connect(db_file)
    try:
        fk_default = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        connection.execute(
            """
            INSERT INTO stream_offer (
                stream_id, offer_id, base_placement, placement,
                draft_share, draft_state, draft_position,
                base_pinned, pinned
            ) VALUES (99999, 1, 'none', 'list', 10, 'active', 1, 0, 0)
            """
        )
        connection.commit()
        count = connection.execute(
            "SELECT COUNT(*) FROM stream_offer WHERE stream_id = 99999"
        ).fetchone()[0]
    finally:
        connection.close()

    assert fk_default == 0
    assert count == 1


def test_app_engine_rejects_orphan_stream_offer(engine: Engine) -> None:
    columns = {
        "stream_id": 88_888,
        "offer_id": 1,
        "base_placement": "none",
        "placement": "list",
        "draft_share": 10,
        "draft_state": "active",
        "draft_position": 1,
        "base_pinned": 0,
        "pinned": 0,
    }
    with pytest.raises(IntegrityError):
        insert_offer(engine, **columns)


def test_delete_stream_editor_cascades_to_offers(engine: Engine) -> None:
    stream_id = 42_001
    insert_stream_editor(engine, stream_id)
    insert_offer(
        engine,
        **list_list_offer_columns(stream_id, 1, base_position=1, draft_position=1),
    )
    assert offer_count(engine, stream_id) == 1

    with immediate_write_transaction(engine) as session:
        session.execute(
            text("DELETE FROM stream_editor WHERE stream_id = :sid"),
            {"sid": stream_id},
        )

    assert offer_count(engine, stream_id) == 0


# --- CHECK constraints ---


@pytest.fixture
def stream_with_editor(engine: Engine) -> int:
    stream_id = 50_000
    insert_stream_editor(engine, stream_id)
    return stream_id


def test_check_rejects_none_base_with_archive_placement(
    engine: Engine, stream_with_editor: int
) -> None:
    with pytest.raises(IntegrityError):
        insert_offer(
            engine,
            stream_id=stream_with_editor,
            offer_id=1,
            base_placement="none",
            placement="archive",
            base_pinned=0,
            pinned=0,
        )


def test_check_rejects_list_row_without_draft_share(
    engine: Engine, stream_with_editor: int
) -> None:
    row = list_list_offer_columns(
        stream_with_editor, 2, base_position=2, draft_position=2
    )
    row["draft_share"] = None
    with pytest.raises(IntegrityError):
        insert_offer(engine, **row)


def test_check_rejects_base_list_with_null_confirmed_share(
    engine: Engine, stream_with_editor: int
) -> None:
    row = list_list_offer_columns(
        stream_with_editor, 3, base_position=3, draft_position=3
    )
    row["confirmed_share"] = None
    with pytest.raises(IntegrityError):
        insert_offer(engine, **row)


def test_check_rejects_base_list_with_null_confirmed_state(
    engine: Engine, stream_with_editor: int
) -> None:
    row = list_list_offer_columns(
        stream_with_editor, 4, base_position=4, draft_position=4
    )
    row["confirmed_state"] = None
    with pytest.raises(IntegrityError):
        insert_offer(engine, **row)


def test_check_rejects_pinning_without_share(
    engine: Engine, stream_with_editor: int
) -> None:
    row = list_list_offer_columns(
        stream_with_editor, 5, base_position=5, draft_position=5
    )
    row["pinned"] = 1
    row["pinned_share"] = None
    with pytest.raises(IntegrityError):
        insert_offer(engine, **row)


def test_check_accepts_valid_list_list_row(
    engine: Engine, stream_with_editor: int
) -> None:
    insert_offer(
        engine,
        **list_list_offer_columns(
            stream_with_editor, 6, base_position=6, draft_position=6
        ),
    )
    assert offer_count(engine, stream_with_editor) == 1


# --- Partial unique indexes ---


def test_partial_unique_draft_position_only(
    engine: Engine, stream_with_editor: int
) -> None:
    insert_offer(
        engine,
        **list_list_offer_columns(
            stream_with_editor, 1, base_position=1, draft_position=10
        ),
    )
    duplicate_draft = list_list_offer_columns(
        stream_with_editor, 2, base_position=2, draft_position=10
    )
    with pytest.raises(IntegrityError):
        insert_offer(engine, **duplicate_draft)


def test_partial_unique_draft_position_ignores_archive_rows(
    engine: Engine, stream_with_editor: int
) -> None:
    archive_row = {
        "stream_id": stream_with_editor,
        "offer_id": 10,
        "base_placement": "archive",
        "placement": "archive",
        "confirmed_share": 0,
        "confirmed_state": "disabled",
        "base_pinned": 0,
        "pinned": 0,
    }
    second = dict(archive_row)
    second["offer_id"] = 11
    insert_offer(engine, **archive_row)
    insert_offer(engine, **second)
    assert offer_count(engine, stream_with_editor) == 2


def test_partial_unique_base_position_only(
    engine: Engine, stream_with_editor: int
) -> None:
    insert_offer(
        engine,
        **list_list_offer_columns(
            stream_with_editor, 20, base_position=10, draft_position=1
        ),
    )
    duplicate_base = list_list_offer_columns(
        stream_with_editor, 21, base_position=10, draft_position=2
    )
    with pytest.raises(IntegrityError):
        insert_offer(engine, **duplicate_base)


def test_partial_unique_base_position_ignores_archive_base_placement(
    engine: Engine, stream_with_editor: int
) -> None:
    row = {
        "stream_id": stream_with_editor,
        "offer_id": 30,
        "base_placement": "archive",
        "placement": "archive",
        "confirmed_share": 0,
        "confirmed_state": "disabled",
        "base_pinned": 0,
        "pinned": 0,
    }
    other = dict(row)
    other["offer_id"] = 31
    insert_offer(engine, **row)
    insert_offer(engine, **other)
    assert offer_count(engine, stream_with_editor) == 2


# --- immediate_write_transaction ---


def test_immediate_write_transaction_commits(engine: Engine) -> None:
    stream_id = 80_001
    with immediate_write_transaction(engine) as session:
        session.add(
            StreamEditor(
                stream_id=stream_id,
                campaign_id=10_002,
                draft_status="clean",
                publish_state="idle",
            )
        )

    with engine.connect() as connection:
        count = connection.execute(
            text("SELECT COUNT(*) FROM stream_editor WHERE stream_id = :sid"),
            {"sid": stream_id},
        ).scalar_one()
    assert count == 1


def test_immediate_write_transaction_rolls_back_on_error(
    engine: Engine,
) -> None:
    stream_id = 80_002
    insert_stream_editor(engine, stream_id, dirty=False)

    with (
        pytest.raises(RuntimeError, match="rollback probe"),
        immediate_write_transaction(engine) as session,
    ):
        row = session.get(StreamEditor, stream_id)
        assert row is not None
        row.draft_status = "dirty"
        raise RuntimeError("rollback probe")

    with engine.connect() as connection:
        status = connection.execute(
            text("SELECT draft_status FROM stream_editor WHERE stream_id = :sid"),
            {"sid": stream_id},
        ).scalar_one()
    assert status == "clean"


def test_immediate_write_transaction_allows_write_after_rollback(
    engine: Engine,
) -> None:
    stream_id = 80_003
    insert_stream_editor(engine, stream_id, dirty=False)

    with (
        pytest.raises(RuntimeError),
        immediate_write_transaction(engine) as session,
    ):
        row = session.get(StreamEditor, stream_id)
        assert row is not None
        row.draft_status = "dirty"
        raise RuntimeError("force rollback")

    with immediate_write_transaction(engine) as session:
        row = session.get(StreamEditor, stream_id)
        assert row is not None
        row.draft_status = "dirty"

    with engine.connect() as connection:
        status = connection.execute(
            text("SELECT draft_status FROM stream_editor WHERE stream_id = :sid"),
            {"sid": stream_id},
        ).scalar_one()
    assert status == "dirty"


# --- Concurrent BEGIN IMMEDIATE ---


def test_second_writer_waits_for_first_immediate_transaction(engine: Engine) -> None:
    stream_id = 70_001
    insert_stream_editor(engine, stream_id, dirty=True)

    join_timeout_s = max(15.0, SQLITE_BUSY_TIMEOUT_MS / 1000 + 5)
    second_thread_name = "sqlite-test-second-writer"

    first_holding = threading.Event()
    release_first = threading.Event()
    begin_immediate_dispatched = threading.Event()
    second_inside_write_block = threading.Event()
    second_finished = threading.Event()

    thread_errors: list[BaseException] = []
    second_payload: dict[str, object] = {}
    cursor_observation = {"begin_immediate_while_first_open": False}

    def observe_second_connection(
        _conn: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        if threading.current_thread().name != second_thread_name:
            return
        if not statement.strip().upper().startswith("BEGIN IMMEDIATE"):
            return
        if first_holding.is_set() and not release_first.is_set():
            cursor_observation["begin_immediate_while_first_open"] = True
        begin_immediate_dispatched.set()

    event.listen(engine, "before_cursor_execute", observe_second_connection)

    def hold_first_write_lock() -> None:
        try:
            with immediate_write_transaction(engine) as session:
                row = session.get(StreamEditor, stream_id)
                assert row is not None
                row.publish_state = "blocked"
                session.flush()
                first_holding.set()
                assert release_first.wait(timeout=30)
        except BaseException as exc:  # noqa: BLE001 — re-raised on main thread
            thread_errors.append(exc)

    def compete_for_write_lock() -> None:
        try:
            assert first_holding.wait(timeout=30)
            with immediate_write_transaction(engine) as session:
                second_inside_write_block.set()
                row = session.get(StreamEditor, stream_id)
                second_payload["publish_state"] = (
                    row.publish_state if row is not None else None
                )
                result = session.execute(
                    text(
                        """
                        UPDATE stream_editor
                        SET publish_state = 'idle'
                        WHERE stream_id = :sid AND publish_state = 'idle'
                        """
                    ),
                    {"sid": stream_id},
                )
                second_payload["idle_rowcount"] = result.rowcount
        except BaseException as exc:  # noqa: BLE001
            thread_errors.append(exc)
        finally:
            second_finished.set()

    first_thread = threading.Thread(
        target=hold_first_write_lock, name="sqlite-test-first-writer"
    )
    second_thread = threading.Thread(
        target=compete_for_write_lock, name=second_thread_name
    )
    first_thread.start()
    second_thread.start()

    try:
        assert first_holding.wait(timeout=10), (
            "first writer did not acquire IMMEDIATE lock"
        )
        assert begin_immediate_dispatched.wait(timeout=10), (
            "second writer did not dispatch BEGIN IMMEDIATE"
        )
        assert cursor_observation["begin_immediate_while_first_open"], (
            "BEGIN IMMEDIATE was not issued while the first transaction was open"
        )
        assert not second_inside_write_block.is_set(), (
            "second writer entered the write block before the first transaction ended"
        )
        assert not second_finished.is_set(), (
            "second writer finished before the first transaction was released"
        )

        with engine.connect() as connection:
            visible_state = connection.execute(
                text("SELECT publish_state FROM stream_editor WHERE stream_id = :sid"),
                {"sid": stream_id},
            ).scalar_one()
        assert visible_state == "idle", (
            "uncommitted first transaction must stay invisible to other connections"
        )
    finally:
        release_first.set()
        first_thread.join(timeout=join_timeout_s)
        second_finished.wait(timeout=join_timeout_s)
        second_thread.join(timeout=join_timeout_s)
        event.remove(engine, "before_cursor_execute", observe_second_connection)
        assert not first_thread.is_alive(), "first writer thread did not stop"
        assert not second_thread.is_alive(), "second writer thread did not stop"

    if thread_errors:
        raise thread_errors[0]

    assert second_payload["publish_state"] == "blocked"
    assert second_payload["idle_rowcount"] == 0

"""SQLite models for stream editor state (approved schema only)."""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class StreamEditor(Base):
    __tablename__ = "stream_editor"
    __table_args__ = (
        CheckConstraint(
            "draft_status IN ('clean', 'dirty')",
            name="ck_stream_editor_draft_status",
        ),
        CheckConstraint(
            "publish_state IN ('idle', 'blocked', 'checked_same_base', "
            "'checked_diverged')",
            name="ck_stream_editor_publish_state",
        ),
        CheckConstraint(
            "publish_state = 'idle' OR draft_status = 'dirty'",
            name="ck_stream_editor_publish_guard",
        ),
        Index("ix_stream_editor_campaign_id", "campaign_id"),
    )

    stream_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=False
    )
    campaign_id: Mapped[int] = mapped_column(Integer, nullable=False)
    draft_status: Mapped[str] = mapped_column(String, nullable=False)
    publish_state: Mapped[str] = mapped_column(
        String, nullable=False, server_default=text("'idle'")
    )


_STREAM_OFFER_ROW_CHECK = """
(base_placement IN ('list', 'archive', 'none'))
AND (placement IN ('list', 'archive'))
AND NOT (base_placement = 'none' AND placement = 'archive')
AND (
    (base_placement = 'list'
        AND base_share IS NOT NULL
        AND base_state IS NOT NULL
        AND base_position IS NOT NULL
        AND confirmed_share IS NOT NULL
        AND confirmed_state IS NOT NULL
        AND confirmed_share = base_share
        AND confirmed_state = base_state)
    OR (base_placement = 'archive'
        AND base_share IS NULL
        AND base_state IS NULL
        AND base_position IS NULL
        AND confirmed_share IS NOT NULL
        AND confirmed_state IS NOT NULL)
    OR (base_placement = 'none'
        AND base_share IS NULL
        AND base_state IS NULL
        AND base_position IS NULL
        AND confirmed_share IS NULL
        AND confirmed_state IS NULL
        AND placement = 'list')
)
AND (
    (placement = 'list'
        AND draft_share IS NOT NULL
        AND draft_state IS NOT NULL
        AND draft_position IS NOT NULL)
    OR (placement = 'archive'
        AND draft_share IS NULL
        AND draft_state IS NULL
        AND draft_position IS NULL)
)
AND (
    (base_pinned = 0 AND base_pinned_share IS NULL)
    OR (base_pinned = 1 AND base_pinned_share IS NOT NULL)
)
AND (
    (pinned = 0 AND pinned_share IS NULL)
    OR (pinned = 1 AND pinned_share IS NOT NULL)
)
AND base_pinned IN (0, 1)
AND pinned IN (0, 1)
AND (
    placement != 'list' OR pinned = 0 OR draft_share = pinned_share
)
"""


class StreamOffer(Base):
    __tablename__ = "stream_offer"
    __table_args__ = (
        CheckConstraint(_STREAM_OFFER_ROW_CHECK, name="ck_stream_offer_row"),
        Index(
            "uq_stream_offer_base_position",
            "stream_id",
            "base_position",
            unique=True,
            sqlite_where=text("base_placement = 'list'"),
        ),
        Index(
            "uq_stream_offer_draft_position",
            "stream_id",
            "draft_position",
            unique=True,
            sqlite_where=text("placement = 'list'"),
        ),
    )

    stream_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("stream_editor.stream_id", ondelete="CASCADE"),
        primary_key=True,
    )
    offer_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    base_placement: Mapped[str] = mapped_column(String, nullable=False)
    base_share: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_state: Mapped[str | None] = mapped_column(String, nullable=True)
    base_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed_share: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed_state: Mapped[str | None] = mapped_column(String, nullable=True)
    placement: Mapped[str] = mapped_column(String, nullable=False)
    draft_share: Mapped[int | None] = mapped_column(Integer, nullable=True)
    draft_state: Mapped[str | None] = mapped_column(String, nullable=True)
    draft_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_pinned: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    base_pinned_share: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pinned: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    pinned_share: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offer_name: Mapped[str | None] = mapped_column(String, nullable=True)

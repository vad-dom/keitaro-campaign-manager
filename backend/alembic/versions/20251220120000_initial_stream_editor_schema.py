"""Initial stream_editor and stream_offer tables.

Revision ID: 20251220120000
Revises:
Create Date: 2025-12-20 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20251220120000"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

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


def upgrade() -> None:
    op.create_table(
        "stream_editor",
        sa.Column("stream_id", sa.Integer(), nullable=False),
        sa.Column("campaign_id", sa.Integer(), nullable=False),
        sa.Column("draft_status", sa.String(), nullable=False),
        sa.Column(
            "publish_state",
            sa.String(),
            nullable=False,
            server_default=sa.text("'idle'"),
        ),
        sa.CheckConstraint(
            "draft_status IN ('clean', 'dirty')",
            name="ck_stream_editor_draft_status",
        ),
        sa.CheckConstraint(
            "publish_state IN ('idle', 'blocked', 'checked_same_base', "
            "'checked_diverged')",
            name="ck_stream_editor_publish_state",
        ),
        sa.CheckConstraint(
            "publish_state = 'idle' OR draft_status = 'dirty'",
            name="ck_stream_editor_publish_guard",
        ),
        sa.PrimaryKeyConstraint("stream_id"),
    )
    op.create_index(
        "ix_stream_editor_campaign_id",
        "stream_editor",
        ["campaign_id"],
        unique=False,
    )

    op.create_table(
        "stream_offer",
        sa.Column("stream_id", sa.Integer(), nullable=False),
        sa.Column("offer_id", sa.Integer(), nullable=False),
        sa.Column("base_placement", sa.String(), nullable=False),
        sa.Column("base_share", sa.Integer(), nullable=True),
        sa.Column("base_state", sa.String(), nullable=True),
        sa.Column("base_position", sa.Integer(), nullable=True),
        sa.Column("confirmed_share", sa.Integer(), nullable=True),
        sa.Column("confirmed_state", sa.String(), nullable=True),
        sa.Column("placement", sa.String(), nullable=False),
        sa.Column("draft_share", sa.Integer(), nullable=True),
        sa.Column("draft_state", sa.String(), nullable=True),
        sa.Column("draft_position", sa.Integer(), nullable=True),
        sa.Column(
            "base_pinned",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("base_pinned_share", sa.Integer(), nullable=True),
        sa.Column(
            "pinned",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("pinned_share", sa.Integer(), nullable=True),
        sa.Column("offer_name", sa.String(), nullable=True),
        sa.CheckConstraint(_STREAM_OFFER_ROW_CHECK, name="ck_stream_offer_row"),
        sa.ForeignKeyConstraint(
            ["stream_id"],
            ["stream_editor.stream_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("stream_id", "offer_id"),
    )
    op.create_index(
        "uq_stream_offer_base_position",
        "stream_offer",
        ["stream_id", "base_position"],
        unique=True,
        sqlite_where=sa.text("base_placement = 'list'"),
    )
    op.create_index(
        "uq_stream_offer_draft_position",
        "stream_offer",
        ["stream_id", "draft_position"],
        unique=True,
        sqlite_where=sa.text("placement = 'list'"),
    )


def downgrade() -> None:
    op.drop_index("uq_stream_offer_draft_position", table_name="stream_offer")
    op.drop_index("uq_stream_offer_base_position", table_name="stream_offer")
    op.drop_table("stream_offer")
    op.drop_index("ix_stream_editor_campaign_id", table_name="stream_editor")
    op.drop_table("stream_editor")

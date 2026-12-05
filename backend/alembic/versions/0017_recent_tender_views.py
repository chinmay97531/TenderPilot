"""Persist bounded account-owned tender browsing history."""

import sqlalchemy as sa

from alembic import op

revision = "0017_recent_tender_views"
down_revision = "0016_catalog_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "viewed_tenders",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column(
            "tender_id",
            sa.Uuid(),
            sa.ForeignKey("tenders.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "viewed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_viewed_tenders_user_viewed", "viewed_tenders", ["user_id", "viewed_at"])


def downgrade() -> None:
    op.drop_table("viewed_tenders")

"""Persist account-owned bid preparations and reconciliation history."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0012_bid_preparation"
down_revision = "0011_private_eligibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "preparation_workspaces",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("business_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tender_id", sa.Uuid(), sa.ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "assessment_id",
            sa.Uuid(),
            sa.ForeignKey("local_eligibility_assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "review_id",
            sa.Uuid(),
            sa.ForeignKey("local_requirement_revisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("plan", JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "uq_active_preparation_profile_tender",
        "preparation_workspaces",
        ["profile_id", "tender_id"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )
    op.create_index(
        "ix_preparation_profile_updated",
        "preparation_workspaces",
        ["profile_id", "updated_at"],
    )
    op.create_table(
        "preparation_history",
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("preparation_workspaces.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("review_id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("plan", JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("preparation_history")
    op.drop_table("preparation_workspaces")

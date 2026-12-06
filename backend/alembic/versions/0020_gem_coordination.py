"""Persist GeM schedule progress and shared request budgets."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0020_gem_coordination"
down_revision = "0019_document_acquisition"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "document_acquisition_state",
        sa.Column(
            "coordination",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("document_acquisition_state", "coordination")

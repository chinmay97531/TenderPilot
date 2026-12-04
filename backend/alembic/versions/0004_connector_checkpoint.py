"""Persist connector checkpoints with their ingestion runs."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004_connector_checkpoint"
down_revision = "0003_connector_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ingestion_jobs", sa.Column("connector_checkpoint", postgresql.JSONB()))


def downgrade() -> None:
    op.drop_column("ingestion_jobs", "connector_checkpoint")

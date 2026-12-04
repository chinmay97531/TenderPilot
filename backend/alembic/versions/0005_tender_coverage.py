"""Store observed procurement flags and parent provider identities."""

import sqlalchemy as sa

from alembic import op

revision = "0005_tender_coverage"
down_revision = "0004_connector_checkpoint"
branch_labels = None
depends_on = None

FLAGS = ("is_boq", "is_custom", "is_global", "is_high_value")


def upgrade() -> None:
    op.add_column("tenders", sa.Column("parent_provider_id", sa.String(180), nullable=True))
    for name in FLAGS:
        op.add_column("tenders", sa.Column(name, sa.Boolean(), nullable=True))
    op.create_index("ix_tenders_source_parent", "tenders", ["source_key", "parent_provider_id"])


def downgrade() -> None:
    op.drop_index("ix_tenders_source_parent", table_name="tenders")
    for name in (*FLAGS, "parent_provider_id"):
        op.drop_column("tenders", name)

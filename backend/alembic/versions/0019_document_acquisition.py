"""Persist authorized document acquisition jobs and source pacing."""

import sqlalchemy as sa

from alembic import op

revision = "0019_document_acquisition"
down_revision = "0018_account_avatars"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_acquisitions",
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("tender_documents.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(12), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("last_started_at", sa.DateTime(timezone=True)),
        sa.Column("claim", sa.Uuid()),
        sa.Column("error_code", sa.String(48)),
        sa.CheckConstraint("status IN ('queued', 'fetching', 'stored', 'failed')", name="status"),
    )
    op.create_index(
        "ix_document_acquisitions_due", "document_acquisitions", ["status", "available_at"]
    )
    op.create_table(
        "document_acquisition_state",
        sa.Column("source_key", sa.String(32), primary_key=True),
        sa.Column("next_request_at", sa.DateTime(timezone=True)),
        sa.Column("last_worker_at", sa.DateTime(timezone=True)),
        sa.Column("last_scheduled_at", sa.DateTime(timezone=True)),
        sa.Column("pause_code", sa.String(48)),
        sa.Column("download_requests", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("stored_payloads", sa.BigInteger(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("document_acquisition_state")
    op.drop_table("document_acquisitions")

"""Persist tender analysis, fingerprints, durable jobs and measured usage."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0007_ai_intelligence"
down_revision = "0006_document_processing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tender_analyses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "tender_id", sa.Uuid(), sa.ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("model", sa.String(140), nullable=False),
        sa.Column("prompt_version", sa.String(60), nullable=False),
        sa.Column("schema_version", sa.String(20), nullable=False),
        sa.Column("source_versions", postgresql.JSONB(), nullable=False),
        sa.Column("result", postgresql.JSONB()),
        sa.Column("status", sa.String(16), server_default="queued", nullable=False),
        *(
            sa.Column(name, sa.Integer(), server_default="0", nullable=False)
            for name in (
                "attempts",
                "input_tokens",
                "output_tokens",
                "cached_tokens",
                "reserved_input",
                "reserved_output",
                "requests",
                "reuse_count",
                "citation_failures",
            )
        ),
        sa.Column("estimated_cost", sa.Numeric(18, 8)),
        sa.Column(
            "available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("claim", sa.Uuid()),
        sa.Column("error_code", sa.String(60)),
        sa.Column(
            "warnings", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.UniqueConstraint("tender_id", "fingerprint"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'partial', 'failed', 'stale')",
            name=op.f("ck_tender_analyses_status"),
        ),
    )
    op.create_index("ix_tender_analyses_queue", "tender_analyses", ["status", "available_at"])
    op.create_index("ix_tender_analyses_history", "tender_analyses", ["tender_id", "created_at"])


def downgrade() -> None:
    op.drop_table("tender_analyses")

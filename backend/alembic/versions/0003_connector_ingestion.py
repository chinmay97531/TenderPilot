"""Extend the catalog for source connectors and ingestion statistics."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003_connector_ingestion"
down_revision = "0002_tender_catalog"
branch_labels = None
depends_on = None


def columns() -> dict[str, tuple[sa.Column, ...]]:
    timestamp = sa.DateTime(timezone=True)

    return {
        "tender_sources": (
            sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
            sa.Column(
                "configuration",
                postgresql.JSONB(),
                server_default=sa.text("'{}'::jsonb"),
                nullable=False,
            ),
            sa.Column("created_at", timestamp, server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", timestamp, server_default=sa.func.now(), nullable=False),
        ),
        "tenders": (
            sa.Column("provider_external_id", sa.String(180)),
            sa.Column("catalog_visible", sa.Boolean(), server_default=sa.true(), nullable=False),
            sa.Column("ministry", sa.String(240)),
            sa.Column("quantity", sa.Numeric(18, 3)),
            sa.Column("tender_type", sa.String(20)),
            sa.Column("starts_at", timestamp),
            sa.Column("parent_reference", sa.String(180)),
            sa.Column(
                "raw_metadata",
                postgresql.JSONB(),
                server_default=sa.text("'{}'::jsonb"),
                nullable=False,
            ),
            sa.Column("connector_fingerprint", sa.String(64)),
            sa.Column("connector_observed_at", timestamp),
            sa.Column("connector_seen_at", timestamp),
            sa.Column("has_corrigendum", sa.Boolean()),
            sa.Column("has_representation", sa.Boolean()),
        ),
        "tender_documents": (
            sa.Column("document_type", sa.String(32), server_default="bid", nullable=False),
            sa.Column("content_hash", sa.String(64)),
            sa.Column("processing_status", sa.String(20), server_default="linked", nullable=False),
            sa.Column("updated_at", timestamp, server_default=sa.func.now(), nullable=False),
        ),
        "ingestion_jobs": tuple(
            sa.Column(name, sa.Integer(), server_default="0", nullable=False)
            for name in (
                "pages_processed",
                "records_inserted",
                "records_updated",
                "records_skipped",
                "records_failed",
            )
        ),
    }


def upgrade() -> None:
    for table, additions in columns().items():
        for column in additions:
            op.add_column(table, column)
    op.create_unique_constraint(
        op.f("uq_tenders_source_key_provider_external_id"),
        "tenders",
        ["source_key", "provider_external_id"],
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM tenders WHERE catalog_visible IS FALSE)
               OR EXISTS (SELECT 1 FROM tender_documents WHERE processing_status = 'unverified')
            THEN
                RAISE EXCEPTION 'Archive private connector records before downgrading';
            END IF;
        END $$;
    """)
    op.drop_constraint(
        op.f("uq_tenders_source_key_provider_external_id"), "tenders", type_="unique"
    )
    for table, additions in reversed(tuple(columns().items())):
        for column in reversed(additions):
            op.drop_column(table, column.name)

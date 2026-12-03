"""Add public tender catalog and ingestion history

Revision ID: 0002_tender_catalog
Revises: 0001_enable_pgvector
Create Date: 2026-12-03 14:22:35.345242+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_tender_catalog"
down_revision: str | Sequence[str] | None = "0001_enable_pgvector"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tender_categories",
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tender_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_tender_categories_name")),
    )
    op.create_table(
        "tender_sources",
        sa.Column("key", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("homepage", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_tender_sources")),
    )
    op.create_table(
        "ingestion_jobs",
        sa.Column("source_key", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("records_seen", sa.Integer(), nullable=False),
        sa.Column("records_changed", sa.Integer(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'failed')",
            name=op.f("ck_ingestion_jobs_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["source_key"],
            ["tender_sources.key"],
            name=op.f("fk_ingestion_jobs_source_key_tender_sources"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingestion_jobs")),
    )
    op.create_index(
        "ix_ingestion_jobs_source_created",
        "ingestion_jobs",
        ["source_key", "created_at"],
        unique=False,
    )
    op.create_table(
        "tenders",
        sa.Column("source_key", sa.String(length=32), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("external_id", sa.String(length=180), nullable=False),
        sa.Column("reference_number", sa.String(length=180), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("organization", sa.String(length=240), nullable=True),
        sa.Column("department", sa.String(length=240), nullable=True),
        sa.Column("state", sa.String(length=120), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("estimated_value", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("emd", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("published_on", sa.Date(), nullable=True),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_status", sa.String(length=12), nullable=False),
        sa.Column("msme_exemption", sa.Boolean(), nullable=True),
        sa.Column("official_url", sa.Text(), nullable=False),
        sa.Column("listing_url", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("source_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('simple', reference_number || ' ' || title || ' ' ||"
                " coalesce(description, '') || ' ' || coalesce(organization, '') || ' '"
                " || coalesce(department, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_status IN ('open', 'closed', 'cancelled', 'unknown')",
            name=op.f("ck_tenders_valid_source_status"),
        ),
        sa.CheckConstraint("emd >= 0", name=op.f("ck_tenders_nonnegative_emd")),
        sa.CheckConstraint("estimated_value >= 0", name=op.f("ck_tenders_nonnegative_value")),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["tender_categories.id"],
            name=op.f("fk_tenders_category_id_tender_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["source_key"],
            ["tender_sources.key"],
            name=op.f("fk_tenders_source_key_tender_sources"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tenders")),
        sa.UniqueConstraint(
            "source_key", "external_id", name=op.f("uq_tenders_source_key_external_id")
        ),
    )
    op.create_index(op.f("ix_tenders_category_id"), "tenders", ["category_id"], unique=False)
    op.create_index("ix_tenders_closing_id", "tenders", ["closes_at", "id"], unique=False)
    op.create_index("ix_tenders_published_id", "tenders", ["published_on", "id"], unique=False)
    op.create_index(
        op.f("ix_tenders_reference_number"), "tenders", ["reference_number"], unique=False
    )
    op.create_index(
        "ix_tenders_search_vector",
        "tenders",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(op.f("ix_tenders_state"), "tenders", ["state"], unique=False)
    op.create_table(
        "tender_corrigenda",
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("external_id", sa.String(length=180), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("published_on", sa.Date(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tender_id"],
            ["tenders.id"],
            name=op.f("fk_tender_corrigenda_tender_id_tenders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tender_corrigenda")),
        sa.UniqueConstraint(
            "tender_id", "external_id", name=op.f("uq_tender_corrigenda_tender_id_external_id")
        ),
    )
    op.create_table(
        "tender_documents",
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tender_id"],
            ["tenders.id"],
            name=op.f("fk_tender_documents_tender_id_tenders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tender_documents")),
        sa.UniqueConstraint("tender_id", "url", name=op.f("uq_tender_documents_tender_id_url")),
    )
    op.create_table(
        "tender_revisions",
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("previous_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tender_id"],
            ["tenders.id"],
            name=op.f("fk_tender_revisions_tender_id_tenders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tender_revisions")),
    )
    op.create_index(
        op.f("ix_tender_revisions_tender_id"), "tender_revisions", ["tender_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_tender_revisions_tender_id"), table_name="tender_revisions")
    op.drop_table("tender_revisions")
    op.drop_table("tender_documents")
    op.drop_table("tender_corrigenda")
    op.drop_index(op.f("ix_tenders_state"), table_name="tenders")
    op.drop_index("ix_tenders_search_vector", table_name="tenders", postgresql_using="gin")
    op.drop_index(op.f("ix_tenders_reference_number"), table_name="tenders")
    op.drop_index("ix_tenders_published_id", table_name="tenders")
    op.drop_index("ix_tenders_closing_id", table_name="tenders")
    op.drop_index(op.f("ix_tenders_category_id"), table_name="tenders")
    op.drop_table("tenders")
    op.drop_index("ix_ingestion_jobs_source_created", table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")
    op.drop_table("tender_sources")
    op.drop_table("tender_categories")

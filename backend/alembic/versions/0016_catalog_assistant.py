"""Allow catalog conversations and explicitly authorize searchable documents."""

import sqlalchemy as sa

from alembic import op

revision = "0016_catalog_assistant"
down_revision = "0015_google_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tender_documents",
        sa.Column("assistant_searchable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("assistant_conversations", "tender_id", nullable=True)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM assistant_conversations WHERE tender_id IS NULL) THEN
                RAISE EXCEPTION 'Preserve catalog conversations before downgrading';
            END IF;
        END $$;
        """)
    op.alter_column("assistant_conversations", "tender_id", nullable=False)
    op.drop_column("tender_documents", "assistant_searchable")

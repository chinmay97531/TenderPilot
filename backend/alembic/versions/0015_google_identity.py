"""Store a stable Google account identity alongside existing credentials."""

import sqlalchemy as sa

from alembic import op

revision = "0015_google_identity"
down_revision = "0014_alert_scan_progress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("google_subject", sa.String(255)))
    op.create_unique_constraint(op.f("uq_users_google_subject"), "users", ["google_subject"])


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM users WHERE google_subject IS NOT NULL) THEN
                RAISE EXCEPTION 'Preserve Google-linked accounts before downgrading';
            END IF;
        END $$;
        """)
    op.drop_constraint(op.f("uq_users_google_subject"), "users", type_="unique")
    op.drop_column("users", "google_subject")

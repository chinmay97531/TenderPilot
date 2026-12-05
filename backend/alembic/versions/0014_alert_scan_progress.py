"""Persist alert scan progress and baseline pre-alert saves."""

import sqlalchemy as sa

from alembic import op

revision = "0014_alert_scan_progress"
down_revision = "0013_alerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_scan_cursors",
        sa.Column("stream", sa.String(32), primary_key=True),
        sa.Column("after_id", sa.Uuid(), nullable=False),
        sa.Column("after_secondary_id", sa.Uuid()),
    )
    op.add_column(
        "saved_searches",
        sa.Column("next_alert_page", sa.Integer(), server_default="1", nullable=False),
    )
    # Existing watches may have unprocessed changes. Only baseline saves that never had one.
    op.execute(
        """
        INSERT INTO alert_watches (user_id, tender_id, closes_at, corrigendum_id)
        SELECT saved.user_id, saved.tender_id, tender.closes_at, latest.id
        FROM saved_tenders AS saved
        JOIN tenders AS tender ON tender.id = saved.tender_id
        LEFT JOIN LATERAL (
            SELECT correction.id
            FROM tender_corrigenda AS correction
            WHERE correction.tender_id = saved.tender_id
            ORDER BY correction.created_at DESC, correction.id DESC
            LIMIT 1
        ) AS latest ON true
        WHERE NOT EXISTS (
            SELECT 1 FROM alert_watches AS watch
            WHERE watch.user_id = saved.user_id AND watch.tender_id = saved.tender_id
        )
        ON CONFLICT (user_id, tender_id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_column("saved_searches", "next_alert_page")
    op.drop_table("alert_scan_cursors")

"""Add private account avatar references and a durable cleanup queue."""

import sqlalchemy as sa

from alembic import op

revision = "0018_account_avatars"
down_revision = "0017_recent_tender_views"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_object_key", sa.String(96)))
    op.add_column("users", sa.Column("avatar_source", sa.String(6)))
    op.add_column(
        "users",
        sa.Column("avatar_google_checked", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_unique_constraint("uq_users_avatar_object_key", "users", ["avatar_object_key"])
    op.create_check_constraint(
        "avatar_reference",
        "users",
        "(avatar_object_key IS NULL AND avatar_source IS NULL) OR "
        "(avatar_object_key IS NOT NULL AND avatar_source IS NOT NULL "
        "AND avatar_source IN ('google', 'custom'))",
    )
    op.create_table(
        "avatar_cleanup",
        sa.Column("object_key", sa.String(96), primary_key=True),
        sa.Column("not_before", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_avatar_cleanup_not_before", "avatar_cleanup", ["not_before"])


def downgrade() -> None:
    op.drop_table("avatar_cleanup")
    op.drop_constraint("avatar_reference", "users", type_="check")
    op.drop_column("users", "avatar_google_checked")
    op.drop_column("users", "avatar_source")
    op.drop_constraint("uq_users_avatar_object_key", "users", type_="unique")
    op.drop_column("users", "avatar_object_key")

"""HTTP validators per feed URL, so feed collectors poll with conditional requests."""

import sqlalchemy as sa
from alembic import op

revision = "feed_state_0001"
down_revision = "withdrawals_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feed_state",
        sa.Column("feed_url", sa.String(1024), primary_key=True),
        sa.Column("etag", sa.String(512)),
        sa.Column("last_modified", sa.String(128)),
        sa.Column("last_status", sa.Integer(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("feed_state")

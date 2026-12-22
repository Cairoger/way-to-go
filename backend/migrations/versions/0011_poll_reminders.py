"""Track in-app reminders per member and poll round."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "notification_preferences",
        sa.Column("poll_reminders", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "poll_reminders",
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "round_id",
            sa.String(36),
            sa.ForeignKey("poll_rounds.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("read_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_poll_reminders_round_id", "poll_reminders", ["round_id"])


def downgrade():
    op.drop_table("poll_reminders")
    op.drop_column("notification_preferences", "poll_reminders")

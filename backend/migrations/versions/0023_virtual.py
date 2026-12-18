"""Separate timed practice from official submissions."""
from alembic import op
import sqlalchemy as sa

revision = "0023_virtual"
down_revision = "0022_judge_metrics"
branch_labels = depends_on = None


def upgrade():
    op.create_table("virtual_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("contest_id", sa.Integer(), sa.ForeignKey("contests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("contest_id", "user_id", name="uq_virtual_participant"))
    op.create_table("virtual_entries",
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("submissions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("virtual_sessions.id", ondelete="CASCADE"), nullable=False))
    op.create_index("ix_virtual_entries_session_id", "virtual_entries", ["session_id"])


def downgrade():
    op.drop_table("virtual_entries")
    op.drop_table("virtual_sessions")

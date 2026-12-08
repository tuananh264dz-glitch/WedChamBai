"""Lưu các lần chạy thử độc lập với bài nộp."""
from alembic import op
import sqlalchemy as sa

revision = "0017_run_requests"
down_revision = "0016_submission_solved_index"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("run_requests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String, nullable=False),
        sa.Column("code_gz", sa.LargeBinary, nullable=False),
        sa.Column("input_text", sa.Text, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("verdict", sa.String),
        sa.Column("stdout", sa.Text, nullable=False),
        sa.Column("stderr", sa.Text, nullable=False),
        sa.Column("time_ms", sa.Integer),
        sa.Column("memory_kb", sa.Integer),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sqlite_autoincrement=True)
    op.create_index("ix_runs_user_created", "run_requests", ["user_id", "created_at"])
    op.create_index("ix_run_requests_created_at", "run_requests", ["created_at"])


def downgrade():
    op.drop_table("run_requests")
    op.execute("DELETE FROM jobs WHERE job_type = 'run'")

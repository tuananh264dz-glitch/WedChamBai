"""Persist per-test points and job durations."""
from alembic import op
import sqlalchemy as sa

revision = "0022_judge_metrics"
down_revision = "0021_profile_extra"
branch_labels = depends_on = None


def upgrade():
    op.add_column("problems", sa.Column("weighted_scoring", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("submission_results", sa.Column("max_score", sa.Float()))
    op.add_column("jobs", sa.Column("started_at", sa.DateTime(timezone=True)))
    op.add_column("jobs", sa.Column("finished_at", sa.DateTime(timezone=True)))
    op.create_index("ix_jobs_finished_at", "jobs", ["finished_at"])


def downgrade():
    op.drop_index("ix_jobs_finished_at", table_name="jobs")
    op.drop_column("jobs", "finished_at")
    op.drop_column("jobs", "started_at")
    op.drop_column("submission_results", "max_score")
    op.drop_column("problems", "weighted_scoring")

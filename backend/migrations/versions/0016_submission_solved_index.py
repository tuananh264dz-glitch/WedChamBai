"""Index accepted submissions by problem and user."""
from alembic import op


revision = "0016_submission_solved_index"
down_revision = "0015_job_attempts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_submissions_problem_verdict_user",
        "submissions",
        ["problem_id", "verdict", "user_id"],
    )


def downgrade():
    op.drop_index("ix_submissions_problem_verdict_user", table_name="submissions")

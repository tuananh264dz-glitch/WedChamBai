"""Add live submission progress, testcase samples, and configurable problem points."""
from alembic import op
import sqlalchemy as sa

revision = "0006_live_submission_results"
down_revision = "0005_optional_input_validator"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("problems", sa.Column("total_points", sa.Float(), nullable=False, server_default="100"))
    op.add_column("submissions", sa.Column("progress_phase", sa.String(20), nullable=False, server_default="QUEUED"))
    op.add_column("submissions", sa.Column("current_test", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("submissions", sa.Column("total_tests", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("submission_results", sa.Column("sample_input", sa.Text(), nullable=True))
    op.add_column("submission_results", sa.Column("sample_expected", sa.Text(), nullable=True))
    op.add_column("submission_results", sa.Column("sample_actual", sa.Text(), nullable=True))
    op.add_column("submission_results", sa.Column("sample_truncated", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("submission_results", "sample_truncated")
    op.drop_column("submission_results", "sample_actual")
    op.drop_column("submission_results", "sample_expected")
    op.drop_column("submission_results", "sample_input")
    op.drop_column("submissions", "total_tests")
    op.drop_column("submissions", "current_test")
    op.drop_column("submissions", "progress_phase")
    op.drop_column("problems", "total_points")

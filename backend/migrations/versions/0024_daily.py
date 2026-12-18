"""Keep a learner's assignment stable throughout a Vietnamese calendar day."""
from alembic import op
import sqlalchemy as sa

revision = "0024_daily"
down_revision = "0023_virtual"
branch_labels = depends_on = None


def upgrade():
    op.create_table("daily_challenges",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("problem_id", sa.Integer(), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=False))
    op.create_index("ix_daily_challenges_problem_id", "daily_challenges", ["problem_id"])


def downgrade():
    op.drop_table("daily_challenges")

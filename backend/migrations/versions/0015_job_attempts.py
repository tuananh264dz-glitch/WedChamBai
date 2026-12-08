"""Track bounded judge job retries."""
from alembic import op
import sqlalchemy as sa


revision = "0015_job_attempts"
down_revision = "0014_user_token_version"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("jobs", sa.Column("attempts", sa.Integer(), server_default="0", nullable=False))


def downgrade():
    op.drop_column("jobs", "attempts")

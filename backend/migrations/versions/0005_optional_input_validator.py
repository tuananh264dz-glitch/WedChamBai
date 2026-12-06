"""Persist an optional generator input validator."""
from alembic import op
import sqlalchemy as sa

revision = "0005_optional_input_validator"
down_revision = "0004_testcase_generation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("generators", sa.Column("validator_code_gz", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("generators", "validator_code_gz")

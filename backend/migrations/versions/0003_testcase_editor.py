"""Add testcase management metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0003_testcase_editor"
down_revision = "0002_problem_fts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("testcases", sa.Column("source", sa.String(20), nullable=False, server_default="import"))
    op.add_column("testcases", sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("testcases", sa.Column("is_sample", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("testcases", sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"))


def downgrade():
    op.drop_column("testcases", "weight")
    op.drop_column("testcases", "is_sample")
    op.drop_column("testcases", "locked")
    op.drop_column("testcases", "source")

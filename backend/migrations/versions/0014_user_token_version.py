"""Add per-user session revocation version."""
from alembic import op
import sqlalchemy as sa


revision = "0014_user_token_version"
down_revision = "0013_temp_password_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("token_version", sa.Integer(), server_default="0", nullable=False))


def downgrade():
    op.drop_column("users", "token_version")

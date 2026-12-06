"""Temporary first-login password and unique email addresses."""
from alembic import op
import sqlalchemy as sa

revision = "0013_temp_password_accounts"
down_revision = "0012_accounts_attempts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index(
        "uq_users_email_lower",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        sqlite_where=sa.text("email <> ''"),
    )


def downgrade():
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_column("users", "must_change_password")

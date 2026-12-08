"""Thông tin hồ sơ, hoạt động và theo dõi."""
from alembic import op
import sqlalchemy as sa

revision = "0021_profile_extra"
down_revision = "0020_contest_ratings"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("country", sa.String(2)))
    op.add_column("users", sa.Column("school", sa.String(120)))
    op.add_column("users", sa.Column("organization", sa.String(120)))
    op.add_column("users", sa.Column("last_active_at", sa.DateTime(timezone=True)))
    op.create_index("ix_users_last_active_at", "users", ["last_active_at"])
    op.create_table("follows",
        sa.Column("follower_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("followee_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("follower_id <> followee_id"))
    op.create_index("ix_follows_followee_id", "follows", ["followee_id"])


def downgrade():
    op.drop_table("follows")
    op.drop_index("ix_users_last_active_at", table_name="users")
    for name in ("last_active_at", "organization", "school", "country"):
        op.drop_column("users", name)

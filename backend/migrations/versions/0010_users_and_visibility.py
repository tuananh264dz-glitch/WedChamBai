"""Add user identities and problem visibility while preserving the owner data."""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0010_users_and_visibility"
down_revision = "0009_problem_sort_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(40), nullable=False, unique=True),
        sa.Column("display_name", sa.String(80), nullable=False, server_default=""),
        sa.Column("email", sa.String(254), nullable=False, server_default=""),
        sa.Column("bio", sa.Text(), nullable=False, server_default=""),
        sa.Column("avatar_name", sa.String(255), nullable=True),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    bind = op.get_bind()
    settings = dict(bind.execute(sa.text("SELECT key, value FROM settings")).all())
    bind.execute(sa.text(
        "INSERT INTO users (id, username, display_name, email, bio, avatar_name, password_hash, role, created_at) "
        "VALUES (1, 'owner', :name, :email, :bio, :avatar, :password_hash, 'owner', :created)"
    ), {"name": settings.get("profile_display_name", "Chủ hệ thống"),
        "email": settings.get("profile_email", ""), "bio": settings.get("profile_bio", ""),
        "avatar": settings.get("profile_avatar"), "password_hash": settings.get("owner_password_hash"),
        "created": datetime.now(timezone.utc).isoformat()})

    # SQLite cannot add FK constraints in place without rebuilding the FTS-backed problems table.
    op.add_column("problems", sa.Column("owner_id", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("problems", sa.Column("visibility", sa.String(20), nullable=False, server_default="public"))
    op.add_column("problems", sa.Column("group_id", sa.Integer(), nullable=True))
    op.create_index("ix_problems_owner_id", "problems", ["owner_id"])
    op.create_index("ix_problems_visibility", "problems", ["visibility"])
    op.create_index("ix_problems_group_id", "problems", ["group_id"])

    op.add_column("submissions", sa.Column("user_id", sa.Integer(), nullable=False, server_default="1"))
    op.create_index("ix_submissions_user_id", "submissions", ["user_id"])

    op.rename_table("daily_stats", "daily_stats_legacy")
    op.create_table(
        "daily_stats",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("date", sa.Date(), primary_key=True),
        sa.Column("submissions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("points_gained", sa.Float(), nullable=False, server_default="0"),
        sa.Column("public_submissions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("public_accepted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("public_points_gained", sa.Float(), nullable=False, server_default="0"),
    )
    bind.execute(sa.text(
        "INSERT INTO daily_stats (user_id, date, submissions, accepted, points_gained, "
        "public_submissions, public_accepted, public_points_gained) "
        "SELECT 1, date, submissions, accepted, points_gained, submissions, accepted, points_gained "
        "FROM daily_stats_legacy"
    ))
    op.drop_table("daily_stats_legacy")


def downgrade():
    bind = op.get_bind()
    op.rename_table("daily_stats", "daily_stats_by_user")
    op.create_table(
        "daily_stats",
        sa.Column("date", sa.Date(), primary_key=True),
        sa.Column("submissions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("points_gained", sa.Float(), nullable=False, server_default="0"),
    )
    bind.execute(sa.text(
        "INSERT INTO daily_stats (date, submissions, accepted, points_gained) "
        "SELECT date, sum(submissions), sum(accepted), sum(points_gained) FROM daily_stats_by_user GROUP BY date"
    ))
    op.drop_table("daily_stats_by_user")
    op.drop_index("ix_submissions_user_id", table_name="submissions")
    op.drop_column("submissions", "user_id")
    op.drop_index("ix_problems_group_id", table_name="problems")
    op.drop_index("ix_problems_visibility", table_name="problems")
    op.drop_index("ix_problems_owner_id", table_name="problems")
    op.drop_column("problems", "group_id")
    op.drop_column("problems", "visibility")
    op.drop_column("problems", "owner_id")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_table("users")

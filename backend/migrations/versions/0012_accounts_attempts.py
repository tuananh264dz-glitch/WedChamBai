"""Email verification and per-user submission attempts."""
from alembic import op
import sqlalchemy as sa

revision = "0012_accounts_attempts"
down_revision = "0011_groups"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("submissions", sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"))
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, user_id, problem_id FROM submissions ORDER BY user_id, problem_id, created_at, id")).all()
    counts = {}
    for row in rows:
        key = (row.user_id, row.problem_id)
        counts[key] = counts.get(key, 0) + 1
        bind.execute(sa.text("UPDATE submissions SET attempt_no=:attempt WHERE id=:id"), {"attempt": counts[key], "id": row.id})
    op.create_index("ix_submissions_user_problem_attempt", "submissions", ["user_id", "problem_id", "attempt_no"], unique=True)
    op.create_table(
        "rating_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contest_name", sa.String(200), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rating_history_user_id", "rating_history", ["user_id"])


def downgrade():
    op.drop_index("ix_rating_history_user_id", table_name="rating_history")
    op.drop_table("rating_history")
    op.drop_index("ix_submissions_user_problem_attempt", table_name="submissions")
    op.drop_column("submissions", "attempt_no")
    op.drop_column("users", "email_verified_at")

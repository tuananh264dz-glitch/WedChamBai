"""Kỳ thi và thời điểm công bố đề."""
from alembic import op
import sqlalchemy as sa

revision = "0019_contests"
down_revision = "0018_discussion_blog"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("contests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slug", sa.String, unique=True, nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("description_md", sa.Text, nullable=False, server_default=""),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freeze_at", sa.DateTime(timezone=True)),
        sa.Column("rule", sa.String, nullable=False),
        sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("group_id", sa.Integer, sa.ForeignKey("groups.id")),
        sa.Column("finalized", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("unfrozen", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("hide_problems", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.CheckConstraint("rule IN ('icpc','ioi')"), sqlite_autoincrement=True)
    for name in ("start_at", "end_at", "group_id"):
        op.create_index("ix_contests_" + name, "contests", [name])
    op.create_table("contest_problems",
        sa.Column("contest_id", sa.Integer, sa.ForeignKey("contests.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("problem_id", sa.Integer, sa.ForeignKey("problems.id"), primary_key=True),
        sa.Column("label", sa.String, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.UniqueConstraint("contest_id", "label"), sa.UniqueConstraint("contest_id", "position"))
    op.create_index("ix_contest_problems_problem_id", "contest_problems", ["problem_id"])
    op.create_table("contest_participants",
        sa.Column("contest_id", sa.Integer, sa.ForeignKey("contests.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_participant_user_contest", "contest_participants", ["user_id", "contest_id"])
    op.execute("ALTER TABLE submissions ADD COLUMN contest_id INTEGER REFERENCES contests(id) ON DELETE SET NULL")
    op.create_index("ix_submissions_contest_id", "submissions", ["contest_id"])
    op.create_index("ix_contest_scores", "submissions", ["contest_id", "user_id", "problem_id", "created_at"])
    op.add_column("problems", sa.Column("available_from", sa.DateTime(timezone=True)))
    op.create_index("ix_problems_available_from", "problems", ["available_from"])


def downgrade():
    op.drop_index("ix_problems_available_from", table_name="problems")
    op.drop_column("problems", "available_from")
    op.drop_index("ix_contest_scores", table_name="submissions")
    op.drop_index("ix_submissions_contest_id", table_name="submissions")
    op.drop_column("submissions", "contest_id")
    op.drop_table("contest_participants")
    op.drop_table("contest_problems")
    op.drop_table("contests")

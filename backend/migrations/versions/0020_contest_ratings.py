"""Lưu thay đổi rating sau kỳ thi."""
from alembic import op
import sqlalchemy as sa

revision = "0020_contest_ratings"
down_revision = "0019_contests"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE rating_history ADD COLUMN contest_id INTEGER REFERENCES contests(id) ON DELETE SET NULL")
    op.add_column("rating_history", sa.Column("rank", sa.Float, nullable=True))
    op.add_column("rating_history", sa.Column("delta", sa.Integer, nullable=True))
    op.create_index("ix_rating_user_created", "rating_history", ["user_id", "created_at"])
    op.create_index("ix_rating_contest_id", "rating_history", ["contest_id"])
    op.create_index("uq_rating_contest_user", "rating_history", ["contest_id", "user_id"], unique=True)


def downgrade():
    for name in ("uq_rating_contest_user", "ix_rating_contest_id", "ix_rating_user_created"):
        op.drop_index(name, table_name="rating_history")
    for name in ("delta", "rank", "contest_id"):
        op.drop_column("rating_history", name)

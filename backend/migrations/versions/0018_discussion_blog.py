"""Bình luận, blog và phiếu bầu."""
from alembic import op
import sqlalchemy as sa

revision = "0018_discussion_blog"
down_revision = "0017_run_requests"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("comments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("target_type", sa.String, nullable=False),
        sa.Column("target_id", sa.Integer, nullable=False),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("parent_id", sa.Integer, sa.ForeignKey("comments.id")),
        sa.Column("body_md", sa.Text, nullable=False),
        sa.Column("is_spoiler", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True)),
        sa.Column("deleted", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.CheckConstraint("target_type IN ('problem','blog')"))
    op.create_index("ix_comments_target_created", "comments", ["target_type", "target_id", "created_at"])
    op.create_index("ix_comments_roots", "comments", ["target_type", "target_id", "parent_id", "id"])
    op.create_index("ix_comments_parent_id", "comments", ["parent_id"])
    op.create_table("blog_posts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("author_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("body_md", sa.Text, nullable=False),
        sa.Column("tags_json", sa.Text, nullable=False, server_default="[]"),
        sa.Column("published", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("score", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sqlite_autoincrement=True)
    op.create_index("ix_blog_published_created", "blog_posts", ["published", "created_at"])
    op.create_index("ix_blog_published_score", "blog_posts", ["published", "score"])
    op.create_index("ix_blog_author_id", "blog_posts", ["author_id", "id"])
    op.create_index("ix_blog_score_id", "blog_posts", ["score", "id"])
    op.create_table("blog_votes",
        sa.Column("post_id", sa.Integer, sa.ForeignKey("blog_posts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("value", sa.Integer, nullable=False),
        sa.CheckConstraint("value IN (-1,1)"))
    # SQLite có thể tái sử dụng ID bài tập đã xóa.
    op.execute("""CREATE TRIGGER delete_problem_comments AFTER DELETE ON problems
        BEGIN DELETE FROM comments WHERE target_type = 'problem' AND target_id = OLD.id; END""")


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS delete_problem_comments")
    op.drop_table("blog_votes")
    op.drop_table("blog_posts")
    op.drop_table("comments")

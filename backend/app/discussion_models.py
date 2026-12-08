from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models import utcnow


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (
        CheckConstraint("target_type IN ('problem','blog')"),
        Index("ix_comments_target_created", "target_type", "target_id", "created_at"),
        Index("ix_comments_roots", "target_type", "target_id", "parent_id", "id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    target_type: Mapped[str]
    target_id: Mapped[int]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("comments.id"), index=True)
    body_md: Mapped[str] = mapped_column(Text)
    is_spoiler: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted: Mapped[bool] = mapped_column(default=False)


class BlogPost(Base):
    __tablename__ = "blog_posts"
    __table_args__ = (
        Index("ix_blog_published_created", "published", "created_at"),
        Index("ix_blog_published_score", "published", "score"),
        Index("ix_blog_author_id", "author_id", "id"),
        Index("ix_blog_score_id", "score", "id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str]
    body_md: Mapped[str] = mapped_column(Text)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    published: Mapped[bool] = mapped_column(default=False)
    score: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BlogVote(Base):
    __tablename__ = "blog_votes"
    __table_args__ = (CheckConstraint("value IN (-1,1)"),)
    post_id: Mapped[int] = mapped_column(ForeignKey("blog_posts.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    value: Mapped[int]

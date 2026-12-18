from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Contest(Base):
    __tablename__ = "contests"
    __table_args__ = (CheckConstraint("rule IN ('icpc','ioi')"), {"sqlite_autoincrement": True})
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    description_md: Mapped[str] = mapped_column(Text, default="")
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    freeze_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rule: Mapped[str]
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    group_id: Mapped[int | None] = mapped_column(ForeignKey("groups.id"), index=True)
    finalized: Mapped[bool] = mapped_column(default=False)
    unfrozen: Mapped[bool] = mapped_column(default=False)
    hide_problems: Mapped[bool] = mapped_column(default=False)


class ContestProblem(Base):
    __tablename__ = "contest_problems"
    __table_args__ = (UniqueConstraint("contest_id", "label"), UniqueConstraint("contest_id", "position"))
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"), primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id"), primary_key=True, index=True)
    label: Mapped[str]
    position: Mapped[int]


class Participant(Base):
    __tablename__ = "contest_participants"
    __table_args__ = (Index("ix_participant_user_contest", "user_id", "contest_id"),)
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class VirtualSession(Base):
    __tablename__ = "virtual_sessions"
    __table_args__ = (UniqueConstraint("contest_id", "user_id", name="uq_virtual_participant"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VirtualEntry(Base):
    __tablename__ = "virtual_entries"
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("virtual_sessions.id", ondelete="CASCADE"), index=True)

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.contest_models import Contest, ContestProblem, Participant


def utcnow():
    return datetime.now(timezone.utc)


class Problem(Base):
    __tablename__ = "problems"
    __table_args__ = (Index("ix_problems_difficulty", "difficulty"), Index("ix_problems_tags_json", "tags_json"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(300), index=True)
    statement_md: Mapped[str] = mapped_column(Text, default="")
    input_format: Mapped[str] = mapped_column(Text, default="")
    output_format: Mapped[str] = mapped_column(Text, default="")
    constraints: Mapped[str] = mapped_column(Text, default="")
    time_limit_ms: Mapped[int] = mapped_column(Integer, default=1000)
    memory_limit_mb: Mapped[int] = mapped_column(Integer, default=256)
    weighted_scoring: Mapped[bool] = mapped_column(default=False, server_default="0")
    total_points: Mapped[float] = mapped_column(default=100)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), default=1, index=True)
    visibility: Mapped[str] = mapped_column(String(20), default="public", index=True)
    group_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    samples_json: Mapped[str] = mapped_column(Text, default="[]")
    difficulty: Mapped[str | None] = mapped_column(String(30), nullable=True)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    testcases: Mapped[list["Testcase"]] = relationship(back_populates="problem", cascade="all, delete-orphan")


class Testcase(Base):
    __tablename__ = "testcases"
    __table_args__ = (UniqueConstraint("problem_id", "idx", name="uq_testcase_problem_idx"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    in_hash: Mapped[str] = mapped_column(String(64), index=True)
    out_hash: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(20), default="import")
    locked: Mapped[bool] = mapped_column(default=False)
    is_sample: Mapped[bool] = mapped_column(default=False)
    weight: Mapped[float] = mapped_column(default=1.0)
    problem: Mapped[Problem] = relationship(back_populates="testcases")


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        Index("ix_contest_scores", "contest_id", "user_id", "problem_id", "created_at"),
        Index("ix_submissions_problem_created", "problem_id", "created_at"),
        Index("ix_submissions_problem_verdict_user", "problem_id", "verdict", "user_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    contest_id: Mapped[int | None] = mapped_column(ForeignKey("contests.id", ondelete="SET NULL"), index=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="RESTRICT"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), default=1, index=True)
    language: Mapped[str] = mapped_column(String(30))
    verdict: Mapped[str] = mapped_column(String(20), default="QUEUED", index=True)
    score: Mapped[float] = mapped_column(default=0)
    progress_phase: Mapped[str] = mapped_column(String(20), default="QUEUED")
    current_test: Mapped[int] = mapped_column(Integer, default=0)
    total_tests: Mapped[int] = mapped_column(Integer, default=0)
    passed_tests: Mapped[int] = mapped_column(Integer, default=0)
    is_first_ac: Mapped[bool] = mapped_column(default=False)
    stats_recorded: Mapped[bool] = mapped_column(default=False)
    stats_verdict: Mapped[str | None] = mapped_column(String(20), nullable=True)
    points_delta: Mapped[float] = mapped_column(default=0)
    time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    memory_kb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, default=1)
    problem: Mapped[Problem] = relationship()
    code: Mapped["SubmissionCode"] = relationship(back_populates="submission", cascade="all, delete-orphan", uselist=False)
    results: Mapped[list["SubmissionResult"]] = relationship(back_populates="submission", cascade="all, delete-orphan")


class SubmissionCode(Base):
    __tablename__ = "submission_code"
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), primary_key=True)
    code_gz: Mapped[bytes] = mapped_column()
    submission: Mapped[Submission] = relationship(back_populates="code")


class SubmissionResult(Base):
    __tablename__ = "submission_results"
    __table_args__ = (UniqueConstraint("submission_id", "test_idx", name="uq_result_submission_test"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), index=True)
    test_idx: Mapped[int] = mapped_column(Integer)
    verdict: Mapped[str] = mapped_column(String(20))
    time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    memory_kb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    log: Mapped[str] = mapped_column(Text, default="")
    sample_input: Mapped[str | None] = mapped_column(Text, nullable=True)
    sample_expected: Mapped[str | None] = mapped_column(Text, nullable=True)
    sample_actual: Mapped[str | None] = mapped_column(Text, nullable=True)
    max_score: Mapped[float | None] = mapped_column(nullable=True)
    sample_truncated: Mapped[bool] = mapped_column(default=False)
    submission: Mapped[Submission] = relationship(back_populates="results")


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int | None] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), unique=True, index=True, nullable=True)
    generation_run_id: Mapped[int | None] = mapped_column(ForeignKey("generation_runs.id", ondelete="CASCADE"), unique=True, index=True, nullable=True)
    job_type: Mapped[str] = mapped_column(String(20), default="submission")
    status: Mapped[str] = mapped_column(String(20), default="QUEUED", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Solution(Base):
    __tablename__ = "solutions"
    __table_args__ = (UniqueConstraint("problem_id", "role", name="uq_solution_problem_role"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    language: Mapped[str] = mapped_column(String(30))
    code_gz: Mapped[bytes] = mapped_column()


class Generator(Base):
    __tablename__ = "generators"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), unique=True, index=True)
    language: Mapped[str] = mapped_column(String(30), default="python3")
    code_gz: Mapped[bytes] = mapped_column()
    params_json: Mapped[str] = mapped_column(Text, default="{}")
    validator_code_gz: Mapped[bytes | None] = mapped_column(nullable=True)


class GenerationRun(Base):
    __tablename__ = "generation_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="QUEUED", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    request_json: Mapped[str] = mapped_column(Text, default="{}")
    tests_json: Mapped[str] = mapped_column(Text, default="[]")
    warning: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class DailyStat(Base):
    __tablename__ = "daily_stats"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_daily_stats_user_date"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    submissions: Mapped[int] = mapped_column(Integer, default=0)
    accepted: Mapped[int] = mapped_column(Integer, default=0)
    points_gained: Mapped[float] = mapped_column(default=0)
    public_submissions: Mapped[int] = mapped_column(Integer, default=0)
    public_accepted: Mapped[int] = mapped_column(Integer, default=0)
    public_points_gained: Mapped[float] = mapped_column(default=0)


class User(Base):
    __tablename__ = "users"
    country: Mapped[str | None] = mapped_column(String(2))
    school: Mapped[str | None] = mapped_column(String(120))
    organization: Mapped[str | None] = mapped_column(String(120))
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(80), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    avatar_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="member")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RatingHistory(Base):
    __tablename__ = "rating_history"
    __table_args__ = (Index("ix_rating_user_created", "user_id", "created_at"),
                      Index("ix_rating_contest_id", "contest_id"),
                      Index("uq_rating_contest_user", "contest_id", "user_id", unique=True))
    contest_id: Mapped[int | None] = mapped_column(ForeignKey("contests.id", ondelete="SET NULL"))
    rank: Mapped[float | None]
    delta: Mapped[int | None]
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    contest_name: Mapped[str] = mapped_column(String(200))
    rating: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GroupMember(Base):
    __tablename__ = "group_members"
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), default="member")


class DailyChallenge(Base):
    __tablename__ = "daily_challenges"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), index=True)

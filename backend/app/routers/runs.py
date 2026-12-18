import gzip
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Index, Text, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base, SessionLocal, get_db
from app.models import Job, User, utcnow
from app.ratelimit import allow
from app.security import require_judge

LIMIT = 64 * 1024


class RunRequest(Base):
    __tablename__ = "run_requests"
    __table_args__ = (Index("ix_runs_user_created", "user_id", "created_at"),
                      {"sqlite_autoincrement": True})

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language: Mapped[str]
    code_gz: Mapped[bytes]
    input_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(default="QUEUED")
    verdict: Mapped[str | None]
    stdout: Mapped[str] = mapped_column(Text, default="")
    stderr: Mapped[str] = mapped_column(Text, default="")
    time_ms: Mapped[int | None]
    memory_kb: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class RunInput(BaseModel):
    language: str
    code: str
    input: str = ""


class RunResult(BaseModel):
    attempt: int
    verdict: Literal["OK", "CE", "RE", "TLE", "MLE"]
    stdout: str = ""
    stderr: str = ""
    time_ms: int = Field(ge=0)
    memory_kb: int = Field(ge=0)


def cleanup(db: Session):
    expired = RunRequest.created_at < utcnow() - timedelta(hours=24)
    db.execute(delete(Job).where(Job.job_type == "run", Job.id.in_(
        select(RunRequest.job_id).where(expired))).execution_options(synchronize_session=False))
    db.execute(delete(RunRequest).where(expired))


@asynccontextmanager
async def lifespan(_app):
    with SessionLocal() as db:
        cleanup(db)
        db.commit()
    yield


def claim_run(db: Session, job: Job):
    run = db.scalar(select(RunRequest).where(RunRequest.job_id == job.id))
    if not run:
        job.status, job.locked_at = "FAILED", None
        db.commit()
        return {"job": None}
    run.status = "RUNNING"
    payload = {"job_type": "run", "job_id": job.id, "attempt": job.attempts,
               "language": run.language, "code": gzip.decompress(run.code_gz).decode(),
               "input": run.input_text}
    db.commit()
    return payload


def fail_run(db: Session, job: Job, retry: bool):
    run = db.scalar(select(RunRequest).where(RunRequest.job_id == job.id))
    if run:
        run.status = "QUEUED" if retry else "DONE"
        if not retry:
            run.verdict, run.stderr = "RE", "Bộ chấm không thể hoàn thành lần chạy thử."


def build_router(current_user, require_admin, can_view, is_admin):
    router = APIRouter(lifespan=lifespan)

    @router.post("/api/run", status_code=202)
    def create_run(data: RunInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
        if data.language not in {"cpp17", "python3", "java", "c", "csharp"}:
            raise HTTPException(422, "Ngôn ngữ không được hỗ trợ.")
        code = data.code.encode()
        if len(code) > LIMIT or len(data.input.encode()) > LIMIT:
            raise HTTPException(413, "Mã nguồn và dữ liệu vào mỗi phần không được vượt quá 64 KB.")
        allow(f"run:{user.id}", 3)
        cleanup(db)
        job = Job(job_type="run", status="QUEUED")
        db.add(job)
        db.flush()
        run = RunRequest(job_id=job.id, user_id=user.id, language=data.language,
                         code_gz=gzip.compress(code), input_text=data.input)
        db.add(run)
        db.commit()
        return {"id": run.id}

    @router.get("/api/run/{run_id}")
    def read_run(run_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        row = db.execute(select(RunRequest.id, RunRequest.status, RunRequest.verdict, RunRequest.stdout,
            RunRequest.stderr, RunRequest.time_ms, RunRequest.memory_kb).where(
            RunRequest.id == run_id, RunRequest.user_id == user.id)).mappings().first()
        if not row:
            raise HTTPException(404, "Không tìm thấy lần chạy thử.")
        return row

    @router.post("/api/internal/jobs/{job_id}/run-result")
    def report(job_id: int, data: RunResult, authorization: str | None = Header(None),
               db: Session = Depends(get_db)):
        require_judge(authorization)
        if db.bind.dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        job = db.get(Job, job_id)
        if not job or job.job_type != "run" or job.status != "RUNNING" or job.attempts != data.attempt:
            raise HTTPException(409, "Lượt chạy thử không còn hiệu lực.")
        run = db.scalar(select(RunRequest).where(RunRequest.job_id == job_id))
        if not run:
            raise HTTPException(404, "Không tìm thấy lần chạy thử.")
        run.status, run.verdict = "DONE", data.verdict
        run.stdout = data.stdout.encode()[:LIMIT].decode(errors="ignore")
        run.stderr = data.stderr.encode()[:LIMIT - len(run.stdout.encode())].decode(errors="ignore")
        run.time_ms, run.memory_kb = data.time_ms, data.memory_kb
        job.status, job.locked_at = "DONE", None
        db.commit()
        return {"status": "DONE"}

    return router

import gzip
import hmac
import base64
import asyncio
import io
import json
import re
import shutil
import stat
import unicodedata
import urllib.error
import urllib.request
import zipfile
import uuid
import warnings
from io import BytesIO
from pathlib import Path
from pathlib import PurePosixPath
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
import pymupdf
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from sqlalchemy import Integer, case, delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database import engine, get_db
from app.discussion_models import BlogPost, Comment
from app.routers import blog, contests, discussion, leaderboard, profile_extra, runs
from app.badges import evaluate as profile_badges
from app.rating import latest_ratings, rating_ranks
from app import contest_scores, judge_live, analysis, learning
from app.contest_models import VirtualSession, VirtualEntry
from fastapi.responses import StreamingResponse
from app.backup import create_backup_archive
from app.models import (DailyStat, GenerationRun, Generator, Group, GroupMember, Job, Problem, Setting, Solution, Submission,
                        SubmissionCode, SubmissionResult, Testcase, User, RatingHistory)
from app.schemas import (JudgeResultInput, LoginRequest, ProblemCreate, ProblemWithTests, ProblemResponse,
                         ProblemUpdate, PdfAiResponse, PdfDraftsInput, PdfTextResponse,
                         BulkImportPreview, BulkImportResult, BulkProblemPreview,
                         SubmissionCreate, TestGenerationInput, TestGenerationResponse,
                         TestcaseCreate, TestcaseUpdate, TestcaseOrder, GenerationSolutionInput,
                         GeneratorInput, GenerationRunInput, ApplyGenerationInput, GenerationJobResult,
                         JobProgressInput, ProfileUpdate, PasswordUpdate, BackgroundUpdate, UserCreate,
                         GroupCreate, GroupUpdate, GroupMemberAdd, JobFailureInput)
from app.security import require_judge, require_user
from app.auth_service import (google_user, is_admin, password_hash,
                              password_matches, set_session, start_email_verification,
                              confirm_email_verification, create_account,
                              limit_registration_ip, check_rate_limit, record_rate_limit,
                              clear_rate_limit, consume_rate_limit)
from app.schemas import AccountRegistrationRequest, GoogleLogin, EmailVerificationCode
from app.storage import get_object, put_object

MAX_TESTCASE_BYTES = 20 * 1024 * 1024


def ensure_testcase_limit(current_count: int, additions: int) -> None:
    if current_count + additions > settings.max_testcases_per_problem:
        raise HTTPException(
            status_code=422,
            detail=f"Bài tối đa {settings.max_testcases_per_problem} testcase.",
        )
TESTCASE_PREVIEW_BYTES = 100 * 1024
MAX_PROFILE_IMAGE_BYTES = 2 * 1024 * 1024
MAX_QUEUED_SUBMISSIONS_PER_USER = 5
MAX_FAILED_LOGINS_PER_IP = 30
MAX_FAILED_LOGINS_PER_ACCOUNT = 10
MAX_JOB_ATTEMPTS = 3

settings = get_settings()
app = FastAPI(title="Online Judge API", version="0.1.0")
PROFILE_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


def setting_value(db: Session, key: str, default: str = "") -> str:
    item = db.get(Setting, key)
    return item.value if item else default


def write_setting(db: Session, key: str, value: str):
    item = db.get(Setting, key)
    if item is None:
        db.add(Setting(key=key, value=value))
    else:
        item.value = value


def get_current_user(db: Session, username: str) -> User:
    user = db.scalar(select(User).where(User.username == username))
    if not user:
        raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại.")
    return user


def current_user(request: Request, db: Session = Depends(get_db),
                 token: tuple[str, int] = Depends(require_user)) -> User:
    username, token_version = token
    user = get_current_user(db, username)
    if user.token_version != token_version:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã bị thu hồi. Hãy đăng nhập lại.")
    if user.must_change_password and request.url.path not in {"/api/auth/me", "/api/auth/logout", "/api/settings/password"}:
        raise HTTPException(status_code=403, detail="Bạn phải đổi mật khẩu tạm trước khi tiếp tục.")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if not is_admin(user):
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên đã xác thực email mới được phép thực hiện thao tác này.")
    return user


def can_view(user: User, problem: Problem, db: Session) -> bool:
    if is_admin(user) or problem.owner_id == user.id:
        return True
    if problem.available_from and contests.utc(problem.available_from) > datetime.now(timezone.utc):
        return False
    if problem.visibility == "public":
        return True
    if problem.visibility == "private":
        return False
    if problem.visibility == "group":
        if problem.group_id is None:
            return False
        return db.scalar(select(GroupMember.group_id).where(
            GroupMember.group_id == problem.group_id, GroupMember.user_id == user.id).limit(1)) is not None
    return False


def problem_visibility_filter(user: User):
    return profile_extra.visible(user, is_admin(user))


def can_submit(user: User, problem: Problem, db: Session) -> bool:
    return can_view(user, problem, db)


def image_storage_dir(kind: str) -> Path:
    if kind not in {"avatars", "backgrounds"}:
        raise ValueError("Thư mục ảnh không hợp lệ")
    path = settings.storage_dir / kind
    path.mkdir(parents=True, exist_ok=True)
    return path


def _convert_image(content: bytes, max_width: int, quality: int) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as source:
                source.load()
                image = ImageOps.exif_transpose(source)
                if image.width < 1 or image.height < 1:
                    raise ValueError("Ảnh không có kích thước hợp lệ")
                image.thumbnail((max_width, max_width), Image.Resampling.LANCZOS)
                has_alpha = "A" in image.getbands()
                image = image.convert("RGBA" if has_alpha else "RGB")
                result = BytesIO()
                image.save(result, format="WEBP", quality=quality, method=6)
                return result.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as exc:
        raise HTTPException(status_code=415, detail="Không đọc được ảnh. Hãy chọn file ảnh PNG, JPEG, WebP hoặc định dạng raster hợp lệ.") from exc


async def normalized_webp(file: UploadFile, *, max_width: int, quality: int) -> bytes:
    content = await file.read(MAX_PROFILE_IMAGE_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="File ảnh đang trống.")
    if len(content) > MAX_PROFILE_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Ảnh tải lên tối đa 2 MB.")
    return await run_in_threadpool(_convert_image, content, max_width, quality)


def save_image_asset(kind: str, content: bytes) -> str:
    name = f"{uuid.uuid4().hex}.webp"
    (image_storage_dir(kind) / name).write_bytes(content)
    return name


def remove_image_asset(kind: str, name: str | None):
    if name and re.fullmatch(r"[0-9a-f]{32}\.webp", name):
        (image_storage_dir(kind) / name).unlink(missing_ok=True)


def local_submission_date(value: datetime) -> date:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(PROFILE_TZ).date()


def record_daily_submission(db: Session, submission: Submission, verdict: str, score: float):
    day = local_submission_date(submission.created_at)
    summary = db.get(DailyStat, (submission.user_id, day))
    if summary is None:
        summary = DailyStat(user_id=submission.user_id, date=day, submissions=0, accepted=0,
                            points_gained=0, public_submissions=0, public_accepted=0, public_points_gained=0)
        db.add(summary)
        db.flush()

    old_verdict = submission.stats_verdict if submission.stats_recorded else None
    if not submission.stats_recorded:
        summary.submissions += 1
        if submission.problem.visibility == "public":
            summary.public_submissions += 1
    if old_verdict == "AC":
        summary.accepted = max(0, summary.accepted - 1)
        if submission.problem.visibility == "public":
            summary.public_accepted = max(0, summary.public_accepted - 1)
    if verdict == "AC":
        summary.accepted += 1
        if submission.problem.visibility == "public":
            summary.public_accepted += 1

    submission.stats_recorded = True
    submission.stats_verdict = verdict


def refresh_problem_point_gains(db: Session, problem_id: int, user_id: int):
    rows = db.scalars(select(Submission).where(
        Submission.problem_id == problem_id, Submission.user_id == user_id, Submission.stats_recorded.is_(True)
    ).order_by(Submission.created_at, Submission.id)).all()
    old_totals: dict[tuple[int, date], float] = {}
    new_totals: dict[tuple[int, date], float] = {}
    old_public_totals: dict[tuple[int, date], float] = {}
    new_public_totals: dict[tuple[int, date], float] = {}
    best_by_user: dict[int, float] = {}
    for submission in rows:
        day = local_submission_date(submission.created_at)
        key = (submission.user_id, day)
        old_totals[key] = old_totals.get(key, 0.0) + submission.points_delta
        if submission.problem.visibility == "public":
            old_public_totals[key] = old_public_totals.get(key, 0.0) + submission.points_delta
        best = best_by_user.get(submission.user_id, 0.0)
        delta = max(0.0, submission.score - best) if submission.stats_verdict == "AC" else 0.0
        if submission.stats_verdict == "AC":
            best_by_user[submission.user_id] = max(best, submission.score)
        submission.points_delta = delta
        new_totals[key] = new_totals.get(key, 0.0) + delta
        if submission.problem.visibility == "public":
            new_public_totals[key] = new_public_totals.get(key, 0.0) + delta
    for key in old_totals.keys() | new_totals.keys():
        summary = db.get(DailyStat, key)
        if summary:
            summary.points_gained = max(0.0, summary.points_gained - old_totals.get(key, 0.0)
                                       + new_totals.get(key, 0.0))
            summary.public_points_gained = max(0.0, summary.public_points_gained
                - old_public_totals.get(key, 0.0) + new_public_totals.get(key, 0.0))


def profile_payload(user: User, db: Session, include_private: bool = True, viewer: User | None = None) -> dict:
    visible_condition = problem_visibility_filter(user) if include_private else Problem.visibility == "public"
    visible_problem_ids = select(Problem.id).where(visible_condition)
    total_submissions, accepted = db.execute(select(
        func.count(Submission.id), func.count(Submission.id).filter(Submission.verdict == "AC")
    ).where(Submission.user_id == user.id, Submission.problem_id.in_(visible_problem_ids))).one()
    best = select(Submission.user_id, Submission.problem_id, func.max(Submission.score).label("score")).where(
        Submission.verdict == "AC", Submission.problem_id.in_(visible_problem_ids)
    ).group_by(Submission.user_id, Submission.problem_id).subquery()
    solved, own_points = db.execute(select(func.count(), func.coalesce(func.sum(best.c.score), 0))
        .where(best.c.user_id == user.id)).one()
    activity_count = DailyStat.submissions if include_private else DailyStat.public_submissions
    active_dates = db.scalars(select(DailyStat.date).where(DailyStat.user_id == user.id,
        activity_count > 0).order_by(DailyStat.date)).all()
    active_set = set(active_dates)
    today = datetime.now(PROFILE_TZ).date()
    if today in active_set:
        cursor = today
    elif today - timedelta(days=1) in active_set:
        cursor = today - timedelta(days=1)
    else:
        cursor = None
    current_streak = 0
    while cursor and cursor in active_set:
        current_streak += 1
        cursor -= timedelta(days=1)
    longest_streak = streak = 0
    previous = None
    for day in active_dates:
        streak = streak + 1 if previous and day == previous + timedelta(days=1) else 1
        longest_streak = max(longest_streak, streak)
        previous = day

    extra = profile_extra.extras(db, user, viewer or user)
    avatar_name = user.avatar_name
    avatar_url = f"/api/assets/avatars/{avatar_name}" if avatar_name else None
    ratings = profile_extra.history(db, user.id)
    badges = profile_badges(solved=solved, streak=longest_streak, submissions=total_submissions,
        contests=len(ratings), rating=max((row.rating for row in ratings), default=0),
        blogs=extra["blogs_count"], followers=extra["followers_count"])
    rating = ratings[-1].rating if ratings else None
    ranks = rating_ranks()
    rating_rank = db.scalar(select(ranks.c.rank).where(ranks.c.user_id == user.id)) if rating is not None else None
    rank = 0
    if solved:
        higher = select(best.c.user_id).group_by(best.c.user_id).having(func.sum(best.c.score) > own_points)
        rank = 1 + db.scalar(select(func.count()).select_from(higher.subquery()))
    return {"display_name": user.display_name or user.username,
            "username": user.username,
            "email": (user.email or None) if include_private else None,
            **extra, "bio": user.bio, "avatar_url": avatar_url,
            "solved_problems": solved,
            "total_points": round(float(own_points), 2),
            "total_submissions": total_submissions,
            "acceptance_rate": round(accepted * 100 / total_submissions, 1) if total_submissions else 0,
            "activity_days": len(active_dates), "current_streak": current_streak,
            "longest_streak": longest_streak, "badges": badges,
            "rank": rank, "contests": len(ratings), "rating": rating, "rating_rank": rating_rank,
            "min_rating": min((row.rating for row in ratings), default=None),
            "max_rating": max((row.rating for row in ratings), default=None),
            "rating_history": [{"contest_name": row.contest_name, "rating": row.rating,
                                "contest_id": row.contest_id, "rank": row.rank,
                                "delta": row.delta if row.delta is not None else
                                    (row.rating - ratings[i-1].rating if i else None),
                                "created_at": row.created_at} for i, row in enumerate(ratings)],
            "total_last_year": sum(row.submissions if include_private else row.public_submissions
                for row in db.scalars(select(DailyStat).where(DailyStat.user_id == user.id,
                    DailyStat.date >= datetime.now(PROFILE_TZ).date() - timedelta(days=364))).all())}


@app.get("/api/profile")
def read_profile(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return profile_payload(user, db)


@app.get("/api/leaderboard/members")
def read_leaderboard(db: Session = Depends(get_db), _viewer: User = Depends(current_user),
                     page: int | None = None, sort: str = "points", q: str = ""):
    totals = leaderboard.points_totals()
    ratings = latest_ratings()
    points = func.coalesce(totals.c.value, 0)
    contributions = (select(BlogPost.author_id, func.sum(BlogPost.score).label("score"))
        .where(BlogPost.published.is_(True)).group_by(BlogPost.author_id).subquery())
    rating = func.coalesce(ratings.c.rating, 1200)
    contribution = func.coalesce(contributions.c.score, 0)
    metric = {"rating": rating, "points": points, "contribution": contribution}.get(sort)
    if metric is None or (page is not None and page < 1):
        raise HTTPException(422, "Trang hoặc cách xếp hạng không hợp lệ.")
    ranked = (select(User.username, User.display_name, User.role, rating.label("rating"), totals.c.solved,
        contribution.label("contribution"), points.label("points"), func.rank().over(order_by=metric.desc()).label("rank"))
        .outerjoin(totals, totals.c.user_id == User.id).outerjoin(ratings, ratings.c.user_id == User.id)
        .outerjoin(contributions, contributions.c.author_id == User.id).subquery())
    query = select(ranked).order_by(ranked.c.rank, ranked.c.username.collate("NOCASE"))
    count = select(func.count(User.id))
    if q.strip():
        matches = or_(User.username.icontains(q.strip(), autoescape=True),
                      User.display_name.icontains(q.strip(), autoescape=True))
        count = count.where(matches)
        query = query.where(ranked.c.username.in_(select(User.username).where(matches)))
    if page is not None:
        total = db.scalar(count)
        query = query.offset((page - 1) * 20).limit(20)
    items = [{"rank": row.rank, "username": row.username, "display_name": row.display_name or row.username,
              "is_owner": row.role == "owner", "rating": row.rating,
              "points": row.points, "contribution": row.contribution, "solved": row.solved or 0} for row in db.execute(query)]
    return items if page is None else {"items": items, "total": total}


@app.get("/api/users/{username}/profile")
def read_public_profile(username: str, db: Session = Depends(get_db), _viewer: User = Depends(current_user)):
    user = db.scalar(select(User).where(User.username == username))
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    return profile_payload(user, db, include_private=user.id == _viewer.id, viewer=_viewer)


@app.get("/api/settings")
def read_settings(db: Session = Depends(get_db), _user=Depends(current_user)):
    background_name = setting_value(db, "background_asset")
    return {"background_preset": setting_value(db, "background_preset", "bamboo-gradient"),
            "background_url": (f"/api/assets/backgrounds/{background_name}"
                               if background_name else None)}


@app.patch("/api/settings/profile")
def update_profile(data: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    display_name = data.display_name.strip()
    email = data.email.strip()
    if not display_name:
        raise HTTPException(status_code=422, detail="Tên hiển thị không được để trống.")
    if email and ("@" not in email or len(email) > 254):
        raise HTTPException(status_code=422, detail="Email chưa đúng định dạng.")
    profile_extra.update_fields(user, data)
    user.display_name, user.bio = display_name, data.bio.strip()
    if email.lower() != (user.email or "").lower():
        if email:
            if db.bind.dialect.name == "sqlite":
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            conflict = db.scalar(select(User.id).where(func.lower(User.email) == email.lower(), User.id != user.id))
            if conflict:
                raise HTTPException(status_code=409, detail="Email này đã được liên kết với tài khoản khác.")
        user.email = email
        user.email_verified_at = None
    db.commit()
    return {**profile_extra.fields(user), "display_name": display_name, "email": email or None, "bio": data.bio.strip()}


@app.patch("/api/settings/password")
def update_password(data: PasswordUpdate, response: Response, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    valid = (password_matches(data.current_password, user.password_hash) if user.password_hash else
             (user.role == "owner" and hmac.compare_digest(data.current_password.encode(), settings.admin_password.encode())))
    if not valid:
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không chính xác.")
    if data.current_password == data.new_password:
        raise HTTPException(status_code=422, detail="Mật khẩu mới phải khác mật khẩu hiện tại.")
    user.password_hash = password_hash(data.new_password)
    user.must_change_password = False
    user.token_version += 1
    if user.role == "owner":
        write_setting(db, "owner_password_hash", user.password_hash)
    db.commit()
    set_session(response, user)
    return {"message": "Đã đổi mật khẩu."}


@app.post("/api/settings/profile/avatar")
async def update_profile_avatar(file: UploadFile = File(...), db: Session = Depends(get_db),
                                user: User = Depends(current_user)):
    content = await normalized_webp(file, max_width=256, quality=84)
    new_name = save_image_asset("avatars", content)
    old_name = user.avatar_name
    user.avatar_name = new_name
    if user.role == "owner":
        write_setting(db, "profile_avatar", new_name)
    try:
        db.commit()
    except Exception:
        db.rollback()
        remove_image_asset("avatars", new_name)
        raise
    remove_image_asset("avatars", old_name)
    return {"avatar_url": f"/api/assets/avatars/{new_name}", "size_bytes": len(content)}


@app.patch("/api/settings/background")
def update_background(data: BackgroundUpdate, db: Session = Depends(get_db),
                      _owner=Depends(require_admin)):
    if data.preset == "custom" and not setting_value(db, "background_asset"):
        raise HTTPException(status_code=422, detail="Tải ảnh nền của bạn lên trước khi chọn nền tùy chỉnh.")
    write_setting(db, "background_preset", data.preset)
    db.commit()
    asset = setting_value(db, "background_asset")
    return {"background_preset": data.preset,
            "background_url": f"/api/assets/backgrounds/{asset}" if asset else None}


@app.post("/api/settings/background-image")
async def upload_background_image(file: UploadFile = File(...), db: Session = Depends(get_db),
                                  _owner=Depends(require_admin)):
    content = await normalized_webp(file, max_width=1920, quality=82)
    new_name = save_image_asset("backgrounds", content)
    old_name = setting_value(db, "background_asset")
    write_setting(db, "background_asset", new_name)
    write_setting(db, "background_preset", "custom")
    try:
        db.commit()
    except Exception:
        db.rollback()
        remove_image_asset("backgrounds", new_name)
        raise
    remove_image_asset("backgrounds", old_name)
    return {"background_preset": "custom", "background_url": f"/api/assets/backgrounds/{new_name}",
            "size_bytes": len(content)}


@app.get("/api/assets/{kind}/{name}")
def read_image_asset(kind: str, name: str):
    if kind not in {"avatars", "backgrounds"} or not re.fullmatch(r"[0-9a-f]{32}\.webp", name):
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh.")
    path = image_storage_dir(kind) / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh.")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/api/stats/activity")
def read_activity(from_date: date | None = Query(default=None, alias="from"),
                  to_date: date | None = Query(default=None, alias="to"),
                  db: Session = Depends(get_db), user: User = Depends(current_user)):
    end = to_date or datetime.now(PROFILE_TZ).date()
    start = from_date or (end - timedelta(days=364))
    if start > end:
        raise HTTPException(status_code=422, detail="Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
    if (end - start).days > 372:
        raise HTTPException(status_code=422, detail="Khoảng ngày tối đa 373 ngày.")
    rows = db.scalars(select(DailyStat).where(DailyStat.user_id == user.id,
                      DailyStat.date >= start, DailyStat.date <= end)
                      .order_by(DailyStat.date)).all()
    return [{"date": row.date.isoformat(), "submissions": row.submissions,
             "accepted": row.accepted, "points_gained": round(row.points_gained, 2)} for row in rows]


@app.get("/api/users/{username}/activity")
def read_user_activity(username: str, from_date: date | None = Query(default=None, alias="from"),
                       to_date: date | None = Query(default=None, alias="to"),
                       db: Session = Depends(get_db), _viewer: User = Depends(current_user)):
    profile_user = db.scalar(select(User).where(User.username == username))
    if not profile_user:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    end = to_date or datetime.now(PROFILE_TZ).date()
    start = from_date or (end - timedelta(days=364))
    if start > end or (end - start).days > 372:
        raise HTTPException(status_code=422, detail="Khoảng ngày không hợp lệ; tối đa 373 ngày.")
    if profile_user.id == _viewer.id:
        rows = db.scalars(select(DailyStat).where(DailyStat.user_id == profile_user.id,
            DailyStat.date >= start, DailyStat.date <= end).order_by(DailyStat.date)).all()
        return [{"date": row.date.isoformat(), "submissions": row.submissions,
                 "accepted": row.accepted, "points_gained": round(row.points_gained, 2)} for row in rows]
    rows = db.scalars(select(DailyStat).where(DailyStat.user_id == profile_user.id,
        DailyStat.date >= start, DailyStat.date <= end).order_by(DailyStat.date)).all()
    return [{"date": row.date.isoformat(), "submissions": row.public_submissions,
             "accepted": row.public_accepted, "points_gained": round(row.public_points_gained, 2)}
            for row in rows if row.public_submissions]


@app.get("/api/users/{username}/points-history")
def read_user_points_history(username: str, from_date: date | None = Query(default=None, alias="from"),
                             to_date: date | None = Query(default=None, alias="to"),
                             db: Session = Depends(get_db), viewer: User = Depends(current_user)):
    target = db.scalar(select(User).where(User.username == username))
    if not target:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    end = to_date or datetime.now(PROFILE_TZ).date()
    start = from_date or (end - timedelta(days=364))
    if start > end or (end - start).days > 372:
        raise HTTPException(status_code=422, detail="Khoảng ngày không hợp lệ; tối đa 373 ngày.")
    own_data = target.id == viewer.id
    points_column = DailyStat.points_gained if own_data else DailyStat.public_points_gained
    total_before = db.scalar(select(func.sum(points_column)).where(
        DailyStat.user_id == target.id, DailyStat.date < start)) or 0
    rows = db.scalars(select(DailyStat).where(DailyStat.user_id == target.id,
        DailyStat.date >= start, DailyStat.date <= end).order_by(DailyStat.date)).all()
    by_date = {row.date: (row.points_gained if own_data else row.public_points_gained) for row in rows}
    result, points, cursor = [], float(total_before), start
    while cursor <= end:
        points += float(by_date.get(cursor, 0) or 0)
        result.append({"date": cursor.isoformat(), "total_points": round(points, 2)})
        cursor += timedelta(days=1)
    return result


@app.get("/api/stats/points-history")
def read_points_history(from_date: date | None = Query(default=None, alias="from"),
                        to_date: date | None = Query(default=None, alias="to"),
                        db: Session = Depends(get_db), user: User = Depends(current_user)):
    end = to_date or datetime.now(PROFILE_TZ).date()
    start = from_date or (end - timedelta(days=364))
    if start > end:
        raise HTTPException(status_code=422, detail="Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
    if (end - start).days > 372:
        raise HTTPException(status_code=422, detail="Khoảng ngày tối đa 373 ngày.")
    total_before = db.scalar(select(func.sum(DailyStat.points_gained)).where(
        DailyStat.user_id == user.id, DailyStat.date < start)) or 0
    rows = db.scalars(select(DailyStat).where(DailyStat.user_id == user.id,
                      DailyStat.date >= start, DailyStat.date <= end)
                      .order_by(DailyStat.date)).all()
    by_date = {row.date: row.points_gained for row in rows}
    points = float(total_before)
    result = []
    cursor = start
    while cursor <= end:
        points += float(by_date.get(cursor, 0) or 0)
        result.append({"date": cursor.isoformat(), "total_points": round(points, 2)})
        cursor += timedelta(days=1)
    return result


@app.get("/api/admin/backup")
def download_backup(_owner=Depends(require_admin)):
    try:
        work_dir, archive_path, _manifest = create_backup_archive(engine, settings.storage_dir)
    except ValueError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    filename = f"online-judge-backup-{datetime.now(timezone.utc):%Y%m%d-%H%M%S-utc}.zip"
    return FileResponse(
        archive_path, filename=filename, media_type="application/zip",
        background=BackgroundTask(shutil.rmtree, work_dir, ignore_errors=True),
    )


@app.post("/api/auth/login")
def login(data: LoginRequest, response: Response, request: Request, db: Session = Depends(get_db)):
    identifier = (data.identifier or data.username or "").strip().lower()
    client_ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
    ip_key, account_key = f"login:ip:{client_ip}", f"login:account:{identifier}"
    check_rate_limit(ip_key, MAX_FAILED_LOGINS_PER_IP, 60, "Quá nhiều lần đăng nhập sai. Hãy thử lại sau một phút.")
    check_rate_limit(account_key, MAX_FAILED_LOGINS_PER_ACCOUNT, 60,
                     "Tài khoản đăng nhập sai quá nhiều lần. Hãy thử lại sau một phút.")
    user = db.scalar(select(User).where(func.lower(User.username) == identifier))
    if not user and "@" in identifier:
        user = db.scalar(select(User).where(func.lower(User.email) == identifier))
    if not user:
        record_rate_limit(ip_key, MAX_FAILED_LOGINS_PER_IP, 60,
                          "Quá nhiều lần đăng nhập sai. Hãy thử lại sau một phút.")
        record_rate_limit(account_key, MAX_FAILED_LOGINS_PER_ACCOUNT, 60,
                          "Tài khoản đăng nhập sai quá nhiều lần. Hãy thử lại sau một phút.")
        raise HTTPException(status_code=401, detail="Tên đăng nhập hoặc mật khẩu không chính xác.")
    stored_hash = user.password_hash
    valid = password_matches(data.password, stored_hash) if stored_hash else (
        user.username == "owner" and bool(settings.admin_password) and hmac.compare_digest(data.password.encode(), settings.admin_password.encode()))
    if not valid:
        record_rate_limit(ip_key, MAX_FAILED_LOGINS_PER_IP, 60,
                          "Quá nhiều lần đăng nhập sai. Hãy thử lại sau một phút.")
        record_rate_limit(account_key, MAX_FAILED_LOGINS_PER_ACCOUNT, 60,
                          "Tài khoản đăng nhập sai quá nhiều lần. Hãy thử lại sau một phút.")
        raise HTTPException(status_code=401, detail="Tên đăng nhập hoặc mật khẩu không chính xác.")
    clear_rate_limit(account_key)
    set_session(response, user)
    return {"username": user.username, "display_name": user.display_name or user.username,
            "must_change_password": user.must_change_password}


@app.get("/api/auth/me")
def auth_me(user: User = Depends(current_user)):
    return {"id": user.id, "username": user.username, "display_name": user.display_name or user.username,
            "email": user.email if user.email_verified_at else None,
            "avatar_url": f"/api/assets/avatars/{user.avatar_name}" if user.avatar_name else None,
            "must_change_password": user.must_change_password,
            "is_admin": is_admin(user)}


@app.post("/api/presence", status_code=204)
def presence(db: Session = Depends(get_db), user: User = Depends(current_user)):
    profile_extra.touch(db, user)


@app.get("/api/admin/presence")
def admin_presence(response: Response, db: Session = Depends(get_db), _admin=Depends(require_admin)):
    response.headers["Cache-Control"] = "private, no-store"
    return profile_extra.presence_snapshot(db)


@app.post("/api/auth/logout", status_code=204)
def auth_logout(response: Response, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user.token_version += 1
    user.last_active_at = datetime.now(timezone.utc)
    db.commit()
    response.delete_cookie("pandacode_session", path="/", httponly=True, samesite="lax")


@app.post("/api/auth/register", status_code=201)
def register(data: AccountRegistrationRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
    limit_registration_ip(client_ip)
    create_account(data.full_name, data.email, data.username, data.password, db)
    return {"message": "Tạo tài khoản thành công. Hãy đăng nhập bằng mật khẩu bạn vừa đặt."}


@app.post("/api/auth/verify-email")
def request_email_verification(request: Request, user: User = Depends(current_user)):
    if not user.email:
        raise HTTPException(status_code=422, detail="Hãy thêm email trong hồ sơ trước.")
    if user.email_verified_at:
        return {"message": "Email đã được xác thực."}
    client_ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
    consume_rate_limit(f"otp:send:ip:{client_ip}", 20, 3600,
                       "Yêu cầu gửi OTP từ địa chỉ này quá nhiều. Hãy thử lại sau một giờ.")
    delivered = start_email_verification(user.email, user)
    return {"message": "Mã xác nhận đã được gửi. Mã có hiệu lực trong 5 phút.",
            "delivery": "email" if delivered else "development"}


@app.post("/api/auth/verify-email/confirm")
def verify_existing_email(data: EmailVerificationCode, response: Response, request: Request,
                          db: Session = Depends(get_db), user: User = Depends(current_user)):
    client_ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
    consume_rate_limit(f"otp:confirm:ip:{client_ip}", 50, 3600,
                       "Yêu cầu xác nhận OTP từ địa chỉ này quá nhiều. Hãy thử lại sau một giờ.")
    verified_user = confirm_email_verification(data.email, data.code, user, db)
    set_session(response, verified_user)
    return {"email": verified_user.email, "is_admin": is_admin(verified_user)}


@app.post("/api/auth/google")
def login_google(data: GoogleLogin, response: Response, db: Session = Depends(get_db)):
    user = google_user(data.credential, db)
    set_session(response, user)
    return {"id": user.id, "username": user.username, "display_name": user.display_name}


@app.post("/api/admin/users", status_code=201)
def create_user(data: UserCreate, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    user = User(username=data.username.lower(), display_name=data.display_name.strip(),
                password_hash=password_hash(data.password), role="member")
    if not user.display_name:
        raise HTTPException(status_code=422, detail="Tên hiển thị không được để trống.")
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Tên đăng nhập đã tồn tại.") from exc
    db.refresh(user)
    return {"id": user.id, "username": user.username, "display_name": user.display_name}


def group_payload(group: Group, user: User, db: Session) -> dict:
    membership = db.get(GroupMember, (group.id, user.id))
    return {"id": group.id, "name": group.name, "owner_id": group.owner_id,
            "owner_username": (db.get(User, group.owner_id).username if db.get(User, group.owner_id) else "unknown"),
            "role": membership.role if membership else None,
            "member_count": db.scalar(select(func.count(GroupMember.user_id)).where(GroupMember.group_id == group.id)) or 0}


@app.get("/api/groups")
def list_groups(db: Session = Depends(get_db), user: User = Depends(current_user)):
    counts = select(GroupMember.group_id, func.count().label("n")).group_by(GroupMember.group_id).subquery()
    query = (select(Group, User.username, GroupMember.role, counts.c.n)
        .join(User, User.id == Group.owner_id)
        .outerjoin(GroupMember, (GroupMember.group_id == Group.id) & (GroupMember.user_id == user.id))
        .outerjoin(counts, counts.c.group_id == Group.id).order_by(Group.name.collate("NOCASE"), Group.id))
    if not is_admin(user):
        query = query.where(GroupMember.user_id == user.id)
    return [{"id": g.id, "name": g.name, "owner_id": g.owner_id, "owner_username": name,
             "role": role, "member_count": n or 0} for g, name, role, n in db.execute(query)]


@app.post("/api/groups", status_code=201)
def create_group(data: GroupCreate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên nhóm không được để trống.")
    group = Group(name=name, owner_id=user.id)
    db.add(group)
    db.flush()
    db.add(GroupMember(group_id=group.id, user_id=user.id, role="owner"))
    db.commit()
    db.refresh(group)
    return group_payload(group, user, db)


def get_visible_group(group_id: int, user: User, db: Session) -> Group:
    group = db.get(Group, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm.")
    if not is_admin(user) and db.get(GroupMember, (group.id, user.id)) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm.")
    return group


@app.get("/api/groups/{group_id}")
def read_group(group_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    group = get_visible_group(group_id, user, db)
    payload = group_payload(group, user, db)
    payload["members"] = [dict(row._mapping) for row in db.execute(
        select(User.username, User.display_name, GroupMember.role).join(GroupMember, GroupMember.user_id == User.id)
        .where(GroupMember.group_id == group.id).order_by(GroupMember.role.desc(), GroupMember.user_id))]
    payload["problems"] = [{"slug": problem.slug, "title": problem.title,
                            "visibility": problem.visibility}
                           for problem in db.scalars(select(Problem).where(
                               Problem.group_id == group.id, problem_visibility_filter(user)).order_by(Problem.id)).all()]
    return payload


def require_group_owner(group: Group, user: User):
    if group.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm.")


@app.patch("/api/groups/{group_id}")
def rename_group(group_id: int, data: GroupUpdate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    group = get_visible_group(group_id, user, db)
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên nhóm không được để trống.")
    group.name = name
    db.commit()
    return group_payload(group, user, db)


@app.delete("/api/groups/{group_id}", status_code=204)
def delete_group(group_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    group = get_visible_group(group_id, user, db)
    db.query(Problem).filter(Problem.group_id == group.id).update(
        {Problem.visibility: "private", Problem.group_id: None}, synchronize_session=False)
    if db.scalar(select(contests.Contest.id).where(contests.Contest.group_id == group.id).limit(1)):
        raise HTTPException(409, "Nhóm đang được sử dụng trong kỳ thi.")
    db.delete(group)
    db.commit()


@app.post("/api/groups/{group_id}/members", status_code=201)
def add_group_member(group_id: int, data: GroupMemberAdd,
                     db: Session = Depends(get_db), user: User = Depends(require_admin)):
    group = get_visible_group(group_id, user, db)
    member = db.scalar(select(User).where(User.username == data.username.lower()))
    if not member:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    if db.get(GroupMember, (group.id, member.id)):
        raise HTTPException(status_code=409, detail="Tài khoản đã ở trong nhóm.")
    link = GroupMember(group_id=group.id, user_id=member.id, role="member")
    db.add(link)
    db.commit()
    return {"username": member.username, "display_name": member.display_name, "role": link.role}


@app.delete("/api/groups/{group_id}/members/{username}", status_code=204)
def remove_group_member(group_id: int, username: str,
                        db: Session = Depends(get_db), user: User = Depends(require_admin)):
    group = get_visible_group(group_id, user, db)
    member = db.scalar(select(User).where(User.username == username.lower()))
    link = db.get(GroupMember, (group.id, member.id)) if member else None
    if not link:
        raise HTTPException(status_code=404, detail="Không tìm thấy thành viên.")
    if link.role == "owner":
        raise HTTPException(status_code=409, detail="Không thể xóa chủ nhóm; hãy xóa nhóm nếu không dùng nữa.")
    db.delete(link)
    db.commit()


@app.post("/api/groups/{group_id}/leave", status_code=204)
def leave_group(group_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    group = get_visible_group(group_id, user, db)
    link = db.get(GroupMember, (group.id, user.id))
    if not link:
        raise HTTPException(status_code=404, detail="Không tìm thấy thành viên.")
    if link.role == "owner":
        raise HTTPException(status_code=409, detail="Chủ nhóm không thể rời nhóm; hãy xóa nhóm.")
    db.delete(link)
    db.commit()


def pdf_prompt(extracted_text: str) -> str:
    return f'''Bạn hãy trích xuất một hoặc nhiều đề bài lập trình từ tài liệu dưới đây.
Chỉ trả về JSON hợp lệ, không markdown, theo dạng {{"problems":[{{...}}]}}.
Mỗi đề có đúng các trường: title, slug, statement_md, input_format, output_format,
constraints, time_limit_ms, memory_limit_mb, samples, difficulty, tags.
slug dùng chữ thường ASCII, số và dấu gạch nối. time_limit_ms và memory_limit_mb là số nguyên.
samples là mảng {{"input":"...","output":"...","explanation":"..."}}.
Chỉ chép ví dụ có trong tài liệu; không tự bịa ví dụ hay thông tin còn thiếu. Dùng chuỗi rỗng,
1000 ms, 256 MB, [] và null cho các mục không nêu. statement_md giữ nguyên nội dung đề,
có thể dùng Markdown và LaTeX. Tách từng bài thành một phần tử riêng.

TÀI LIỆU:
<document>
{extracted_text}
</document>'''


def parse_json_response(raw: str):
    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, flags=re.IGNORECASE | re.DOTALL)
    candidate = fenced.group(1).strip() if fenced else raw.strip()
    decoder = json.JSONDecoder()
    starts = [index for index in (candidate.find("{"), candidate.find("[")) if index >= 0]
    if not starts:
        raise ValueError("Claude không trả về JSON")
    value, _ = decoder.raw_decode(candidate[min(starts):])
    return value


def slug_from_title(title: str) -> str:
    title = title.replace("đ", "d").replace("Đ", "D")
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title).strip("-")
    return slug[:110].rstrip("-") or "problem"


def validate_pdf_drafts(drafts: list[dict]) -> list[ProblemWithTests]:
    if not drafts:
        raise ValueError("Cần ít nhất một đề bài")
    validated = []
    seen_slugs = set()
    for index, raw_draft in enumerate(drafts, start=1):
        if not isinstance(raw_draft, dict):
            raise ValueError(f"Mục thứ {index} không phải object")
        draft = dict(raw_draft)
        title = str(draft.get("title", "")).strip()
        draft["slug"] = slug_from_title(str(draft.get("slug") or title))
        if draft["slug"] in seen_slugs:
            draft["slug"] = f"{draft['slug']}-{index}"
        seen_slugs.add(draft["slug"])
        draft.setdefault("statement_md", "")
        draft.setdefault("samples", [])
        draft["samples"] = [
            {**sample, "explanation": sample.get("explanation") or ""}
            for sample in draft["samples"] if isinstance(sample, dict)
        ]
        validated.append(ProblemWithTests.model_validate(draft))
    return validated


@app.post("/api/import/pdf/validate", response_model=PdfAiResponse)
def validate_imported_drafts(data: PdfDraftsInput, _owner=Depends(require_admin)):
    try:
        drafts = validate_pdf_drafts(data.drafts)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"JSON không đúng schema bài tập: {exc}") from exc
    return PdfAiResponse(drafts=drafts, model="manual")


async def read_pdf_upload(file: UploadFile) -> tuple[bytes, pymupdf.Document]:
    if file.content_type not in ("application/pdf", "application/octet-stream") and not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Chỉ hỗ trợ file PDF")
    content = await file.read(settings.max_pdf_bytes + 1)
    if len(content) > settings.max_pdf_bytes:
        raise HTTPException(status_code=413, detail="PDF vượt quá giới hạn 15 MB")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File tải lên không phải PDF hợp lệ")
    try:
        document = await run_in_threadpool(pymupdf.open, stream=content, filetype="pdf")
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Không đọc được PDF (có thể file bị lỗi hoặc đặt mật khẩu)") from exc
    if document.page_count < 1:
        document.close()
        raise HTTPException(status_code=400, detail="PDF không có trang")
    if document.needs_pass:
        document.close()
        raise HTTPException(status_code=400, detail="PDF đang được bảo vệ bằng mật khẩu")
    if document.page_count > settings.max_pdf_pages:
        document.close()
        raise HTTPException(status_code=413, detail=f"PDF tối đa {settings.max_pdf_pages} trang")
    return content, document


def extract_pdf_text(document: pymupdf.Document) -> str:
    return "\n\n".join(f"--- Trang {i + 1} ---\n{page.get_text()}"
                        for i, page in enumerate(document))


@app.post("/api/import/pdf/extract", response_model=PdfTextResponse)
async def extract_pdf(file: UploadFile = File(...), _owner=Depends(require_admin)):
    _, document = await read_pdf_upload(file)
    try:
        text_content = await run_in_threadpool(extract_pdf_text, document)
        text_content = text_content[:180_000]
        return PdfTextResponse(
            filename=file.filename or "document.pdf", page_count=document.page_count,
            extracted_text=text_content, prompt=pdf_prompt(text_content),
            likely_scanned=len(text_content.strip()) < 80,
        )
    finally:
        document.close()


@app.post("/api/import/pdf/claude", response_model=PdfAiResponse)
async def import_pdf_with_claude(file: UploadFile = File(...), _owner=Depends(require_admin)):
    if not settings.anthropic_api_key:
        raise HTTPException(status_code=503, detail="Chưa cấu hình ANTHROPIC_API_KEY; dùng chế độ Copy prompt và dán JSON để import thủ công.")
    pdf_bytes, document = await read_pdf_upload(file)
    page_count = document.page_count
    document.close()
    request_body = {
        "model": settings.anthropic_model,
        "max_tokens": 12000,
        "messages": [{"role": "user", "content": [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
             "data": base64.b64encode(pdf_bytes).decode("ascii")}},
            {"type": "text", "text": pdf_prompt("Claude đọc trực tiếp nội dung và hình ảnh trong PDF đính kèm. Hãy trích xuất đủ các đề bài trong tài liệu.")},
        ]}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(request_body).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": settings.anthropic_api_key,
                 "anthropic-version": "2023-06-01"}, method="POST",
    )
    def call_anthropic():
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.loads(response.read())

    try:
        result = await asyncio.to_thread(call_anthropic)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Claude API trả lỗi {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail="Không kết nối được Claude API hoặc yêu cầu quá thời gian.") from exc
    text_blocks = [block.get("text", "") for block in result.get("content", []) if block.get("type") == "text"]
    try:
        payload = parse_json_response("\n".join(text_blocks))
        drafts = payload.get("problems") if isinstance(payload, dict) else payload
        if not isinstance(drafts, list) or not drafts:
            raise ValueError("JSON cần có mảng problems với ít nhất một bài")
        validated = validate_pdf_drafts(drafts)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Không phân tích/kiểm định được JSON Claude trả về: {exc}") from exc
    return PdfAiResponse(drafts=validated, model=result.get("model", settings.anthropic_model))


@app.post("/api/import/pdf/generate-tests", response_model=TestGenerationResponse)
async def generate_test_suggestions(data: TestGenerationInput, _owner=Depends(require_admin)):
    if not settings.anthropic_api_key:
        raise HTTPException(status_code=503, detail="Cần cấu hình ANTHROPIC_API_KEY để sinh gợi ý testcase.")
    problem = data.problem.model_dump()
    prompt = f'''Tạo tài liệu gợi ý test cho bài lập trình sau. Chỉ trả JSON hợp lệ với đúng các khóa:
solution_python (lời giải tham chiếu Python 3), generator_python (script Python 3 deterministic in
đúng {data.testcase_count} test input ra stdout; ghi chú ngắn cách chạy trong comment), testcases
(mảng các object input/output, tối đa {data.testcase_count} cặp đại diện).
Đề bài JSON:
{json.dumps(problem, ensure_ascii=False)}
Không tuyên bố test đã được xác minh. Không đưa vào code thao tác filesystem ngoài stdout.
'''
    request_body = {
        "model": settings.anthropic_model,
        "max_tokens": 12000,
        "messages": [{"role": "user", "content": prompt}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(request_body).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": settings.anthropic_api_key,
                 "anthropic-version": "2023-06-01"}, method="POST",
    )

    def call_anthropic():
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.loads(response.read())

    try:
        result = await asyncio.to_thread(call_anthropic)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Claude API trả lỗi {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail="Không kết nối được Claude API hoặc yêu cầu quá thời gian.") from exc
    blocks = [part.get("text", "") for part in result.get("content", []) if part.get("type") == "text"]
    try:
        payload = parse_json_response("\n".join(blocks))
        if len(payload.get("generator_python", "")) > 100_000 or len(payload.get("solution_python", "")) > 100_000:
            raise ValueError("Mã do AI trả về vượt quá 100 KB")
        return TestGenerationResponse(
            solution_python=payload["solution_python"],
            generator_python=payload["generator_python"],
            testcases=payload["testcases"],
            model=result.get("model", settings.anthropic_model),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Claude trả về gợi ý test không đúng schema: {exc}") from exc


def problem_dict(problem: Problem, testcase_count: int) -> dict:
    samples = json.loads(problem.samples_json)
    for testcase in sorted((test for test in problem.testcases if test.is_sample), key=lambda item: item.idx):
        input_text = get_object(testcase.in_hash)
        output_text = get_object(testcase.out_hash)
        if input_text is not None and output_text is not None:
            samples.append({"input": input_text.decode("utf-8", errors="replace"),
                            "output": output_text.decode("utf-8", errors="replace")})
    return {
        "id": problem.id, "slug": problem.slug, "title": problem.title,
        "statement_md": problem.statement_md, "input_format": problem.input_format,
        "output_format": problem.output_format, "constraints": problem.constraints,
        "time_limit_ms": problem.time_limit_ms, "memory_limit_mb": problem.memory_limit_mb,
        "owner_id": problem.owner_id, "visibility": problem.visibility, "group_id": problem.group_id,
        "total_points": problem.total_points, "weighted_scoring": problem.weighted_scoring,
        "samples": samples, "difficulty": problem.difficulty,
        "tags": json.loads(problem.tags_json), "testcase_count": testcase_count,
        "created_at": problem.created_at, "updated_at": problem.updated_at,
    }


def get_problem_or_404(db: Session, slug: str) -> Problem:
    problem = db.scalar(select(Problem).where(Problem.slug == slug))
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    return problem


def prune_testcase_objects(db: Session, hashes: set[str]) -> None:
    """Remove content-addressed files only after no testcase references them."""
    referenced = set(db.scalars(select(Testcase.in_hash).where(Testcase.in_hash.in_(hashes))).all())
    referenced.update(db.scalars(select(Testcase.out_hash).where(Testcase.out_hash.in_(hashes))).all())
    for digest in hashes - referenced:
        path = settings.storage_dir / digest[:2] / f"{digest}.gz"
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def testcase_dict(testcase: Testcase) -> dict:
    return {"id": testcase.id, "idx": testcase.idx, "source": testcase.source,
            "locked": testcase.locked, "is_sample": testcase.is_sample,
            "weight": testcase.weight, "size_bytes": testcase.size_bytes}


def generation_prompt(problem: Problem, kind: str, language: str = "python3") -> str:
    statement = {"title": problem.title, "statement_md": problem.statement_md,
                 "input_format": problem.input_format, "output_format": problem.output_format,
                 "constraints": problem.constraints}
    if kind == "solution":
        return (f"Viết lời giải đúng cho bài lập trình sau bằng {language}. Chỉ trả về mã nguồn "
                "trong một khối code, không đoán hoặc liệt kê output testcase. Lời giải đọc stdin "
                "và ghi stdout. Mã sẽ được người dùng xác nhận rồi chạy trong sandbox.\n\n"
                + json.dumps(statement, ensure_ascii=False, indent=2))
    return ("Viết generator testcase bằng Python 3. Generator đọc một JSON object từ stdin có "
            "seed (số nguyên), groups (số lượng cho small/boundary/random/special), params và "
            "problem. Dùng random.Random(seed) để tái lập. In đúng một JSON array ra stdout; "
            "mỗi phần tử là {\"group\": tên nhóm, \"input\": chuỗi input hoàn chỉnh}. Tạo đúng "
            "số lượng từng nhóm. Output testcase KHÔNG được generator tạo. Không dùng mạng hoặc "
            "filesystem; không ghi log ra stdout. Người dùng sẽ xem/sửa generator trước khi lưu.\n\n"
            + json.dumps(statement, ensure_ascii=False, indent=2))


def saved_solution(db: Session, problem_id: int, role: str) -> dict | None:
    row = db.scalar(select(Solution).where(Solution.problem_id == problem_id, Solution.role == role))
    if not row:
        return None
    return {"role": row.role, "language": row.language,
            "code": gzip.decompress(row.code_gz).decode("utf-8")}


def saved_generator(db: Session, problem_id: int) -> dict | None:
    row = db.scalar(select(Generator).where(Generator.problem_id == problem_id))
    if not row:
        return None
    return {"language": row.language, "code": gzip.decompress(row.code_gz).decode("utf-8"),
            "params": json.loads(row.params_json),
            "validator_code": (gzip.decompress(row.validator_code_gz).decode("utf-8")
                               if row.validator_code_gz else None)}


@app.get("/api/problems")
def list_problems(q: str | None = None, cursor: int | None = Query(default=None, ge=0),
                  limit: int = Query(default=50, ge=1, le=100), page: int | None = Query(default=None, ge=1),
                  sort: str = "id", order: str = "asc", tag: str | None = None,
                  difficulty: str | None = None, hide_solved: bool = False,
                  has_solution: bool = False, min_points: float | None = None, max_points: float | None = None,
                  db: Session = Depends(get_db), user: User = Depends(current_user)):
    sort_fields = {"id", "slug", "title", "group", "difficulty", "solvers", "ac_rate"}
    if sort not in sort_fields:
        raise HTTPException(status_code=422, detail="Trường sắp xếp không hợp lệ.")
    if order not in {"asc", "desc"}:
        raise HTTPException(status_code=422, detail="Thứ tự sắp xếp phải là asc hoặc desc.")
    filters = []
    if q:
        words = re.findall(r"[\w]+", q, flags=re.UNICODE)
        if words:
            match = " AND ".join(f'"{word.replace(chr(34), chr(34) * 2)}"' for word in words)
            matches = text("SELECT rowid FROM problem_fts WHERE problem_fts MATCH :match").bindparams(match=match).columns(Problem.id)
            filters.append(or_(Problem.id.in_(matches), Problem.slug.ilike(f"%{q}%")))
    if tag:
        filters.append(Problem.tags_json.like(f"%{json.dumps(tag, ensure_ascii=False)}%"))
    if difficulty == "__none__":
        filters.append(Problem.difficulty.is_(None))
    elif difficulty:
        filters.append(Problem.difficulty == difficulty)
    filters.append(problem_visibility_filter(user))
    if min_points is not None:
        filters.append(Problem.total_points >= min_points)
    if max_points is not None:
        filters.append(Problem.total_points <= max_points)
    if has_solution:
        filters.append(select(Submission.id).where(Submission.problem_id == Problem.id,
                                                    Submission.verdict == "AC").exists())
    if hide_solved:
        solved_ids = select(Submission.problem_id).where(
            Submission.user_id == user.id, Submission.verdict == "AC").distinct()
        filters.append(Problem.id.not_in(solved_ids))

    totals = select(Submission.problem_id.label("problem_id"),
                    func.count(Submission.id).label("attempts"),
                    func.count(func.distinct(Submission.user_id)).filter(Submission.verdict == "AC").label("solvers"),
                    func.sum(case((Submission.verdict == "AC", 1), else_=0)).label("accepted"))\
        .group_by(Submission.problem_id).subquery()
    accepted = func.coalesce(totals.c.accepted, 0)
    attempts = func.coalesce(totals.c.attempts, 0)
    fields = {"id": Problem.slug, "slug": Problem.slug, "title": Problem.title,
              "group": Problem.tags_json, "difficulty": Problem.difficulty,
              "solvers": func.coalesce(totals.c.solvers, 0),
              "ac_rate": case((attempts > 0, accepted * 100.0 / attempts), else_=0)}
    sort_columns = [fields[sort]]
    if sort == "title" or (sort == "id" and tag):
        # SQLite reads the leading digits even in titles like "Bài 2. ...".
        title = func.trim(Problem.title)
        suffix = func.ltrim(func.substr(title, 4))
        number = case((title.ilike("Bài%") & suffix.op("GLOB")("[0-9]*"), suffix.cast(Integer)))
        sort_columns.insert(0, number)
    ordering = [(col.desc() if order == "desc" else col.asc()).nulls_last() for col in sort_columns]
    query = select(Problem, accepted.label("accepted"), attempts.label("attempts"), fields["solvers"])\
        .options(selectinload(Problem.testcases))\
        .outerjoin(totals, totals.c.problem_id == Problem.id).where(*filters)
    if page is None and cursor is not None:
        query = query.where(Problem.id > cursor)
    if page is not None:
        total = db.scalar(select(func.count(Problem.id)).where(*filters)) or 0
        start = (page - 1) * limit
        rows = db.execute(query.order_by(*ordering, Problem.id.asc()).offset(start).limit(limit)).all()
        solved_ids = set(db.scalars(select(Submission.problem_id).where(
            Submission.user_id == user.id, Submission.verdict == "AC",
            Submission.problem_id.in_([row[0].id for row in rows])).distinct()).all())
        items = []
        for problem, accepted_count, attempt_count, solvers in rows:
            item = problem_dict(problem, len(problem.testcases))
            item["solved_by_user"] = problem.id in solved_ids
            item["solvers_count"] = solvers
            item["submission_count"] = int(attempt_count or 0)
            item["accepted_submissions"] = int(accepted_count or 0)
            item["ac_rate"] = round(float(accepted_count or 0) * 100 / int(attempt_count), 1) if attempt_count else 0
            items.append(item)
        return {"items": items, "total": total, "page": page, "page_size": limit}
    rows = db.execute(query.order_by(*ordering, Problem.id.asc()).limit(limit)).all()
    return [problem_dict(problem, len(problem.testcases)) for problem, _, _, _ in rows]


@app.post("/api/problems", response_model=ProblemResponse, status_code=201)
def create_problem(data: ProblemWithTests, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    if data.visibility == "group":
        if data.group_id is None or db.get(Group, data.group_id) is None:
            raise HTTPException(status_code=422, detail="Chọn một nhóm đang tồn tại để giới hạn bài tập.")
    else:
        data.group_id = None
    ensure_testcase_limit(0, len(data.testcases))
    tests = [TestcaseCreate(**test.model_dump()) for test in data.testcases]
    problem = Problem(**data.model_dump(exclude={"samples", "tags", "testcases"}),
                      samples_json=json.dumps(data.samples, ensure_ascii=False),
                      tags_json=json.dumps(data.tags, ensure_ascii=False), owner_id=_owner.id)
    db.add(problem)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Problem slug already exists")
    try:
        for idx, test in enumerate(tests, 1):
            db.add(manual_testcase(problem.id, idx, test))
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(problem)
    return problem_dict(problem, len(tests))


@app.get("/api/problems/{slug}", response_model=ProblemResponse)
def read_problem(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user), contest: str | None = None):
    problem = get_problem_or_404(db, slug)
    if contest:
        contests.problem_access(db, contest, problem, user, is_admin(user))
    elif not can_view(user, problem, db):
        raise HTTPException(status_code=404, detail="Problem not found")
    return problem_dict(problem, len(problem.testcases))


@app.get("/api/problems/{slug}/me")
def read_problem_me(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user), contest: str | None = None):
    problem = get_problem_or_404(db, slug)
    filters = [Submission.problem_id == problem.id, Submission.user_id == user.id]
    if contest:
        filters.append(Submission.contest_id == contests.problem_access(db, contest, problem, user, is_admin(user)))
    elif not can_view(user, problem, db):
        raise HTTPException(status_code=404, detail="Không tìm thấy bài tập.")
    stats = db.execute(select(
        func.count(Submission.id),
        func.coalesce(func.max(Submission.score), 0),
        func.coalesce(func.max(case((Submission.verdict == "AC", 1), else_=0)), 0),
    ).where(*filters)).one()
    last = db.execute(select(Submission.id, Submission.verdict).where(*filters)
        .order_by(Submission.id.desc()).limit(1)).first()
    attempts, best_score, accepted = stats
    return {
        "username": user.username,
        "display_name": user.display_name,
        "status": "accepted" if accepted else "attempted" if attempts else "none",
        "attempts": attempts,
        "best_score": best_score,
        "total_points": problem.total_points,
        "last_verdict": last.verdict if last else None,
        "last_submission_id": last.id if last else None,
    }


@app.get("/api/problems/{slug}/solutions")
def list_accepted_solutions(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    problem = get_problem_or_404(db, slug)
    if not can_view(user, problem, db):
        raise HTTPException(status_code=404, detail="Không tìm thấy bài tập.")
    solver_rank = func.row_number().over(
        partition_by=Submission.user_id,
        order_by=(case((Submission.time_ms.is_(None), 1), else_=0), Submission.time_ms,
                  Submission.created_at, Submission.id),
    ).label("solver_rank")
    ranked = select(
        Submission.id.label("submission_id"), User.username, User.display_name,
        Submission.language, Submission.time_ms, Submission.memory_kb, Submission.created_at,
        solver_rank,
    ).join(User, User.id == Submission.user_id).where(
        Submission.problem_id == problem.id,
        Submission.verdict == "AC",
        True if is_admin(user) else or_(Submission.user_id == user.id, contests.released()),
    ).subquery()
    rows = db.execute(select(
        ranked.c.submission_id, ranked.c.username, ranked.c.display_name, ranked.c.language,
        ranked.c.time_ms, ranked.c.memory_kb, ranked.c.created_at,
    ).where(ranked.c.solver_rank == 1).order_by(
        case((ranked.c.username == user.username, 0), else_=1),
        case((ranked.c.time_ms.is_(None), 1), else_=0), ranked.c.time_ms,
        ranked.c.created_at, ranked.c.submission_id,
    ).limit(50)).all()
    return [dict(row._mapping) for row in rows]


@app.patch("/api/problems/{slug}", response_model=ProblemResponse)
def update_problem(slug: str, data: ProblemUpdate, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("visibility") == "group":
        group_id = changes.get("group_id", problem.group_id)
        if group_id is None or db.get(Group, group_id) is None:
            raise HTTPException(status_code=422, detail="Chọn một nhóm đang tồn tại để giới hạn bài tập.")
    if "samples" in changes:
        changes["samples_json"] = json.dumps(changes.pop("samples"), ensure_ascii=False)
    if "tags" in changes:
        changes["tags_json"] = json.dumps(changes.pop("tags"), ensure_ascii=False)
    if changes.get("visibility") == "group" and not changes.get("group_id", problem.group_id):
        raise HTTPException(status_code=422, detail="Chọn nhóm để giới hạn bài tập.")
    if changes.get("visibility") in {"public", "private"}:
        changes["group_id"] = None
    for key, value in changes.items():
        setattr(problem, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Problem slug already exists")
    db.refresh(problem)
    return problem_dict(problem, len(problem.testcases))


@app.get("/api/problems/{slug}/deletion-summary")
def problem_deletion_summary(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    total, accepted = db.execute(select(func.count(Submission.id),
        func.count(Submission.id).filter(Submission.verdict == "AC")).where(
        Submission.problem_id == problem.id)).one()
    contests_count = db.scalar(select(func.count()).select_from(contests.CP).where(
        contests.CP.problem_id == problem.id))
    return {"id": problem.id, "title": problem.title, "total": total, "accepted": accepted,
            "contests": contests_count}


def remove_problem_stats(db, problem_id):
    affected = select(Submission.user_id).where(Submission.problem_id == problem_id)
    rows = db.execute(select(Submission.user_id, Submission.created_at, Submission.problem_id,
        Submission.stats_verdict, Submission.points_delta, Problem.visibility).join(Problem)
        .where(Submission.user_id.in_(affected), Submission.stats_recorded.is_(True)))
    # Rebuild only affected dates. A problem may have changed visibility since grading.
    touched = set()
    totals = {}
    for uid, created, pid, verdict, points, visibility in rows:
        key = uid, local_submission_date(created)
        if pid == problem_id:
            touched.add(key)
            continue
        counts = totals.setdefault(key, [0, 0, 0., 0, 0, 0.])
        for offset in ([0, 3] if visibility == "public" else [0]):
            counts[offset] += 1
            counts[offset + 1] += int(verdict == "AC")
            counts[offset + 2] += points
    for key in touched:
        stat = db.get(DailyStat, key)
        if not stat:
            continue
        if key not in totals:
            db.delete(stat)
        else:
            (stat.submissions, stat.accepted, stat.points_gained, stat.public_submissions,
             stat.public_accepted, stat.public_points_gained) = totals[key]


@app.delete("/api/problems/{slug}", status_code=204)
def delete_problem(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin),
                   expected_id: int | None = None):
    contests.lock(db)
    problem = get_problem_or_404(db, slug)
    pid = problem.id
    if expected_id is not None and expected_id != pid:
        raise HTTPException(409, "Bài tập đã thay đổi. Hãy tải lại trang trước khi xóa.")
    remove_problem_stats(db, pid)
    # Keep in-flight job IDs reserved so a late worker cannot report to a new job.
    db.execute(update(Job).where(Job.status == "RUNNING", or_(
        Job.submission_id.in_(select(Submission.id).where(Submission.problem_id == pid)),
        Job.generation_run_id.in_(select(GenerationRun.id).where(GenerationRun.problem_id == pid))
    )).values(status="FAILED", locked_at=None, submission_id=None, generation_run_id=None)
      .execution_options(synchronize_session=False))
    db.execute(delete(Comment).where(Comment.target_type == "problem", Comment.target_id == pid))
    db.execute(delete(contests.CP).where(contests.CP.problem_id == pid))
    db.execute(delete(Submission).where(Submission.problem_id == pid))
    db.delete(problem)
    db.commit()
    contest_scores.invalidate()
    leaderboard.invalidate()
    profile_extra.invalidate_tags()
    return Response(status_code=204)


@app.post("/api/problems/{slug}/testcases", status_code=201, include_in_schema=False)
@app.post("/api/problems/{slug}/testcases/zip", status_code=201)
async def upload_testcases(slug: str, archive: UploadFile = File(...), db: Session = Depends(get_db),
                           _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    content = await archive.read(settings.max_zip_bytes + 1)
    if len(content) > settings.max_zip_bytes:
        raise HTTPException(status_code=413, detail="ZIP exceeds size limit")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            files = {}
            total = 0
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/").split("/")[-1]
                if name.startswith(".") or "/" in info.filename.strip("/") and ".." in info.filename.split("/"):
                    raise ValueError("unsafe archive path")
                if info.file_size > settings.max_zip_bytes:
                    raise ValueError("file too large")
                total += info.file_size
                if total > settings.max_zip_bytes:
                    raise ValueError("expanded ZIP exceeds size limit")
                if name in files:
                    raise ValueError("duplicate testcase basename")
                files[name] = zf.read(info)
    except (zipfile.BadZipFile, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid test ZIP: {exc}")
    pairs = {}
    for name, data in files.items():
        if name.endswith(".in") and name[:-3].isdigit():
            pairs.setdefault(int(name[:-3]), {})["in"] = data
        elif name.endswith(".out") and name[:-4].isdigit():
            pairs.setdefault(int(name[:-4]), {})["out"] = data
    if not pairs or any(set(pair) != {"in", "out"} for pair in pairs.values()):
        raise HTTPException(status_code=400, detail="ZIP must contain matching 1.in/1.out, 2.in/2.out files")
    ensure_testcase_limit(0, len(pairs))
    if any(sum(len(content) for content in pair.values()) > MAX_TESTCASE_BYTES for pair in pairs.values()):
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    old_hashes = set()
    for old in db.scalars(select(Testcase).where(Testcase.problem_id == problem.id)).all():
        old_hashes.update((old.in_hash, old.out_hash))
    db.query(Testcase).filter(Testcase.problem_id == problem.id).delete(synchronize_session=False)
    for idx, pair in enumerate(sorted(pairs.items()), start=1):
        _, data = pair
        in_hash, out_hash = put_object(data["in"]), put_object(data["out"])
        db.add(Testcase(problem_id=problem.id, idx=idx, in_hash=in_hash, out_hash=out_hash,
                        size_bytes=len(data["in"]) + len(data["out"]), source="import"))
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return {"problem_slug": slug, "testcase_count": len(pairs)}


@app.get("/api/problems/{slug}/testcases")
def list_testcases(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    tests = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id).order_by(Testcase.idx)).all()
    return [testcase_dict(test) for test in tests]


def testcase_or_404(db: Session, problem: Problem, idx: int) -> Testcase:
    testcase = db.scalar(select(Testcase).where(Testcase.problem_id == problem.id, Testcase.idx == idx))
    if not testcase:
        raise HTTPException(status_code=404, detail="Không tìm thấy testcase.")
    return testcase


@app.put("/api/problems/{slug}/testcases/order")
def reorder_testcases(slug: str, data: TestcaseOrder, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    tests = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id)).all()
    by_id = {test.id: test for test in tests}
    if len(data.ids) != len(tests) or set(data.ids) != set(by_id):
        raise HTTPException(status_code=422, detail="Thứ tự phải chứa đủ mỗi testcase đúng một lần.")
    for order, test_id in enumerate(data.ids, start=1):
        by_id[test_id].idx = -order
    db.flush()
    for order, test_id in enumerate(data.ids, start=1):
        by_id[test_id].idx = order
    db.commit()
    return [testcase_dict(by_id[test_id]) for test_id in data.ids]


def testcase_content(testcase: Testcase, digest: str, field: str, preview: bool = True) -> tuple[str, bool, int]:
    content = get_object(digest)
    if content is None:
        raise HTTPException(status_code=500, detail=f"Không đọc được file {field} của testcase {testcase.idx}.")
    truncated = preview and len(content) > TESTCASE_PREVIEW_BYTES
    shown = content[:TESTCASE_PREVIEW_BYTES] if truncated else content
    return shown.decode("utf-8", errors="replace"), truncated, len(content)


@app.get("/api/problems/{slug}/testcases/{idx}")
def read_testcase(slug: str, idx: int, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    input_text, input_truncated, input_size = testcase_content(testcase, testcase.in_hash, "input")
    output_text, output_truncated, output_size = testcase_content(testcase, testcase.out_hash, "output")
    return {**testcase_dict(testcase), "input": input_text, "output": output_text,
            "input_truncated": input_truncated, "output_truncated": output_truncated,
            "input_size_bytes": input_size, "output_size_bytes": output_size}


@app.get("/api/problems/{slug}/testcases/{idx}/download")
def download_testcase_file(slug: str, idx: int, field: str = Query(pattern="^(input|output)$"),
                           db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    digest = testcase.in_hash if field == "input" else testcase.out_hash
    content = get_object(digest)
    if content is None:
        raise HTTPException(status_code=500, detail=f"Không đọc được file {field} của testcase {idx}.")
    return Response(content, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{idx}.{"in" if field == "input" else "out"}"'})


def manual_testcase(problem_id: int, idx: int, data: TestcaseCreate) -> Testcase:
    input_bytes, output_bytes = data.input.encode("utf-8"), data.output.encode("utf-8")
    if len(input_bytes) + len(output_bytes) > MAX_TESTCASE_BYTES:
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    return Testcase(problem_id=problem_id, idx=idx,
                        in_hash=put_object(input_bytes), out_hash=put_object(output_bytes),
                        size_bytes=len(input_bytes) + len(output_bytes), source="manual", locked=True,
                        is_sample=data.is_sample, weight=data.weight)


@app.post("/api/problems/{slug}/testcases/manual", status_code=201)
def create_testcase(slug: str, data: TestcaseCreate, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    current_count = db.scalar(select(func.count(Testcase.id)).where(Testcase.problem_id == problem.id)) or 0
    ensure_testcase_limit(current_count, 1)
    next_idx = (db.scalar(select(Testcase.idx).where(Testcase.problem_id == problem.id).order_by(Testcase.idx.desc()).limit(1)) or 0) + 1
    testcase = manual_testcase(problem.id, next_idx, data)
    db.add(testcase)
    db.commit()
    db.refresh(testcase)
    return testcase_dict(testcase)


@app.get("/api/problems/{slug}/generation/config")
def read_generation_config(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    return {"reference": saved_solution(db, problem.id, "reference"),
            "brute": saved_solution(db, problem.id, "brute"),
            "generator": saved_generator(db, problem.id),
            "ai_available": bool(settings.anthropic_api_key),
            "max_testcases": settings.max_testcases_per_problem,
            "existing_testcases": len(problem.testcases)}


@app.put("/api/problems/{slug}/generation/solutions/{role}")
def save_generation_solution(slug: str, role: str, data: GenerationSolutionInput,
                             db: Session = Depends(get_db), _owner=Depends(require_admin)):
    if role not in {"reference", "brute"} or role != data.role:
        raise HTTPException(status_code=422, detail="Vai trò lời giải không hợp lệ.")
    problem = get_problem_or_404(db, slug)
    solution = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == role))
    if solution is None:
        solution = Solution(problem_id=problem.id, role=role, language=data.language,
                            code_gz=gzip.compress(data.code.encode("utf-8")))
        db.add(solution)
    else:
        solution.language, solution.code_gz = data.language, gzip.compress(data.code.encode("utf-8"))
    db.commit()
    return {"role": role, "language": data.language, "saved": True}


@app.delete("/api/problems/{slug}/generation/solutions/brute", status_code=204)
def delete_brute_solution(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    db.query(Solution).filter(Solution.problem_id == problem.id, Solution.role == "brute").delete()
    db.commit()
    return Response(status_code=204)


@app.put("/api/problems/{slug}/generation/generator")
def save_generation_generator(slug: str, data: GeneratorInput,
                              db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    generator = db.scalar(select(Generator).where(Generator.problem_id == problem.id))
    packed = gzip.compress(data.code.encode("utf-8"))
    params_json = json.dumps(data.params, ensure_ascii=False)
    validator = gzip.compress(data.validator_code.encode("utf-8")) if data.validator_code else None
    if generator is None:
        generator = Generator(problem_id=problem.id, language="python3", code_gz=packed,
                              params_json=params_json, validator_code_gz=validator)
        db.add(generator)
    else:
        generator.code_gz, generator.params_json, generator.validator_code_gz = packed, params_json, validator
    db.commit()
    return {"language": "python3", "saved": True}


@app.post("/api/problems/{slug}/generation/ai/{kind}")
async def generate_ai_code(slug: str, kind: str, language: str = "python3",
                           db: Session = Depends(get_db), _owner=Depends(require_admin)):
    if kind not in {"solution", "generator"}:
        raise HTTPException(status_code=404, detail="Loại mã AI không hợp lệ.")
    if kind == "solution" and language not in {"cpp17", "python3", "java", "c", "csharp"}:
        raise HTTPException(status_code=422, detail="Ngôn ngữ lời giải mẫu không được hỗ trợ.")
    problem = get_problem_or_404(db, slug)
    prompt = generation_prompt(problem, kind, language)
    if not settings.anthropic_api_key:
        return {"code": None, "prompt": prompt, "ai_available": False,
                "message": "Chưa có ANTHROPIC_API_KEY. Hãy sao chép prompt, dùng chatbot rồi dán mã vào để tự kiểm tra và xác nhận."}
    request_body = {"model": settings.anthropic_model, "max_tokens": 12000,
                    "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(request_body).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": settings.anthropic_api_key,
                 "anthropic-version": "2023-06-01"}, method="POST")
    try:
        result = await asyncio.to_thread(lambda: urllib.request.urlopen(req, timeout=120).read())
        response = json.loads(result)
        blocks = [part.get("text", "") for part in response.get("content", []) if part.get("type") == "text"]
        code = "\n".join(blocks).strip()
        code = re.sub(r"^```(?:python|py|cpp|c\+\+|csharp|c\#|c|java)?\s*|\s*```$", "", code, flags=re.IGNORECASE)
        if not code or len(code.encode("utf-8")) > 100_000:
            raise ValueError("Mã AI rỗng hoặc vượt quá 100 KB")
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Claude API trả lỗi {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail="Không kết nối được Claude API hoặc yêu cầu quá thời gian.") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Claude không trả được mã hợp lệ: {exc}") from exc
    return {"code": code, "prompt": prompt, "ai_available": True,
            "message": "Mã AI chỉ là bản nháp. Hãy đọc/sửa và xác nhận trước khi chạy."}


@app.post("/api/problems/{slug}/generation/runs", status_code=202)
def create_generation_run(slug: str, data: GenerationRunInput,
                          db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    reference = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == "reference"))
    generator = db.scalar(select(Generator).where(Generator.problem_id == problem.id))
    if not reference or not generator:
        raise HTTPException(status_code=409, detail="Hãy lưu và xác nhận lời giải mẫu, sau đó lưu generator trước khi chạy.")
    if any(count < 0 for count in data.groups.values()):
        raise HTTPException(status_code=422, detail="Số test mỗi nhóm không được âm.")
    total = sum(data.groups.values())
    if total > 1000:
        raise HTTPException(status_code=422, detail="Mỗi lượt sinh tối đa 1000 test; hãy giảm số lượng nhóm.")
    if total < 1:
        raise HTTPException(status_code=422, detail="Chọn ít nhất một testcase.")
    current_count = len(problem.testcases)
    available = max(0, settings.max_testcases_per_problem - current_count)
    if total > available:
        raise HTTPException(status_code=422, detail=f"Bài hiện có {current_count} test; chỉ còn chỗ cho {available} test (giới hạn {settings.max_testcases_per_problem}).")
    run_request = data.model_dump()
    run_request["max_tests"] = available
    run = GenerationRun(problem_id=problem.id, status="QUEUED",
                        request_json=json.dumps(run_request, ensure_ascii=False))
    db.add(run)
    db.flush()
    db.add(Job(job_type="generate", generation_run_id=run.id, status="QUEUED"))
    db.commit()
    return {"id": run.id, "status": run.status}


@app.get("/api/problems/{slug}/generation/runs/{run_id}")
def read_generation_run(slug: str, run_id: int, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    run = db.scalar(select(GenerationRun).where(GenerationRun.id == run_id, GenerationRun.problem_id == problem.id))
    if not run:
        raise HTTPException(status_code=404, detail="Không tìm thấy lượt sinh testcase.")
    return {"id": run.id, "status": run.status, "created_at": run.created_at,
            "tests": json.loads(run.tests_json), "warning": run.warning, "error": run.error}


@app.post("/api/problems/{slug}/generation/runs/{run_id}/apply")
def apply_generation_run(slug: str, run_id: int, data: ApplyGenerationInput,
                         db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    run = db.scalar(select(GenerationRun).where(GenerationRun.id == run_id, GenerationRun.problem_id == problem.id))
    if not run or run.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Lượt sinh chưa sẵn sàng để áp dụng.")
    ensure_testcase_limit(len(problem.testcases), len(data.tests))
    idx = max((test.idx for test in problem.testcases), default=0) + 1
    additions = []
    for item in data.tests:
        input_bytes, output_bytes = item.input.encode("utf-8"), item.output.encode("utf-8")
        if len(input_bytes) + len(output_bytes) > MAX_TESTCASE_BYTES:
            raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
        additions.append(Testcase(problem_id=problem.id, idx=idx, in_hash=put_object(input_bytes),
                                  out_hash=put_object(output_bytes), size_bytes=len(input_bytes) + len(output_bytes),
                                  source="generated", locked=False, is_sample=False, weight=1))
        idx += 1
    db.add_all(additions)
    run.status = "APPLIED"
    db.commit()
    return {"applied_count": len(additions), "testcase_count": len(problem.testcases) + len(additions)}


@app.put("/api/problems/{slug}/testcases/{idx}")
def update_testcase(slug: str, idx: int, data: TestcaseUpdate, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    input_bytes = data.input.encode("utf-8") if data.input is not None else None
    output_bytes = data.output.encode("utf-8") if data.output is not None else None
    current_input = input_bytes if input_bytes is not None else (get_object(testcase.in_hash) or b"")
    current_output = output_bytes if output_bytes is not None else (get_object(testcase.out_hash) or b"")
    if len(current_input) + len(current_output) > MAX_TESTCASE_BYTES:
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    old_hashes = {testcase.in_hash, testcase.out_hash}
    if input_bytes is not None:
        testcase.in_hash = put_object(input_bytes)
    if output_bytes is not None:
        testcase.out_hash = put_object(output_bytes)
    testcase.size_bytes = len(get_object(testcase.in_hash) or b"") + len(get_object(testcase.out_hash) or b"")
    testcase.source, testcase.locked = "manual", True
    testcase.weight, testcase.is_sample = data.weight, data.is_sample
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return testcase_dict(testcase)


@app.post("/api/problems/{slug}/testcases/{idx}/file")
async def replace_testcase_file(slug: str, idx: int, field: str = Query(pattern="^(input|output)$"),
                                file: UploadFile = File(...), db: Session = Depends(get_db),
                                _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    content = await file.read(MAX_TESTCASE_BYTES + 1)
    other_hash = testcase.out_hash if field == "input" else testcase.in_hash
    if len(content) + len(get_object(other_hash) or b"") > MAX_TESTCASE_BYTES:
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    old_hashes = {testcase.in_hash, testcase.out_hash}
    if field == "input":
        testcase.in_hash = put_object(content)
    else:
        testcase.out_hash = put_object(content)
    testcase.size_bytes = (len(get_object(testcase.in_hash) or b"") + len(get_object(testcase.out_hash) or b""))
    testcase.source, testcase.locked = "manual", True
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return testcase_dict(testcase)


@app.delete("/api/problems/{slug}/testcases/{idx}", status_code=204)
def delete_testcase(slug: str, idx: int, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    old_hashes = {testcase.in_hash, testcase.out_hash}
    db.delete(testcase)
    db.flush()
    remaining = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id).order_by(Testcase.idx)).all()
    for order, item in enumerate(remaining, start=1):
        item.idx = -order
    db.flush()
    for order, item in enumerate(remaining, start=1):
        item.idx = order
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return Response(status_code=204)


@app.get("/api/problems/{slug}/testcases.zip")
def download_testcase_zip(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    tests = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id).order_by(Testcase.idx)).all()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for test in tests:
            for suffix, digest in (("in", test.in_hash), ("out", test.out_hash)):
                content = get_object(digest)
                if content is None:
                    raise HTTPException(status_code=500, detail=f"Không đọc được testcase {test.idx}.")
                archive.writestr(f"{test.idx}.{suffix}", content)
    return Response(buffer.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{slug}-testcases.zip"'})


@app.get("/api/problems/{slug}/export.zip")
def export_problem_zip(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    tests = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id)
                       .order_by(Testcase.idx)).all()
    if not tests:
        raise HTTPException(status_code=409, detail="Bài chưa có testcase để xuất.")
    metadata = {
        "slug": problem.slug,
        "title": problem.title,
        "input_format": problem.input_format,
        "output_format": problem.output_format,
        "constraints": problem.constraints,
        "time_limit_ms": problem.time_limit_ms,
        "memory_limit_mb": problem.memory_limit_mb,
        "total_points": problem.total_points,
        "samples": json.loads(problem.samples_json),
        "difficulty": problem.difficulty,
        "tags": json.loads(problem.tags_json),
    }
    metadata_bytes = json.dumps(metadata, ensure_ascii=False, indent=2).encode("utf-8")
    estimated_size = (len(metadata_bytes) + len(problem.statement_md.encode("utf-8"))
                      + sum(testcase.size_bytes for testcase in tests))
    if estimated_size > settings.max_zip_bytes:
        raise HTTPException(status_code=413, detail="Tổng dữ liệu bài vượt giới hạn ZIP 50 MB.")
    buffer = io.BytesIO()
    try:
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("problem.json", metadata_bytes)
            archive.writestr("statement.md", problem.statement_md)
            for testcase in tests:
                input_bytes, output_bytes = get_object(testcase.in_hash), get_object(testcase.out_hash)
                if input_bytes is None or output_bytes is None:
                    raise HTTPException(status_code=500, detail=f"Không đọc được testcase {testcase.idx}.")
                archive.writestr(f"tests/{testcase.idx}.in", input_bytes)
                archive.writestr(f"tests/{testcase.idx}.out", output_bytes)
    except HTTPException:
        raise
    if buffer.getbuffer().nbytes > settings.max_zip_bytes:
        raise HTTPException(status_code=413, detail="ZIP đã nén vượt giới hạn 50 MB.")
    filename = f"{problem.slug}.zip"
    return Response(buffer.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.post("/api/problems/{slug}/rejudge")
def rejudge_problem(slug: str, db: Session = Depends(get_db), _owner=Depends(require_admin)):
    problem = get_problem_or_404(db, slug)
    contests.lock(db)
    finalized = select(contests.Contest.id).where(contests.Contest.finalized.is_(True))
    return contest_scores.requeue(db, (Submission.problem_id == problem.id) &
        or_(Submission.contest_id.is_(None), Submission.contest_id.not_in(finalized)))


def parse_problem_zip(content: bytes) -> list[tuple[ProblemCreate, list[tuple[bytes, bytes]]]]:
    if len(content) > settings.max_zip_bytes:
        raise HTTPException(status_code=413, detail="ZIP vượt quá giới hạn 50 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            files: dict[str, bytes] = {}
            expanded_size = 0
            for info in archive.infolist():
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/")
                path = PurePosixPath(name)
                if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in path.parts:
                    raise ValueError(f"Đường dẫn không an toàn: {name}")
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise ValueError(f"Không nhận symlink trong ZIP: {name}")
                normalized = path.as_posix()
                if normalized in files:
                    raise ValueError(f"File bị lặp trong ZIP: {normalized}")
                if info.file_size > settings.max_zip_bytes:
                    raise ValueError(f"File vượt giới hạn: {normalized}")
                expanded_size += info.file_size
                if expanded_size > settings.max_zip_bytes:
                    raise ValueError("Dung lượng giải nén vượt quá giới hạn 50 MB")
                files[normalized] = archive.read(info)
    except (zipfile.BadZipFile, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=f"ZIP không hợp lệ: {exc}") from exc

    metadata_paths = sorted(path for path in files if PurePosixPath(path).name == "problem.json")
    if not metadata_paths:
        raise HTTPException(status_code=422, detail="ZIP cần có thư mục bài chứa problem.json, statement.md và tests/")

    result: list[tuple[ProblemCreate, list[tuple[bytes, bytes]]]] = []
    slugs: set[str] = set()
    for metadata_path in metadata_paths:
        base = PurePosixPath(metadata_path).parent
        folder = "" if base.as_posix() == "." else base.as_posix()
        statement_path = f"{folder}/statement.md" if folder else "statement.md"
        tests_path = f"{folder}/tests" if folder else "tests"
        if statement_path not in files:
            raise HTTPException(status_code=422, detail=f"Thiếu {statement_path}")
        try:
            metadata = json.loads(files[metadata_path].decode("utf-8-sig"))
            metadata["statement_md"] = files[statement_path].decode("utf-8-sig")
            problem = ProblemCreate.model_validate(metadata)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Metadata lỗi ở {metadata_path}: {exc}") from exc
        if problem.slug in slugs:
            raise HTTPException(status_code=422, detail=f"Slug bị lặp trong ZIP: {problem.slug}")
        slugs.add(problem.slug)

        pairs: dict[int, dict[str, bytes]] = {}
        prefix = f"{tests_path}/"
        for member_path, data in files.items():
            if not member_path.startswith(prefix):
                continue
            member = PurePosixPath(member_path)
            if member.parent.as_posix() != tests_path:
                raise HTTPException(status_code=422, detail=f"Testcase phải nằm trực tiếp trong {tests_path}/: {member_path}")
            if member.name.endswith(".in") and member.name[:-3].isdigit():
                idx, extension = int(member.name[:-3]), "in"
            elif member.name.endswith(".out") and member.name[:-4].isdigit():
                idx, extension = int(member.name[:-4]), "out"
            else:
                raise HTTPException(status_code=422, detail=f"Tên test phải theo dạng 1.in/1.out: {member_path}")
            if idx < 1 or extension in pairs.setdefault(idx, {}):
                raise HTTPException(status_code=422, detail=f"Chỉ số test không hợp lệ hoặc bị lặp: {member_path}")
            pairs[idx][extension] = data
        if not pairs or any(set(pair) != {"in", "out"} for pair in pairs.values()):
            raise HTTPException(status_code=422, detail=f"{problem.slug}: tests/ cần có các cặp 1.in/1.out, 2.in/2.out...")
        if sorted(pairs) != list(range(1, len(pairs) + 1)):
            raise HTTPException(status_code=422, detail=f"{problem.slug}: chỉ số testcase cần liên tục bắt đầu từ 1")
        testcases = [(pairs[idx]["in"], pairs[idx]["out"]) for idx in sorted(pairs)]
        if len(testcases) > settings.max_testcases_per_problem:
            raise HTTPException(status_code=422, detail=f"{problem.slug}: vượt giới hạn {settings.max_testcases_per_problem} testcase.")
        result.append((problem, testcases))
    return result


async def read_bulk_archive(archive: UploadFile) -> list[tuple[ProblemCreate, list[tuple[bytes, bytes]]]]:
    content = await archive.read(settings.max_zip_bytes + 1)
    return parse_problem_zip(content)


@app.post("/api/import/problems/zip/preview", response_model=BulkImportPreview)
async def preview_problem_zip(archive: UploadFile = File(...), db: Session = Depends(get_db),
                              _owner=Depends(require_admin)):
    problems = await read_bulk_archive(archive)
    slugs = [problem.slug for problem, _ in problems]
    conflicts = db.scalars(select(Problem.slug).where(Problem.slug.in_(slugs))).all()
    previews = [BulkProblemPreview(problem=problem, testcase_count=len(testcases))
                for problem, testcases in problems]
    return BulkImportPreview(problems=previews,
                             total_testcases=sum(item.testcase_count for item in previews),
                             conflicts=list(conflicts))


@app.post("/api/import/problems/zip", response_model=BulkImportResult, status_code=201)
async def import_problem_zip(archive: UploadFile = File(...), db: Session = Depends(get_db),
                             _owner=Depends(require_admin)):
    imported = await read_bulk_archive(archive)
    slugs = [problem.slug for problem, _ in imported]
    conflicts = db.scalars(select(Problem.slug).where(Problem.slug.in_(slugs))).all()
    if conflicts:
        raise HTTPException(status_code=409, detail=f"Slug đã tồn tại, không import bài nào: {', '.join(conflicts)}")
    try:
        for problem_data, testcases in imported:
            problem = Problem(**problem_data.model_dump(exclude={"samples", "tags"}),
                              samples_json=json.dumps(problem_data.samples, ensure_ascii=False),
                              tags_json=json.dumps(problem_data.tags, ensure_ascii=False), owner_id=_owner.id)
            db.add(problem)
            db.flush()
            for index, (input_bytes, output_bytes) in enumerate(testcases, start=1):
                db.add(Testcase(problem_id=problem.id, idx=index,
                                in_hash=put_object(input_bytes), out_hash=put_object(output_bytes),
                                size_bytes=len(input_bytes) + len(output_bytes)))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Slug đã tồn tại; không import bài nào.") from exc
    except Exception:
        db.rollback()
        raise
    return BulkImportResult(imported_count=len(imported),
                            testcase_count=sum(len(tests) for _, tests in imported), slugs=slugs)


@app.post("/api/submissions", status_code=202)
def create_submission(data: SubmissionCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    compressed = gzip.compress(data.code.encode("utf-8"), compresslevel=3)
    with contests.admission_queue(db):
        return enqueue_submission(db, user, data, compressed)


def enqueue_submission(db, user, data, compressed):
    contests.lock(db)
    problem = get_problem_or_404(db, data.problem_slug)
    contest_id = None
    virtual = None
    if data.virtual_slug and data.contest_slug:
        raise HTTPException(422, "Chọn một chế độ thi.")
    if data.contest_slug:
        contest_id = contests.problem_access(db, data.contest_slug, problem, user, is_admin(user), submitting=True)
    elif not can_submit(user, problem, db):
        raise HTTPException(status_code=404, detail="Không tìm thấy bài tập.")
    if data.virtual_slug:
        virtual = contests.virtual_submission(db, data.virtual_slug, problem, user, is_admin(user))
    test_count = db.scalar(select(func.count()).select_from(Testcase).where(Testcase.problem_id == problem.id))
    if not test_count:
        raise HTTPException(status_code=409, detail="Problem has no testcases")
    recent = select(Submission.id).where(Submission.user_id == user.id,
        Submission.created_at > datetime.now(timezone.utc) - timedelta(seconds=10)).limit(1)
    if db.scalar(recent) is not None:
        raise HTTPException(status_code=429, detail="Bạn chỉ được nộp một bài mỗi 10 giây.")
    queued_count = db.scalar(select(func.count(Job.id)).join(
        Submission, Job.submission_id == Submission.id).where(
            Submission.user_id == user.id, Job.status == "QUEUED")) or 0
    if queued_count >= MAX_QUEUED_SUBMISSIONS_PER_USER:
        raise HTTPException(status_code=429, detail="Bạn có quá nhiều bài đang chờ chấm. Hãy đợi một bài hoàn tất.")
    next_attempt = (db.scalar(select(func.count(Submission.id)).where(
        Submission.problem_id == problem.id, Submission.user_id == user.id)) or 0) + 1
    submission = Submission(problem_id=problem.id, user_id=user.id, attempt_no=next_attempt, contest_id=contest_id,
                            language=data.language, verdict="QUEUED",
                            total_tests=test_count)
    submission.code = SubmissionCode(code_gz=compressed)
    db.add(submission)
    db.flush()
    if virtual:
        db.add(VirtualEntry(session_id=virtual.id, submission_id=submission.id))
    db.add(Job(submission_id=submission.id))
    db.commit()
    return {"id": submission.id, "attempt_no": submission.attempt_no, "verdict": submission.verdict, "created_at": submission.created_at}


@app.get("/api/submissions")
def list_submissions(cursor: int | None = Query(default=None, ge=0), limit: int = Query(default=50, ge=1, le=100),
                     problem_slug: str | None = None, verdict: str | None = None, contest_slug: str | None = None,
                     language: str | None = None, username: str | None = None,
                     day: date | None = Query(default=None, alias="date"),
                     db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = (select(Submission, Problem.slug, Problem.title, Problem.total_points, User.username)
             .join(Problem, Problem.id == Submission.problem_id)
             .outerjoin(User, User.id == Submission.user_id).order_by(Submission.id.desc()))
    if not is_admin(user):
        query = query.where(or_((Submission.contest_id.is_not(None)) & (Submission.user_id == user.id),
                                problem_visibility_filter(user) & contests.released()))
    if contest_slug:
        c = contests.find(db, contest_slug, user, is_admin(user))
        query = query.where(Submission.contest_id == c.id)
    if cursor is not None:
        query = query.where(Submission.id < cursor)
    if problem_slug:
        query = query.where(Problem.slug == problem_slug)
    if verdict:
        query = query.where(Submission.verdict == verdict.upper())
    if language:
        query = query.where(Submission.language == language)
    if username:
        query = query.where(User.username == username)
    if day:
        start = datetime.combine(day, datetime.min.time(), tzinfo=PROFILE_TZ).astimezone(timezone.utc)
        end = start + timedelta(days=1)
        query = query.where(Submission.created_at >= start, Submission.created_at < end)
    rows = db.execute(query.limit(limit)).all()
    return [{"id": s.id, "problem_slug": slug, "problem_title": title,
             "username": name if name is not None else "unknown",
             "can_view_code": True,
             "attempt_no": s.attempt_no, "language": s.language, "verdict": s.verdict, "score": s.score,
             "passed_tests": s.passed_tests, "total_tests": s.total_tests,
             "is_first_ac": s.is_first_ac,
             "total_points": points,
             "time_ms": s.time_ms, "memory_kb": s.memory_kb, "created_at": s.created_at}
            for s, slug, title, points, name in rows]


@app.get("/api/submissions/{submission_id}")
def read_submission(submission_id: int, include_code: bool = False, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    s = db.get(Submission, submission_id)
    if not s:
        raise HTTPException(status_code=404, detail="Submission not found")
    if not contests.submission_visible(db, s, user, is_admin(user), can_view):
        raise HTTPException(status_code=404, detail="Submission not found")
    can_see_logs = s.user_id == user.id or is_admin(user)
    owner = db.get(User, s.user_id)
    result = {"id": s.id, "can_view_code": True, "problem_slug": s.problem.slug, "problem_title": s.problem.title,
              "contest_slug": db.get(contests.Contest, s.contest_id).slug if s.contest_id else None,
              "username": owner.username if owner else "unknown", "attempt_no": s.attempt_no,
              "language": s.language, "verdict": s.verdict,
              "score": s.score, "total_points": s.problem.total_points,
              "passed_tests": s.passed_tests, "total_tests": s.total_tests,
              "is_first_ac": s.is_first_ac,
              "time_ms": s.time_ms, "memory_kb": s.memory_kb,
              "progress_phase": s.progress_phase, "current_test": s.current_test, "total_tests": s.total_tests,
              "created_at": s.created_at,
              "results": [{"test_idx": r.test_idx, "verdict": r.verdict, "time_ms": r.time_ms,
                           "memory_kb": r.memory_kb, "log": r.log if can_see_logs else "",
                           "score": (r.max_score or 0) if r.verdict == "AC" else 0,
                           "max_score": r.max_score,
                           "sample_input": r.sample_input, "sample_expected": r.sample_expected,
                           "sample_actual": r.sample_actual, "sample_truncated": r.sample_truncated}
                          for r in sorted(s.results, key=lambda x: x.test_idx)]}
    if s.user_id == user.id:
        result["virtual_slug"] = db.scalar(select(contests.Contest.slug).select_from(VirtualEntry)
            .join(VirtualSession).join(contests.Contest).where(VirtualEntry.submission_id == s.id))
    if s.verdict == "QUEUED":
        result["queue"] = judge_live.queue_stats(db, s.id)
    if include_code and s.code:
        result["code"] = gzip.decompress(s.code.code_gz).decode("utf-8")
    return result


@app.get("/api/submissions/{submission_id}/performance")
def submission_performance(submission_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = db.get(Submission, submission_id)
    if not s or not contests.submission_visible(db, s, user, is_admin(user), can_view):
        raise HTTPException(404, "Không tìm thấy bài nộp.")
    if s.verdict != "AC" or not can_view(user, s.problem, db):
        return None
    if s.contest_id and contests.utc(db.get(contests.Contest, s.contest_id).end_at) > datetime.now(timezone.utc):
        return None
    return analysis.performance(db, s, contests.released())


@app.get("/api/submissions/{submission_id}/events")
def submission_events(submission_id: int, request: Request, db: Session = Depends(get_db, scope="function"),
                      token: tuple[str, int] = Depends(require_user)):
    user = current_user(request, db, token)
    submission = db.get(Submission, submission_id)
    if not submission or not contests.submission_visible(db, submission, user, is_admin(user), can_view):
        raise HTTPException(404, "Submission not found")
    return StreamingResponse(judge_live.updates(submission_id), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.get("/api/admin/judge")
async def judge_status(db: Session = Depends(get_db), _admin=Depends(require_admin)):
    stats = await run_in_threadpool(judge_live.queue_stats, db)
    return {**stats, **await judge_live.host_usage()}


@app.get("/api/submissions/{submission_id}/attempts")
def submission_attempts(submission_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    selected = db.get(Submission, submission_id)
    if not selected or not contests.submission_visible(db, selected, user, is_admin(user), can_view):
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nộp.")
    if selected.user_id != user.id and not is_admin(user):
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem các lần nộp này.")
    rows = db.scalars(select(Submission).where(Submission.user_id == selected.user_id,
        Submission.problem_id == selected.problem_id).order_by(Submission.attempt_no)).all()
    return [{"id": row.id, "attempt_no": row.attempt_no, "verdict": row.verdict,
             "score": row.score, "language": row.language, "created_at": row.created_at} for row in rows]


def require_judge_header(authorization: str | None = Header(default=None)):
    require_judge(authorization)


app.include_router(profile_extra.build_router(current_user, is_admin, can_view))
app.include_router(leaderboard.build_router(current_user, require_admin, can_view, is_admin))
app.include_router(contests.build_router(current_user, require_admin, can_view, is_admin))
app.include_router(learning.build_router(current_user, problem_visibility_filter, can_view))
app.include_router(runs.build_router(current_user, require_admin, can_view, is_admin))
app.include_router(blog.build_router(current_user, require_admin, can_view, is_admin))
app.include_router(discussion.build_router(current_user, require_admin, can_view, is_admin))


def close_failed_job(db: Session, job: Job, message: str = "Judge worker failed after 3 attempts.") -> None:
    job.status, job.locked_at = "FAILED", None
    if job.job_type == "run":
        runs.fail_run(db, job, retry=False)
        return
    if job.job_type == "generate":
        run = db.get(GenerationRun, job.generation_run_id) if job.generation_run_id else None
        if run:
            run.status, run.error, run.tests_json = "FAILED", message[:2000], "[]"
        return
    submission = db.get(Submission, job.submission_id) if job.submission_id else None
    if submission:
        submission.verdict, submission.score = "SE", 0
        submission.progress_phase = "DONE"
        record_daily_submission(db, submission, "SE", 0)
        refresh_problem_point_gains(db, submission.problem_id, submission.user_id)


@app.post("/api/internal/jobs/claim")
def claim_job(db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(minutes=5)
    eligible = or_(Job.status == "QUEUED", (Job.status == "RUNNING") & (Job.locked_at < stale_before))
    if db.bind.dialect.name == "sqlite":
        # Idle polling needs no write lock. Recheck eligibility under the
        # lock below since another judge can claim the same job meanwhile.
        if db.scalar(select(Job.id).where(eligible).limit(1)) is None:
            return {"job": None}
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    exhausted = db.scalar(select(Job).where(Job.attempts >= MAX_JOB_ATTEMPTS, eligible)
        .order_by(Job.id).limit(1))
    if exhausted:
        close_failed_job(db, exhausted)
        db.commit()
        if exhausted.submission_id:
            judge_live.notify(exhausted.submission_id)
        return {"job": None}
    job = db.scalar(select(Job).outerjoin(Submission, Job.submission_id == Submission.id).where(Job.attempts < MAX_JOB_ATTEMPTS, eligible)
                    .order_by(*judge_live.queue_order(now)).limit(1))
    if not job:
        db.commit()
        return {"job": None}
    job.status, job.locked_at = "RUNNING", now
    job.started_at, job.finished_at = now, None
    job.attempts += 1
    if job.job_type == "run":
        return runs.claim_run(db, job)
    if job.job_type == "generate":
        run = db.get(GenerationRun, job.generation_run_id)
        if not run:
            job.status = "DONE"
            db.commit()
            return {"job_id": job.id, "attempt": job.attempts, "job_type": "generate", "generation_run_id": None}
        problem = db.get(Problem, run.problem_id)
        reference = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == "reference"))
        generator = db.scalar(select(Generator).where(Generator.problem_id == problem.id))
        brute = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == "brute"))
        if not reference or not generator:
            db.commit()
            return {"job_id": job.id, "attempt": job.attempts, "job_type": "generate", "generation_run_id": run.id, "invalid": True}
        run.status = "RUNNING"
        db.commit()
        return {"job_id": job.id, "attempt": job.attempts, "job_type": "generate", "generation_run_id": run.id,
                "problem": {"slug": problem.slug, "title": problem.title, "statement_md": problem.statement_md,
                            "input_format": problem.input_format, "output_format": problem.output_format,
                            "constraints": problem.constraints, "time_limit_ms": problem.time_limit_ms,
                            "memory_limit_mb": problem.memory_limit_mb},
                "request": json.loads(run.request_json), "generator": {
                    "language": generator.language, "code": gzip.decompress(generator.code_gz).decode("utf-8"),
                    "params": json.loads(generator.params_json),
                    "validator_code": (gzip.decompress(generator.validator_code_gz).decode("utf-8")
                                       if generator.validator_code_gz else None)},
                "reference": {"language": reference.language, "code": gzip.decompress(reference.code_gz).decode("utf-8")},
                "brute": ({"language": brute.language, "code": gzip.decompress(brute.code_gz).decode("utf-8")}
                          if brute else None)}
    submission = db.get(Submission, job.submission_id)
    submission.verdict = "RUNNING"
    submission.progress_phase, submission.current_test = "COMPILING", 0
    submission.total_tests = len(submission.problem.testcases)
    db.commit()
    judge_live.notify(submission.id)
    problem = submission.problem
    return {"job_id": job.id, "attempt": job.attempts, "job_type": "submission", "submission_id": submission.id,
            "problem": {"slug": problem.slug, "time_limit_ms": problem.time_limit_ms,
                        "memory_limit_mb": problem.memory_limit_mb, "total_points": problem.total_points},
            "language": submission.language, "code": gzip.decompress(submission.code.code_gz).decode("utf-8"),
            "testcases": [{"idx": t.idx, "in_hash": t.in_hash, "out_hash": t.out_hash,
                           "weight": t.weight, "is_sample": t.is_sample}
                          for t in sorted(problem.testcases, key=lambda x: x.idx)]}


class JobAttempt(BaseModel):
    attempt: int


class GenerationReport(GenerationJobResult):
    attempt: int


class FailureReport(JobFailureInput):
    attempt: int


class ProgressReport(JobProgressInput):
    attempt: int


class SubmissionReport(JudgeResultInput):
    attempt: int


def running_job(db: Session, job_id: int, attempt: int) -> Job:
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    job = db.scalar(select(Job).where(Job.id == job_id).with_for_update())
    if not job or job.status != "RUNNING" or job.attempts != attempt:
        raise HTTPException(409, "Lượt chấm không còn hiệu lực.")
    return job


@app.post("/api/internal/jobs/{job_id}/generation-result")
def report_generation_result(job_id: int, data: GenerationReport,
                             db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    job = running_job(db, job_id, data.attempt)
    if job.job_type != "generate" or not job.generation_run_id:
        raise HTTPException(status_code=404, detail="Generation job không còn chạy.")
    run = db.get(GenerationRun, job.generation_run_id)
    if data.error:
        run.status, run.error, run.tests_json = "FAILED", data.error[:2000], "[]"
    elif not data.tests:
        run.status, run.error = "FAILED", "Generator không sinh testcase nào."
    else:
        for test in data.tests:
            if len(test.input.encode("utf-8")) + len(test.output.encode("utf-8")) > MAX_TESTCASE_BYTES:
                raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
        run.status, run.error = "DRAFT", ""
        run.tests_json = json.dumps([item.model_dump() for item in data.tests], ensure_ascii=False)
        run.warning = data.warning[:2000]
    job.status = "DONE"
    db.commit()
    return {"job_id": job.id, "run_id": run.id, "status": run.status}


@app.post("/api/internal/jobs/{job_id}/failure")
def report_job_failure(job_id: int, data: FailureReport, db: Session = Depends(get_db),
                       _judge=Depends(require_judge_header)):
    job = running_job(db, job_id, data.attempt)
    if job.attempts >= MAX_JOB_ATTEMPTS:
        close_failed_job(db, job, data.error or "Judge worker failed after 3 attempts.")
        status = "FAILED"
    else:
        job.status, job.locked_at = "QUEUED", None
        if job.job_type == "run":
            runs.fail_run(db, job, retry=True)
        status = "RETRYING"
    db.commit()
    if job.submission_id:
        judge_live.notify(job.submission_id)
    return {"job_id": job.id, "attempts": job.attempts, "status": status}


@app.get("/api/internal/testcases/{digest}")
def download_testcase(digest: str, _judge=Depends(require_judge_header)):
    content = get_object(digest)
    if content is None:
        raise HTTPException(status_code=404, detail="Testcase object not found")
    return Response(content=content, media_type="application/octet-stream", headers={"ETag": f'"{digest}"'})


def store_test_result(db: Session, submission_id: int, item, is_sample: bool, existing=None):
    row = existing.get(item.test_idx) if existing is not None else db.scalar(select(SubmissionResult).where(
        SubmissionResult.submission_id == submission_id, SubmissionResult.test_idx == item.test_idx))
    if row is None:
        row = SubmissionResult(submission_id=submission_id, test_idx=item.test_idx)
        db.add(row)
    row.verdict, row.time_ms, row.memory_kb = item.verdict, item.time_ms, item.memory_kb
    row.log = item.log[:4096] if is_sample or item.verdict == "CE" else ""
    row.sample_input = item.sample_input if is_sample else None
    row.sample_expected = item.sample_expected if is_sample else None
    row.sample_actual = item.sample_actual if is_sample else None
    row.sample_truncated = bool(item.sample_truncated) if is_sample else False
    return row


@app.post("/api/internal/jobs/{job_id}/progress")
def report_progress(job_id: int, data: ProgressReport, db: Session = Depends(get_db),
                    _judge=Depends(require_judge_header)):
    job = running_job(db, job_id, data.attempt)
    if job.job_type != "submission" or not job.submission_id:
        raise HTTPException(status_code=404, detail="Running submission job not found")
    submission = db.get(Submission, job.submission_id)
    submission.progress_phase = data.phase
    submission.current_test = min(data.current_test, submission.total_tests)
    if data.test_result:
        item = data.test_result
        testcase = db.scalar(select(Testcase).where(
            Testcase.problem_id == submission.problem_id, Testcase.idx == item.test_idx))
        if not testcase:
            raise HTTPException(status_code=422, detail="Unknown testcase index")
        store_test_result(db, submission.id, item, testcase.is_sample)
        db.flush()
        submission.passed_tests = db.scalar(select(func.count(SubmissionResult.id)).where(
            SubmissionResult.submission_id == submission.id, SubmissionResult.verdict == "AC")) or 0
    db.commit()
    judge_live.notify(submission.id)
    return {"job_id": job.id, "submission_id": submission.id, "phase": submission.progress_phase,
            "current_test": submission.current_test, "total_tests": submission.total_tests}


@app.post("/api/internal/jobs/{job_id}/result")
def report_result(job_id: int, data: SubmissionReport, db: Session = Depends(get_db),
                  _judge=Depends(require_judge_header)):
    job = running_job(db, job_id, data.attempt)
    if job.job_type != "submission":
        raise HTTPException(409, "Đây không phải tác vụ chấm bài.")
    submission = db.get(Submission, job.submission_id)
    if len(data.results) > 10000:
        raise HTTPException(status_code=413, detail="Too many test results")
    testcases = {test.idx: test for test in db.scalars(select(Testcase).where(Testcase.problem_id == submission.problem_id)).all()}
    valid_indices = set(testcases)
    supplied_indices = [item.test_idx for item in data.results]
    if len(set(supplied_indices)) != len(supplied_indices) or any(idx not in valid_indices for idx in supplied_indices):
        raise HTTPException(status_code=422, detail="Test results contain duplicate or unknown test indices")
    if set(supplied_indices) != valid_indices:
        raise HTTPException(status_code=422, detail="Judge result must include every testcase")
    existing = {row.test_idx: row for row in submission.results}
    weighted = submission.problem.weighted_scoring
    if submission.contest_id:
        weighted = weighted and db.get(contests.Contest, submission.contest_id).rule == "ioi"
    elif weighted:
        virtual_rule = db.scalar(select(contests.Contest.rule).select_from(VirtualEntry)
            .join(VirtualSession).join(contests.Contest).where(VirtualEntry.submission_id == submission.id))
        weighted = virtual_rule != "icpc"
    weight_sum = sum(t.weight for t in testcases.values())
    earned = 0.0
    for item in data.results:
        test = testcases[item.test_idx]
        row = store_test_result(db, submission.id, item, test.is_sample, existing)
        row.max_score = submission.problem.total_points * test.weight / weight_sum if weighted and weight_sum else None
        if item.verdict == "AC":
            earned += row.max_score or 0
    verdicts = [item.verdict for item in data.results]
    priority = ("CE", "RE", "TLE", "MLE", "OLE", "WA")
    verdict = "AC" if verdicts and all(item == "AC" for item in verdicts) else next(
        (item for item in priority if item in verdicts), "WA")
    passed = sum(item == "AC" for item in verdicts)
    score = submission.problem.total_points if verdict == "AC" else round(earned, 6)
    record_daily_submission(db, submission, verdict, score)
    submission.verdict, submission.score = verdict, score
    submission.passed_tests = passed
    db.flush()
    previous_first = db.scalars(select(Submission).where(
        Submission.problem_id == submission.problem_id, Submission.is_first_ac.is_(True)
    )).all()
    for row in previous_first:
        row.is_first_ac = False
    first_ac = db.scalar(select(Submission).where(
        Submission.problem_id == submission.problem_id, Submission.verdict == "AC"
    ).order_by(Submission.created_at, Submission.id).limit(1))
    if first_ac:
        first_ac.is_first_ac = True
    refresh_problem_point_gains(db, submission.problem_id, submission.user_id)
    submission.time_ms, submission.memory_kb = data.time_ms, data.memory_kb
    submission.progress_phase, submission.current_test = "DONE", submission.total_tests
    job.status = "DONE"
    job.finished_at = datetime.now(timezone.utc)
    db.commit()
    judge_live.notify(submission.id)
    if submission.contest_id:
        contest_scores.invalidate()
    return {"job_id": job.id, "submission_id": submission.id, "verdict": submission.verdict,
            "passed_tests": submission.passed_tests, "total_tests": submission.total_tests,
            "is_first_ac": submission.is_first_ac}


@app.post("/api/internal/jobs/{job_id}/heartbeat")
def heartbeat_job(job_id: int, data: JobAttempt, db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    job = running_job(db, job_id, data.attempt)
    job.locked_at = datetime.now(timezone.utc)
    db.commit()
    return {"job_id": job.id, "lease_until": job.locked_at + timedelta(minutes=5)}


@app.get("/api/internal/jobs/{job_id}")
def read_internal_job(job_id: int, db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"id": job.id, "submission_id": job.submission_id, "status": job.status, "locked_at": job.locked_at}

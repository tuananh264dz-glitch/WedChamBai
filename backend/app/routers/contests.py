from datetime import datetime, timezone
import re
from threading import Lock
from contextlib import contextmanager
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app import contest_scores, rating, analysis
from app.contest_models import VirtualSession, VirtualEntry
from app.routers import leaderboard
from app.contest_models import Contest, ContestProblem as CP, Participant
from app.database import get_db
from app.models import Group, GroupMember, Problem, Submission, User, utcnow


class ProblemLink(BaseModel):
    problem_id: int
    label: str
    position: int | None = None


class ContestInput(BaseModel):
    slug: str | None = None
    title: str | None = None
    description_md: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    freeze_at: datetime | None = None
    rule: Literal["icpc", "ioi"] | None = None
    group_id: int | None = None
    hide_problems: bool | None = None
    problems: list[ProblemLink] | None = None


def utc(value):
    if value is None:
        return None
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


# SQLite retries competing writers with increasing sleeps. Queue bursts in
# this API process first, retaining BEGIN IMMEDIATE for database correctness.
_writer = Lock()


@contextmanager
def admission_queue(db):
    if db.bind.dialect.name != "sqlite":
        yield
        return
    with _writer:
        try:
            yield
        finally:
            # Release the SQLite write lock even on validation errors.
            if db.in_transaction():
                db.rollback()


def lock(db):
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


def scope(user):
    groups = select(GroupMember.group_id).where(GroupMember.user_id == user.id)
    return or_(Contest.group_id.is_(None), Contest.group_id.in_(groups))


def find(db, slug, user, admin):
    query = select(Contest).where(Contest.slug == slug)
    c = db.scalar(query if admin else query.where(scope(user)))
    if not c:
        raise HTTPException(404, "Không tìm thấy kỳ thi.")
    return c


def require_access(db, c, user, admin):
    if not admin and (utcnow() < utc(c.start_at) or not db.get(Participant, (c.id, user.id))):
        raise HTTPException(403, "Bạn cần đăng ký và đợi kỳ thi bắt đầu để xem đề.")


def problem_access(db, slug, problem, user, admin, submitting=False):
    c = find(db, slug, user, admin)
    if submitting:
        if not utc(c.start_at) <= utcnow() < utc(c.end_at):
            raise HTTPException(403, "Kỳ thi chưa bắt đầu hoặc đã kết thúc.")
        require_access(db, c, user, False)
    else:
        require_access(db, c, user, admin)
    if not db.get(CP, (c.id, problem.id)):
        raise HTTPException(403, "Bài tập không thuộc kỳ thi này.")
    return c.id


def session_for(db, c, user):
    return db.scalar(select(VirtualSession).where(VirtualSession.contest_id == c.id,
                                                 VirtualSession.user_id == user.id))


def virtual_submission(db, slug, problem, user, admin):
    c = find(db, slug, user, admin)
    session = session_for(db, c, user)
    now = utcnow()
    if not session or now < utc(c.end_at) or not utc(session.start_at) <= now < utc(session.end_at):
        raise HTTPException(403, "Lượt thi ảo chưa bắt đầu hoặc đã hết giờ.")
    if not db.get(CP, (c.id, problem.id)):
        raise HTTPException(403, "Bài không thuộc kỳ thi này.")
    return session


def released():
    return or_(Submission.contest_id.is_(None),
               Submission.contest_id.in_(select(Contest.id).where(Contest.end_at <= utcnow())))


def submission_visible(db, s, user, admin, can_view):
    if admin:
        return True
    if s.contest_id:
        if s.user_id == user.id:
            return True
        if utcnow() < utc(db.get(Contest, s.contest_id).end_at):
            return False
    return can_view(user, s.problem, db)


def frozen(c, now):
    return bool(c.freeze_at and not c.unfrozen and now >= utc(c.freeze_at))


def info(c, registered, now):
    return {"id": c.id, "slug": c.slug, "title": c.title, "description_md": c.description_md,
            "start_at": utc(c.start_at), "end_at": utc(c.end_at), "freeze_at": utc(c.freeze_at),
            "group_id": c.group_id, "rule": c.rule, "owner_id": c.owner_id, "finalized": c.finalized,
            "hide_problems": c.hide_problems, "unfrozen": c.unfrozen, "frozen": frozen(c, now),
            "registered": registered, "server_now": now}


def publish_times(db, ids):
    if ids:
        latest = select(func.max(Contest.end_at)).join(CP, CP.contest_id == Contest.id).where(
            CP.problem_id == Problem.id, Contest.hide_problems.is_(True)).correlate(Problem).scalar_subquery()
        db.execute(update(Problem).where(Problem.id.in_(ids)).values(available_from=latest)
                   .execution_options(synchronize_session=False))


def links(db, cid):
    rows = db.execute(select(CP.problem_id, CP.label, CP.position, Problem.slug, Problem.title)
        .join(Problem, Problem.id == CP.problem_id).where(CP.contest_id == cid).order_by(CP.position))
    return [dict(r._mapping) for r in rows]


def save(db, c, data):
    was_hidden = bool(c.hide_problems)
    old_freeze = utc(c.freeze_at)
    for name, value in data.model_dump(exclude_unset=True, exclude={"problems"}).items():
        if value is None and name not in ("freeze_at", "group_id"):
            raise HTTPException(422, "Thiếu thông tin kỳ thi.")
        setattr(c, name, utc(value) if name.endswith("_at") else value)
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", c.slug or "") or not (c.title or "").strip():
        raise HTTPException(422, "Nhập tên kỳ thi và mã chỉ gồm chữ không dấu, số, gạch ngang hoặc gạch dưới.")
    if not c.start_at or not c.end_at or utc(c.start_at) >= utc(c.end_at):
        raise HTTPException(422, "Giờ kết thúc phải sau giờ bắt đầu.")
    if c.freeze_at and not utc(c.start_at) <= utc(c.freeze_at) < utc(c.end_at):
        raise HTTPException(422, "Giờ đóng băng phải nằm trong thời gian thi.")
    if utc(c.freeze_at) != old_freeze:
        c.unfrozen = False
    if c.group_id is not None and not db.get(Group, c.group_id):
        raise HTTPException(422, "Nhóm không tồn tại.")
    if db.scalar(select(Contest.id).where(Contest.slug == c.slug, Contest.id != c.id)):
        raise HTTPException(409, "Mã kỳ thi đã tồn tại.")
    db.add(c)
    db.flush()
    old = set(db.scalars(select(CP.problem_id).where(CP.contest_id == c.id)))
    ids = old
    if data.problems is not None:
        entries = data.problems
        ids = {e.problem_id for e in entries}
        labels = [e.label.strip().upper() for e in entries]
        positions = [e.position if e.position is not None else i for i, e in enumerate(entries)]
        if len(ids) != len(entries) or not all(labels) or len(set(labels)) != len(entries) or len(set(positions)) != len(entries):
            raise HTTPException(422, "Bài, nhãn và vị trí phải riêng biệt, nhãn không được trống.")
        if ids and len(db.scalars(select(Problem.id).where(Problem.id.in_(ids))).all()) != len(ids):
            raise HTTPException(422, "Bài tập không tồn tại.")
        if old - ids and db.scalar(select(Submission.id).where(Submission.contest_id == c.id,
                Submission.problem_id.in_(old - ids)).limit(1)):
            raise HTTPException(409, "Không thể bỏ bài đã có bài nộp trong kỳ thi.")
        db.execute(delete(CP).where(CP.contest_id == c.id))
        db.add_all([CP(contest_id=c.id, problem_id=e.problem_id, label=label, position=pos)
                    for e, label, pos in zip(entries, labels, positions)])
        db.flush()
    if was_hidden or c.hide_problems:
        publish_times(db, old | ids)
    db.commit()
    contest_scores.invalidate()
    return {"slug": c.slug, "id": c.id}


def build_router(current_user, require_admin, can_view, is_admin):
    router = APIRouter(prefix="/api/contests")

    @router.get("")
    def listing(status: Literal["running", "upcoming", "ended"] | None = None,
                q: str = Query("", max_length=150), public_only: bool = False,
                page: int = Query(1, ge=1), db: Session = Depends(get_db), user: User = Depends(current_user)):
        now = utcnow()
        participant_count = (select(func.count()).select_from(Participant)
            .where(Participant.contest_id == Contest.id).correlate(Contest).scalar_subquery())
        query = select(Contest, Participant.user_id, participant_count, Group.name).outerjoin(
            Group, Group.id == Contest.group_id).outerjoin(Participant,
            (Participant.contest_id == Contest.id) & (Participant.user_id == user.id))
        if not is_admin(user):
            query = query.where(scope(user))
        if public_only:
            query = query.where(Contest.group_id.is_(None))
        if q.strip():
            query = query.where(Contest.title.icontains(q.strip(), autoescape=True))
        if status == "running":
            query = query.where(Contest.start_at <= now, Contest.end_at > now)
        elif status == "upcoming":
            query = query.where(Contest.start_at > now)
        elif status == "ended":
            query = query.where(Contest.end_at <= now)
        order = Contest.start_at.asc() if status == "upcoming" else Contest.start_at.desc()
        total = db.scalar(select(func.count()).select_from(query.with_only_columns(Contest.id, maintain_column_froms=True).subquery()))
        rows = db.execute(query.order_by(order, Contest.id).offset((page-1)*20).limit(20)).all()
        return {"items": [{**info(c, uid is not None, now), "participants": count, "group_name": name}
                          for c, uid, count, name in rows], "total": total, "more": page * 20 < total}

    @router.post("", status_code=201)
    def create(data: ContestInput, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        return save(db, Contest(owner_id=user.id, rule="icpc"), data)

    @router.get("/{slug}")
    def detail(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        c = find(db, slug, user, is_admin(user))
        return info(c, bool(db.get(Participant, (c.id, user.id))), utcnow())

    @router.patch("/{slug}")
    def edit(slug: str, data: ContestInput, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        return save(db, find(db, slug, user, True), data)

    @router.delete("/{slug}", status_code=204)
    def remove(slug: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        c = find(db, slug, user, True)
        ids = list(db.scalars(select(CP.problem_id).where(CP.contest_id == c.id)))
        if db.scalar(select(Submission.id).where(Submission.contest_id == c.id).limit(1)) and utcnow() < utc(c.end_at):
            raise HTTPException(409, "Chờ kỳ thi kết thúc trước khi xóa kỳ thi có bài nộp.")
        db.execute(update(Submission).where(Submission.contest_id == c.id).values(contest_id=None))
        db.execute(delete(CP).where(CP.contest_id == c.id))
        db.execute(delete(Participant).where(Participant.contest_id == c.id))
        if c.hide_problems:
            publish_times(db, ids)
        db.delete(c)
        db.commit()
        contest_scores.invalidate()

    @router.post("/{slug}/register")
    def register(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        with admission_queue(db):
            lock(db)
            c = find(db, slug, user, is_admin(user))
            if utcnow() >= utc(c.end_at):
                raise HTTPException(403, "Kỳ thi đã kết thúc.")
            if not db.get(Participant, (c.id, user.id)):
                db.add(Participant(contest_id=c.id, user_id=user.id))
                db.commit()
                contest_scores.invalidate()
            return {"registered": True}

    @router.get("/{slug}/problems")
    def problems(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        admin = is_admin(user)
        c = find(db, slug, user, admin)
        require_access(db, c, user, admin)
        attempts = (select(Submission.problem_id, func.count().label("attempts"),
                           func.count().filter(Submission.verdict == "AC").label("accepted"))
                    .where(Submission.contest_id == c.id, Submission.user_id == user.id)
                    .group_by(Submission.problem_id).subquery())
        rows = db.execute(select(CP.problem_id, CP.label, CP.position, Problem.slug, Problem.title,
                                 Problem.total_points, attempts.c.attempts, attempts.c.accepted)
            .join(Problem, Problem.id == CP.problem_id)
            .outerjoin(attempts, attempts.c.problem_id == CP.problem_id)
            .where(CP.contest_id == c.id).order_by(CP.position))
        return [dict(row._mapping) for row in rows]

    @router.post("/{slug}/problems")
    def add_problem(slug: str, data: ProblemLink, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        c = find(db, slug, user, True)
        entries = [ProblemLink(**row) for row in links(db, c.id)]
        if data.position is None:
            data.position = max((e.position for e in entries), default=-1) + 1
        return save(db, c, ContestInput(problems=[*entries, data]))

    @router.delete("/{slug}/problems/{problem_id}")
    def remove_problem(slug: str, problem_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        c = find(db, slug, user, True)
        return save(db, c, ContestInput(problems=[ProblemLink(**row) for row in links(db, c.id)
                                                 if row["problem_id"] != problem_id]))

    @router.post("/{slug}/rejudge")
    def rejudge(slug: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        c = find(db, slug, user, True)
        if c.finalized:
            raise HTTPException(409, "Không thể chấm lại kỳ thi đã chốt rating.")
        return contest_scores.requeue(db, Submission.contest_id == c.id)

    @router.post("/{slug}/finalize")
    def finalize(slug: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        c = find(db, slug, user, True)
        if utcnow() < utc(c.end_at):
            raise HTTPException(409, "Chỉ được chốt rating sau khi kỳ thi kết thúc.")
        result = rating.finalize(db, c)
        leaderboard.invalidate()
        return result

    @router.post("/{slug}/unfreeze")
    def unfreeze(slug: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        lock(db)
        c = find(db, slug, user, True)
        c.unfrozen = True
        db.commit()
        contest_scores.invalidate()
        return {"unfrozen": True}

    @router.get("/{slug}/scoreboard")
    def board(slug: str, page: int = Query(1, ge=1), q: str = Query("", max_length=120), db: Session = Depends(get_db), user: User = Depends(current_user)):
        admin = is_admin(user)
        c = find(db, slug, user, admin)
        now = utcnow()
        if not admin and now < utc(c.start_at):
            raise HTTPException(403, "Kỳ thi chưa bắt đầu.")
        hidden = frozen(c, now) and not admin
        problems, rows = contest_scores.standings(db, c, utc(c.freeze_at) if hidden else None)
        if term := q.strip().casefold():
            rows = [row for row in rows if term in row["username"].casefold()]
        return {"problems": problems, "rows": rows[(page-1)*50:page*50], "more": len(rows) > page*50,
                "frozen": hidden, "rule": c.rule}

    @router.post("/{slug}/virtual")
    def start_virtual(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        lock(db)
        c = find(db, slug, user, is_admin(user))
        now = utcnow()
        if now < utc(c.end_at):
            raise HTTPException(403, "Chỉ thi ảo sau khi kỳ thi chính thức kết thúc.")
        session = session_for(db, c, user)
        if not session:
            tasks = db.scalars(select(Problem).join(CP).where(CP.contest_id == c.id)).all()
            if not tasks or not all(can_view(user, task, db) for task in tasks):
                raise HTTPException(403, "Cần có quyền luyện tập tất cả bài trong kỳ thi.")
            session = VirtualSession(contest_id=c.id, user_id=user.id, start_at=now,
                                     end_at=now + (utc(c.end_at) - utc(c.start_at)))
            db.add(session)
            db.commit()
        return {"end_at": utc(session.end_at)}

    @router.get("/{slug}/virtual")
    def virtual_board(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        c = find(db, slug, user, is_admin(user))
        now = utcnow()
        if now < utc(c.end_at):
            raise HTTPException(403, "Kỳ thi chính thức chưa kết thúc.")
        session = session_for(db, c, user)
        tasks, entries, rows = [], [], []
        if session:
            for link, task in db.execute(select(CP, Problem).join(Problem).where(
                    CP.contest_id == c.id).order_by(CP.position)):
                if can_view(user, task, db):
                    tasks.append(dict(label=link.label, slug=task.slug, title=task.title, id=task.id))
            entries = [dict(r._mapping) for r in db.execute(select(Submission.id, Submission.problem_id,
                Submission.verdict, Submission.score).join(VirtualEntry).where(
                VirtualEntry.session_id == session.id).order_by(Submission.id.desc()).limit(100))]
            _, rows = contest_scores.compute_standings(db, c, None, virtual=True)
            rows = [dict(rank=r["rank"], username=r["username"], score=r["score"], solved=r["solved"],
                         penalty=r["penalty"]) for i, r in enumerate(rows)
                    if i < 50 or r["username"] == user.username]
        return dict(end_at=utc(session.end_at) if session else None, server_now=now,
                    tasks=tasks, entries=entries, rows=rows)

    @router.get("/{slug}/similarity/{problem_id}")
    def similarity(slug: str, problem_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
        c = find(db, slug, user, True)
        if not db.get(CP, (c.id, problem_id)):
            raise HTTPException(404, "Không tìm thấy bài thi.")
        return analysis.review(db, c.id, problem_id)

    return router

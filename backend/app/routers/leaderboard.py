from datetime import timedelta
from threading import Lock
from time import monotonic
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import DailyStat, GroupMember, Problem, Submission, User, utcnow
from app.rating import latest_ratings, rating_ranks

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_cache = {}
_lock = Lock()
_version = 0


def invalidate():
    global _version
    with _lock:
        _version += 1
        _cache.clear()


def points_totals(group_id=None):
    visibility = Problem.visibility == "public"
    if group_id is not None:
        visibility = or_(visibility, (Problem.visibility == "group") & (Problem.group_id == group_id))
    best = select(Submission.user_id, Submission.problem_id, func.max(Submission.score).label("score")).join(
        Problem, Problem.id == Submission.problem_id).where(
        Submission.verdict == "AC", visibility,
        or_(Problem.available_from.is_(None), Problem.available_from <= utcnow())
    ).group_by(Submission.user_id, Submission.problem_id).subquery()
    return select(best.c.user_id, func.round(func.sum(best.c.score), 2).label("value"),
                  func.count().label("solved")).group_by(best.c.user_id).subquery()


def ranked_rows(scope, group_id, today):
    if scope == "rating":
        ranks = rating_ranks(group_id)
        return select(ranks.c.user_id, ranks.c.rating.label("value"), ranks.c.rank).subquery()
    if scope == "points":
        totals = points_totals(group_id)
    else:
        start = today.replace(day=1) if scope == "month" else today - timedelta(days=today.weekday())
        totals = select(DailyStat.user_id, func.round(func.sum(DailyStat.points_gained), 2).label("value")).where(
            DailyStat.date.between(start, today)).group_by(DailyStat.user_id).subquery()
    value = func.coalesce(totals.c.value, 0)
    ranked = select(User.id.label("user_id"), value.label("value"),
                    func.rank().over(order_by=value.desc()).label("rank")).outerjoin(totals, totals.c.user_id == User.id)
    if group_id is not None:
        ranked = ranked.where(User.id.in_(select(GroupMember.user_id).where(GroupMember.group_id == group_id)))
    return ranked.subquery()


def load_page(db, scope, group_id, page, limit, viewer, today):
    ranks = ranked_rows(scope, group_id, today)
    numbered = select(ranks, func.row_number().over(order_by=(ranks.c.rank, ranks.c.user_id)).label("num"),
                      func.count().over().label("total")).subquery()
    start = (page - 1) * limit
    query = select(numbered, User.username, User.display_name, User.avatar_name).join(
        User, User.id == numbered.c.user_id).where(or_(
        numbered.c.num.between(start + 1, start + limit), numbered.c.user_id == viewer))
    if scope == "rating":
        query = query.add_columns(numbered.c.value.label("rating"))
    else:
        latest = latest_ratings()
        query = query.outerjoin(latest, latest.c.user_id == User.id).add_columns(latest.c.rating)
    items, me, total = [], None, 0
    for row in db.execute(query.order_by(numbered.c.num)):
        total = row.total
        item = {"rank": row.rank, "username": row.username, "display_name": row.display_name or row.username,
                "avatar_url": f"/api/assets/avatars/{row.avatar_name}" if row.avatar_name else None,
                "rating": row.rating, "value": row.value}
        if row.user_id == viewer:
            me = item
        if start < row.num <= start + limit:
            items.append(item)
    if not total and page > 1:
        total = db.scalar(select(func.count()).select_from(ranks))
    return {"items": items, "me": me, "page": page, "limit": limit, "total": total}


def build_router(current_user, require_admin, can_view, is_admin):
    router = APIRouter()

    @router.get("/api/leaderboard")
    def leaderboard(scope: Literal["rating", "points", "month", "week"] = "rating",
                    group_id: int | None = None, page: int = Query(1, ge=1), limit: int = Query(50, ge=1, le=100),
                    db: Session = Depends(get_db), user: User = Depends(current_user)):
        if group_id is not None and not is_admin(user) and not db.get(GroupMember, (group_id, user.id)):
            raise HTTPException(403, "Bạn không phải thành viên của nhóm này.")
        today = utcnow().astimezone(TZ).date()
        key = (db.get_bind(), scope, group_id, page, limit, user.id, today)
        now = monotonic()
        with _lock:
            version = _version
            cached = _cache.get(key)
            if cached and cached[0] > now:
                return cached[1]
        result = load_page(db, scope, group_id, page, limit, user.id, today)
        with _lock:
            if version == _version:
                if len(_cache) >= 256:
                    _cache.pop(next(iter(_cache)))
                _cache[key] = (now + 60, result)
        return result

    return router

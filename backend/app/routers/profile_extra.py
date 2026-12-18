import json
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, delete, func, inspect, literal, or_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base, engine, get_db
from app.discussion_models import BlogPost, Comment
from app.models import GroupMember, Problem, RatingHistory, Submission, User, utcnow
from app.rating import latest_ratings
from app.routers.contests import released

COUNTRIES = frozenset("AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split())
_active = {}
PRESENCE_SECONDS = 90
_tags = {}
_lock = Lock()
_tables = set()
_rating_fields = {"rank", "delta", "contest_id"}


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (CheckConstraint("follower_id <> followee_id"),)
    follower_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    followee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


@asynccontextmanager
async def lifespan(_app):
    global _tables, _rating_fields
    schema = inspect(engine)
    _tables = set(schema.get_table_names())
    if "rating_history" in _tables:
        _rating_fields = {col["name"] for col in schema.get_columns("rating_history")}
    yield


def touch(db, user):
    # Only foreground activity counts. Background API polling must not extend it.
    now = utcnow()
    key = (db.get_bind(), user.id, user.token_version)
    tick = monotonic()
    with _lock:
        if len(_active) >= 1024:
            for old in [k for k, (expires, _) in _active.items() if expires <= tick]:
                del _active[old]
        _active[key] = (tick + PRESENCE_SECONDS, now)
    last = user.last_active_at
    if not last or now - last.replace(tzinfo=timezone.utc) >= timedelta(minutes=1):
        user.last_active_at = now
        db.commit()


def presence_snapshot(db):
    bind = db.get_bind()
    rows = db.execute(select(User.id, User.username, User.display_name,
                             User.last_active_at, User.token_version)).all()
    with _lock:
        activity = _active.copy()
    tick = monotonic()
    items = []
    for uid, name, display, last, version in rows:
        expires, seen = activity.get((bind, uid, version), (0, None))
        items.append({"username": name, "display_name": display or name,
                      "online": expires > tick,
                      "last_active_at": seen or (last.replace(tzinfo=timezone.utc) if last else None)})
    return items


def update_fields(user, data):
    for field in ("country", "school", "organization"):
        if field not in data.model_fields_set:
            continue
        value = (getattr(data, field) or "").strip()
        if field == "country" and value and value not in COUNTRIES:
            raise HTTPException(422, "Mã quốc gia phải gồm hai chữ cái in hoa theo ISO 3166-1.")
        if len(value) > 120:
            raise HTTPException(422, "Tên trường và tổ chức không được vượt quá 120 ký tự.")
        setattr(user, field, value or None)


def fields(user):
    return {"country": user.country, "school": user.school, "organization": user.organization}


def extras(db, user, viewer):
    followers, following, is_following = db.execute(select(
        select(func.count()).select_from(Follow).where(Follow.followee_id == user.id).scalar_subquery(),
        select(func.count()).select_from(Follow).where(Follow.follower_id == user.id).scalar_subquery(),
        select(Follow.follower_id).where(Follow.follower_id == viewer.id, Follow.followee_id == user.id).exists()
    )).one()
    blogs = comments = score = 0
    if "blog_posts" in _tables:
        blogs, score = db.execute(select(func.count(BlogPost.id), func.coalesce(func.sum(BlogPost.score), 0))
            .where(BlogPost.author_id == user.id, BlogPost.published.is_(True))).one()
    if "comments" in _tables:
        comments = db.scalar(select(func.count(Comment.id)).where(Comment.user_id == user.id, Comment.deleted.is_(False)))
    return {**fields(user), "created_at": user.created_at, "last_active_at": user.last_active_at,
            "followers_count": followers, "following_count": following, "is_following": is_following,
            "blogs_count": blogs, "contribution": {"blogs": blogs, "comments": comments, "blog_score": score}}


def history(db, uid):
    optional = [getattr(RatingHistory, name) if name in _rating_fields else literal(None).label(name)
                for name in ("rank", "delta", "contest_id")]
    return db.execute(select(RatingHistory.contest_name, RatingHistory.rating, RatingHistory.created_at, *optional)
        .where(RatingHistory.user_id == uid).order_by(RatingHistory.created_at, RatingHistory.id)).all()


def visible(user, admin, groups=None):
    if admin:
        return True
    if groups is None:
        groups = select(GroupMember.group_id).where(GroupMember.user_id == user.id)
    available = or_(Problem.available_from.is_(None), Problem.available_from <= utcnow())
    return or_(Problem.owner_id == user.id, available & or_(Problem.visibility == "public",
               (Problem.visibility == "group") & Problem.group_id.in_(groups)))


def invalidate_tags():
    with _lock:
        _tags.clear()


def totals(db, key, condition):
    now = monotonic()
    with _lock:
        entry = _tags.get(key)
        if entry and entry[0] > now:
            return entry[1]
    tags = Counter()
    for raw in db.scalars(select(Problem.tags_json).where(condition)):
        tags.update(set(json.loads(raw)))
    with _lock:
        if len(_tags) >= 256:
            _tags.pop(next(iter(_tags)))
        _tags[key] = (now + 300, dict(tags))
    return dict(tags)


def find_id(db, username):
    uid = db.scalar(select(User.id).where(User.username == username))
    if uid is None:
        raise HTTPException(404, "Không tìm thấy người dùng.")
    return uid


def build_router(current_user, is_admin, can_view):
    router = APIRouter(lifespan=lifespan)

    @router.get("/api/profile/{username}/solved")
    def solved(username: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        uid = find_id(db, username)
        admin = is_admin(user)
        groups = () if admin else tuple(db.scalars(select(GroupMember.group_id).where(
            GroupMember.user_id == user.id).order_by(GroupMember.group_id)))
        condition = visible(user, admin, groups)
        query = select(Problem.slug, Problem.title, Problem.difficulty, Problem.tags_json,
            func.min(Submission.created_at).label("first_ac_at")).join(Submission, Submission.problem_id == Problem.id).where(
            Submission.user_id == uid, Submission.verdict == "AC", condition)
        if not admin and user.id != uid:
            query = query.where(released())
        rows = db.execute(query.group_by(Problem.id).order_by(func.min(Submission.created_at).desc(), Problem.id))
        items = [{"slug": r.slug, "title": r.title, "difficulty": r.difficulty,
                  "tags": list(dict.fromkeys(json.loads(r.tags_json))), "first_ac_at": r.first_ac_at} for r in rows]
        return {"items": items, "tag_totals": totals(db, (db.get_bind(), user.id, admin, groups), condition)}

    def change(db, user, username, add):
        uid = find_id(db, username)
        if uid == user.id:
            raise HTTPException(400, "Bạn không thể tự theo dõi mình.")
        if add:
            db.execute(insert(Follow).values(follower_id=user.id, followee_id=uid).on_conflict_do_nothing())
        else:
            db.execute(delete(Follow).where(Follow.follower_id == user.id, Follow.followee_id == uid))
        db.commit()
        count = db.scalar(select(func.count()).select_from(Follow).where(Follow.followee_id == uid))
        return {"is_following": add, "followers_count": count}

    @router.post("/api/users/{username}/follow")
    def follow(username: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return change(db, user, username, True)

    @router.delete("/api/users/{username}/follow")
    def unfollow(username: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return change(db, user, username, False)

    def people(db, username, page, followers):
        uid = find_id(db, username)
        own, other = (Follow.followee_id, Follow.follower_id) if followers else (Follow.follower_id, Follow.followee_id)
        ratings = latest_ratings()
        rows = db.execute(select(User.username, User.display_name, User.avatar_name, ratings.c.rating)
            .join(Follow, other == User.id).outerjoin(ratings, ratings.c.user_id == User.id)
            .where(own == uid).order_by(Follow.created_at.desc(), User.id).offset((page-1)*20).limit(21)).all()
        return {"items": [{"username": r.username, "display_name": r.display_name or r.username,
                           "avatar_url": f"/api/assets/avatars/{r.avatar_name}" if r.avatar_name else None,
                           "rating": r.rating} for r in rows[:20]], "more": len(rows) > 20}

    @router.get("/api/users/{username}/followers")
    def followers(username: str, page: int = Query(1, ge=1), db: Session = Depends(get_db), user: User = Depends(current_user)):
        return people(db, username, page, True)

    @router.get("/api/users/{username}/following")
    def following(username: str, page: int = Query(1, ge=1), db: Session = Depends(get_db), user: User = Depends(current_user)):
        return people(db, username, page, False)

    return router

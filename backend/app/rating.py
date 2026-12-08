from collections import Counter
from functools import lru_cache
from itertools import groupby
from math import floor, sqrt

from fastapi import HTTPException
from sqlalchemy import func, select

from app import contest_scores
from app.models import RatingHistory, Submission, User, utcnow


def latest_ratings():
    history = select(RatingHistory.user_id, RatingHistory.rating, func.row_number().over(
        partition_by=RatingHistory.user_id,
        order_by=(RatingHistory.created_at.desc(), RatingHistory.id.desc())
    ).label("position")).subquery()
    return select(history.c.user_id, history.c.rating).where(history.c.position == 1).subquery()


def rating_ranks(group_id=None):
    from app.models import GroupMember

    latest = latest_ratings()
    query = select(latest.c.user_id, latest.c.rating, func.rank().over(order_by=latest.c.rating.desc()).label("rank"))
    if group_id is not None:
        query = query.where(latest.c.user_id.in_(select(GroupMember.user_id).where(GroupMember.group_id == group_id)))
    return query.subquery()


def changes(ratings, ranks):
    if len(ratings) < 2:
        return [0] * len(ratings)
    counts = Counter(ratings)

    def probability(r, opponent):
        return 1 / (1 + 10 ** ((r - opponent) / 400))

    @lru_cache(maxsize=8192)
    def field_seed(r):
        return 1 + sum(n * probability(r, other) for other, n in counts.items())

    raw = []
    for own, rank in zip(ratings, ranks):
        target = sqrt((field_seed(own) - 0.5) * rank)
        low, high = 0.0, 4000.0
        for _ in range(26):
            mid = (low + high) / 2
            if field_seed(mid) - probability(mid, own) > target:
                low = mid
            else:
                high = mid
        raw.append(((low + high) / 2 - own) / 2)
    mean = sum(raw) / len(raw)
    adjusted = [v - mean for v in raw]
    # Phân bổ phần dư khi làm tròn để tổng thay đổi luôn bằng 0.
    rounded = [floor(v) for v in adjusted]
    order = sorted(range(len(raw)), key=lambda i: adjusted[i] - rounded[i], reverse=True)
    for i in order[: -sum(rounded)]:
        rounded[i] += 1
    return rounded


def finalize(db, contest):
    if contest.finalized:
        raise HTTPException(409, "Kỳ thi đã được chốt rating.")
    if db.scalar(select(Submission.id).where(Submission.contest_id == contest.id,
                 Submission.verdict.in_(["QUEUED", "RUNNING"])).limit(1)):
        raise HTTPException(409, "Còn bài đang chấm. Vui lòng đợi kết quả cuối cùng.")
    _, rows = contest_scores.compute_standings(db, contest, None)
    latest = latest_ratings()
    players = {name: (uid, rating) for name, uid, rating in db.execute(
        select(User.username, User.id, func.coalesce(latest.c.rating, 1200))
        .outerjoin(latest, latest.c.user_id == User.id)
        .where(User.id.in_(select(Submission.user_id).where(Submission.contest_id == contest.id))))}
    entrants, ranks = [], []
    for _, group in groupby((r for r in rows if r["username"] in players), key=lambda r: r["rank"]):
        tied = [players[row["username"]] for row in group]
        ranks.extend([len(entrants) + (len(tied) + 1) / 2] * len(tied))
        entrants.extend(tied)
    deltas = changes([rating for _, rating in entrants], ranks)
    now = utcnow()
    db.add_all([RatingHistory(user_id=uid, contest_id=contest.id, contest_name=contest.title,
                              rating=old + delta, delta=delta, rank=rank, created_at=now)
                for (uid, old), rank, delta in zip(entrants, ranks, deltas)])
    contest.finalized = True
    db.commit()
    return {"finalized": True, "rated_count": len(entrants), "delta_sum": sum(deltas)}

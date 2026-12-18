from threading import Lock
from time import monotonic

from sqlalchemy import case, delete, func, insert, literal, select, update

from app.contest_models import ContestProblem, Participant, VirtualSession, VirtualEntry
from app.models import Job, Problem, RatingHistory, Submission as S, SubmissionResult, Testcase, User, utcnow

_cache = {}
_lock = Lock()
# Bound the number of locks even when old contests are viewed. Invalidation
# must remain independent of the database queries in compute_standings.
_board_locks = [Lock() for _ in range(32)]
_version = 0


def invalidate():
    global _version
    with _lock:
        _version += 1
        _cache.clear()


def requeue(db, condition):
    # Thay việc cũ bằng ID mới để kết quả đến muộn không ghi đè lượt chấm lại.
    ids = select(S.id).where(condition)
    highest = db.scalar(select(func.max(Job.id))) or 0
    db.execute(delete(Job).where(Job.submission_id.in_(ids)))
    db.execute(delete(SubmissionResult).where(SubmissionResult.submission_id.in_(ids)))
    counts = select(func.count()).select_from(Testcase).where(Testcase.problem_id == S.problem_id).scalar_subquery()
    count = db.execute(update(S).where(condition).values(verdict="QUEUED", score=0, passed_tests=0,
        is_first_ac=False, progress_phase="QUEUED", current_test=0, total_tests=counts,
        time_ms=None, memory_kb=None)).rowcount
    db.execute(insert(Job).from_select(["id", "submission_id", "job_type", "status", "attempts", "created_at"],
        select(highest + func.row_number().over(order_by=S.id), S.id, literal("submission"),
               literal("QUEUED"), literal(0), literal(utcnow())).where(condition)))
    db.commit()
    invalidate()
    return {"queued_count": count}


def standings(db, contest, cutoff):
    key = (contest.id, cutoff)
    # Concurrent refreshes share one computation after expiry or a verdict.
    with _board_locks[hash(key) % len(_board_locks)]:
        with _lock:
            generation = _version
            entry = _cache.get(key)
            if entry and entry[0] > monotonic():
                return entry[1]
        result = compute_standings(db, contest, cutoff)
        with _lock:
            if generation == _version:
                if len(_cache) >= 32 and key not in _cache:
                    _cache.pop(next(iter(_cache)))
                _cache[key] = (monotonic() + 10, result)
        return result


def compute_standings(db, contest, cutoff, *, virtual=False):
    labels = db.execute(select(ContestProblem.problem_id, ContestProblem.label, Problem.total_points)
        .join(Problem, Problem.id == ContestProblem.problem_id)
        .where(ContestProblem.contest_id == contest.id).order_by(ContestProblem.position)).all()
    current_rating = (select(RatingHistory.rating).where(RatingHistory.user_id == User.id)
        .order_by(RatingHistory.created_at.desc(), RatingHistory.id.desc()).limit(1).scalar_subquery())
    roster = VirtualSession if virtual else Participant
    people = db.execute(select(User.id, User.username, User.display_name, User.organization, current_rating).join(roster, roster.user_id == User.id)
        .where(roster.contest_id == contest.id))
    starts = {}
    condition = S.contest_id == contest.id
    if virtual:
        starts = dict(db.execute(select(VirtualSession.user_id, VirtualSession.start_at).where(
            VirtualSession.contest_id == contest.id)).all())
        condition = S.id.in_(select(VirtualEntry.submission_id).join(VirtualSession).where(
            VirtualSession.contest_id == contest.id))
    users = {uid: {"username": name, "display_name": display, "organization": org, "rating": rating, "solved": 0, "penalty": 0, "score": 0, "cells": {}} for uid, name, display, org, rating in people}

    visible = S.created_at < cutoff if cutoff else literal(True)
    ac = visible & (S.verdict == "AC")
    attempts = select(S.user_id, S.problem_id, S.created_at, S.score, S.verdict, visible.label("visible"),
        func.sum(case((ac, 1), else_=0)).over(partition_by=(S.user_id, S.problem_id),
            order_by=(S.created_at, S.id), rows=(None, 0)).label("acs")
    ).where(condition).subquery()
    a = attempts.c
    wrong = a.visible & (a.acs == 0) & a.verdict.not_in(["QUEUED", "RUNNING", "SE", "AC"])
    results = db.execute(select(a.user_id, a.problem_id,
        func.min(a.created_at).filter(a.visible & (a.verdict == "AC")),
        func.count().filter(wrong), func.max(a.score).filter(a.visible),
        func.count().filter(~a.visible)).group_by(a.user_id, a.problem_id))
    problem_stats = {pid: {"problem_id": pid, "label": label, "total_points": points,
                           "accepted": 0, "first_seconds": None} for pid, label, points in labels}
    for uid, pid, first, misses, best, pending in results:
        if uid not in users:
            continue
        start = starts.get(uid, contest.start_at).replace(tzinfo=None)
        row = users[uid]
        minutes = int((first.replace(tzinfo=None) - start).total_seconds() // 60) if first else None
        row["cells"][pid] = {"seconds": int((first.replace(tzinfo=None) - start).total_seconds()) if first else None, "minutes": minutes, "wrong": misses, "score": best or 0, "pending": pending}
        if first and pid in problem_stats:
            stats = problem_stats[pid]
            stats["accepted"] += 1
            seconds = row["cells"][pid]["seconds"]
            if stats["first_seconds"] is None or seconds < stats["first_seconds"]:
                stats["first_seconds"] = seconds
        if first:
            row["solved"] += 1
            row["penalty"] += minutes + 20 * misses
        row["score"] += best or 0
    for row in users.values():
        row["score"] = round(row["score"], 6)

    def ordering(row):
        return (-row["solved"], row["penalty"]) if contest.rule == "icpc" else (-row["score"],)

    rows = sorted(users.values(), key=lambda r: (ordering(r), r["username"]))
    for index, row in enumerate(rows):
        row["rank"] = rows[index - 1]["rank"] if index and ordering(rows[index - 1]) == ordering(row) else index + 1
    return (list(problem_stats.values()), rows)

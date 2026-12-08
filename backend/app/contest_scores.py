from threading import Lock
from time import monotonic

from sqlalchemy import case, delete, func, insert, literal, select, update

from app.contest_models import ContestProblem, Participant
from app.models import Job, Submission as S, SubmissionResult, Testcase, User, utcnow

_cache = {}
_lock = Lock()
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
    now = monotonic()
    with _lock:
        generation = _version
        entry = _cache.get(key)
        if entry and entry[0] > now:
            return entry[1]
    result = compute_standings(db, contest, cutoff)
    with _lock:
        if generation == _version:
            if len(_cache) >= 32:
                _cache.pop(next(iter(_cache)))
            _cache[key] = (now + 10, result)
    return result


def compute_standings(db, contest, cutoff):
    labels = db.execute(select(ContestProblem.problem_id, ContestProblem.label)
        .where(ContestProblem.contest_id == contest.id).order_by(ContestProblem.position)).all()
    people = db.execute(select(User.id, User.username).join(Participant, Participant.user_id == User.id)
        .where(Participant.contest_id == contest.id))
    users = {uid: {"username": name, "solved": 0, "penalty": 0, "score": 0, "cells": {}} for uid, name in people}

    visible = S.created_at < cutoff if cutoff else literal(True)
    ac = visible & (S.verdict == "AC")
    attempts = select(S.user_id, S.problem_id, S.created_at, S.score, S.verdict, visible.label("visible"),
        func.sum(case((ac, 1), else_=0)).over(partition_by=(S.user_id, S.problem_id),
            order_by=(S.created_at, S.id), rows=(None, 0)).label("acs")
    ).where(S.contest_id == contest.id).subquery()
    a = attempts.c
    wrong = a.visible & (a.acs == 0) & a.verdict.not_in(["QUEUED", "RUNNING", "SE", "AC"])
    results = db.execute(select(a.user_id, a.problem_id,
        func.min(a.created_at).filter(a.visible & (a.verdict == "AC")),
        func.count().filter(wrong), func.max(a.score).filter(a.visible),
        func.count().filter(~a.visible)).group_by(a.user_id, a.problem_id))
    start = contest.start_at.replace(tzinfo=None)
    for uid, pid, first, misses, best, pending in results:
        if uid not in users:
            continue
        row = users[uid]
        minutes = int((first.replace(tzinfo=None) - start).total_seconds() // 60) if first else None
        row["cells"][pid] = {"minutes": minutes, "wrong": misses, "score": best or 0, "pending": pending}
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
    return ([{"problem_id": pid, "label": label} for pid, label in labels], rows)

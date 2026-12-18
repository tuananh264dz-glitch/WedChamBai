"""Live judge estimates for a single API process and multiple Docker workers."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from threading import Lock
from pathlib import Path
from statistics import mean

from sqlalchemy import case, func, select

from app.models import Contest, Job, Submission


_lock = Lock()
listeners = {}


def notify(submission_id):
    # Invalidate only active listeners for this submission.
    with _lock:
        for loop, event in listeners.get(submission_id, ()):
            loop.call_soon_threadsafe(event.set)


async def updates(submission_id):
    listener = asyncio.get_running_loop(), asyncio.Event()
    with _lock:
        listeners.setdefault(submission_id, set()).add(listener)
    try:
        # Cover the gap between the initial HTTP request and subscription.
        yield "data: refresh\n\n"
        while True:
            try:
                await asyncio.wait_for(listener[1].wait(), timeout=10)
            except TimeoutError:
                pass
            # Merge closely spaced testcase notifications into one detail fetch.
            await asyncio.sleep(0.25)
            listener[1].clear()
            yield "data: refresh\n\n"
    finally:
        with _lock:
            listeners[submission_id].discard(listener)
            if not listeners[submission_id]:
                del listeners[submission_id]


def queue_order(now):
    # Old tasks take precedence to bound overtaking, including runs and generators.
    overdue = Job.created_at <= now - timedelta(seconds=60)
    live = select(Contest.id).where(Contest.start_at <= now, Contest.end_at > now,
                                    Contest.finalized.is_(False))
    busy = select(Submission.user_id).join(Job, Job.submission_id == Submission.id).where(
        Job.status == "RUNNING").correlate(None)
    priority = case((overdue, 0), (Submission.contest_id.in_(live), 1), else_=2)
    occupied = case((overdue, 0), (Submission.user_id.in_(busy), 1), else_=0)
    return priority, occupied, Job.id


def queue_stats(db, submission_id=None):
    capacity = max(1, int(os.getenv("JUDGE_REPLICAS", "1")))
    capacity *= max(1, int(os.getenv("JUDGE_JOBS_PER_WORKER", "1")))
    counts = dict(db.execute(select(Job.status, func.count()).where(
        Job.status.in_(["RUNNING", "QUEUED"])).group_by(Job.status)).all())
    recent = db.execute(select(Job.started_at, Job.finished_at).where(
        Job.status == "DONE", Job.started_at.is_not(None), Job.finished_at.is_not(None),
        Job.job_type == "submission").order_by(Job.finished_at.desc()).limit(30)).all()
    seconds = round(mean((end - start).total_seconds() for start, end in recent), 1) if recent else None
    running = counts.get("RUNNING", 0)
    result = dict(queued=counts.get("QUEUED", 0), running=running, capacity=capacity, seconds=seconds)
    if submission_id is not None:
        position = func.row_number().over(order_by=queue_order(datetime.now(timezone.utc)))
        ranked = select(Job.submission_id, position.label("position")).outerjoin(
            Submission, Job.submission_id == Submission.id).where(Job.status == "QUEUED").subquery()
        ahead = (db.scalar(select(ranked.c.position).where(ranked.c.submission_id == submission_id)) or 1) - 1
        result.update(ahead=ahead, eta=round(seconds * ((ahead + running) // capacity)) if seconds else None)
    return result


def cpu_sample():
    ticks = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(ticks), sum(ticks[3:5])


async def host_usage():
    try:
        first, idle = cpu_sample()
        await asyncio.sleep(0.25)
        last, idle_end = cpu_sample()
        mem = {row.split(":")[0]: int(row.split()[1]) for row in Path("/proc/meminfo").read_text().splitlines()}
        return dict(cpu=round(100 * (1 - (idle_end - idle) / max(last - first, 1))),
                    ram=round(100 * (1 - mem["MemAvailable"] / mem["MemTotal"])))
    except (OSError, KeyError, ValueError, IndexError):
        return dict(cpu=None, ram=None)

"""Track passed testcase counts and award points only on first full AC."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa

revision = "0008_all_or_nothing_scoring"
down_revision = "0007_daily_profile_stats"
branch_labels = None
depends_on = None
LOCAL_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def upgrade():
    op.add_column("submissions", sa.Column("passed_tests", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("submissions", sa.Column("is_first_ac", sa.Boolean(), nullable=False, server_default=sa.false()))
    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE submissions SET total_tests = (SELECT count(*) FROM testcases t "
        "WHERE t.problem_id = submissions.problem_id)"
    ))
    bind.execute(sa.text(
        "UPDATE submissions SET passed_tests = CASE "
        "WHEN EXISTS (SELECT 1 FROM submission_results r WHERE r.submission_id = submissions.id) "
        "THEN (SELECT count(*) FROM submission_results r WHERE r.submission_id = submissions.id AND r.verdict = 'AC') "
        "WHEN verdict = 'AC' THEN total_tests ELSE 0 END"
    ))
    bind.execute(sa.text(
        "UPDATE submissions SET score = CASE WHEN verdict = 'AC' "
        "THEN (SELECT total_points FROM problems p WHERE p.id = submissions.problem_id) ELSE 0 END"
    ))
    bind.execute(sa.text("UPDATE submissions SET points_delta = 0"))
    bind.execute(sa.text("DELETE FROM daily_stats"))
    rows = bind.execute(sa.text(
        "SELECT s.id, s.problem_id, s.verdict, s.created_at, p.total_points FROM submissions s "
        "JOIN problems p ON p.id = s.problem_id WHERE s.verdict NOT IN ('QUEUED', 'RUNNING') "
        "ORDER BY s.created_at, s.id"
    )).mappings().all()
    seen = set()
    daily = {}
    for row in rows:
        created = row["created_at"]
        if isinstance(created, str):
            created = datetime.fromisoformat(created.replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        day = created.astimezone(LOCAL_TZ).date()
        totals = daily.setdefault(day, [0, 0, 0.0])
        totals[0] += 1
        if row["verdict"] == "AC":
            totals[1] += 1
            if row["problem_id"] not in seen:
                bind.execute(sa.text(
                    "UPDATE submissions SET is_first_ac = 1, points_delta = :points WHERE id = :id"
                ), {"id": row["id"], "points": row["total_points"] or 0})
                totals[2] += float(row["total_points"] or 0)
                seen.add(row["problem_id"])
    for day, totals in daily.items():
        bind.execute(sa.text(
            "INSERT INTO daily_stats (date, submissions, accepted, points_gained) "
            "VALUES (:day, :submissions, :accepted, :points)"
        ), {"day": day.isoformat(), "submissions": totals[0], "accepted": totals[1], "points": totals[2]})


def downgrade():
    op.drop_column("submissions", "is_first_ac")
    op.drop_column("submissions", "passed_tests")

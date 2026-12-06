"""Add daily activity aggregates used by the profile charts."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa

revision = "0007_daily_profile_stats"
down_revision = "0006_live_submission_results"
branch_labels = None
depends_on = None

LOCAL_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def upgrade():
    op.create_table(
        "daily_stats",
        sa.Column("date", sa.Date(), primary_key=True),
        sa.Column("submissions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("points_gained", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column("submissions", sa.Column("stats_recorded", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("submissions", sa.Column("stats_verdict", sa.String(20), nullable=True))
    op.add_column("submissions", sa.Column("points_delta", sa.Float(), nullable=False, server_default="0"))

    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id, problem_id, verdict, score, created_at FROM submissions "
        "WHERE verdict NOT IN ('QUEUED', 'RUNNING') ORDER BY created_at, id"
    )).mappings().all()
    aggregates = {}
    best_by_problem = {}
    for row in rows:
        created = row["created_at"]
        if isinstance(created, str):
            created = datetime.fromisoformat(created.replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        local_date = created.astimezone(LOCAL_TZ).date()
        values = aggregates.setdefault(local_date, [0, 0, 0.0])
        values[0] += 1
        verdict = row["verdict"]
        score = float(row["score"] or 0)
        delta = 0.0
        if verdict == "AC":
            values[1] += 1
            previous = best_by_problem.get(row["problem_id"], 0.0)
            delta = max(0.0, score - previous)
            best_by_problem[row["problem_id"]] = max(previous, score)
        values[2] += delta
        bind.execute(sa.text(
            "UPDATE submissions SET stats_recorded = 1, stats_verdict = :verdict, points_delta = :delta WHERE id = :id"
        ), {"id": row["id"], "verdict": verdict, "delta": delta})

    for local_date, values in aggregates.items():
        bind.execute(sa.text(
            "INSERT INTO daily_stats (date, submissions, accepted, points_gained) "
            "VALUES (:date, :submissions, :accepted, :points)"
        ), {"date": local_date.isoformat(), "submissions": values[0],
            "accepted": values[1], "points": values[2]})


def downgrade():
    op.drop_column("submissions", "points_delta")
    op.drop_column("submissions", "stats_verdict")
    op.drop_column("submissions", "stats_recorded")
    op.drop_table("daily_stats")

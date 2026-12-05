"""Add persisted generator artifacts and generation jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0004_testcase_generation"
down_revision = "0003_testcase_editor"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "solutions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("problem_id", sa.Integer(), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("language", sa.String(30), nullable=False),
        sa.Column("code_gz", sa.LargeBinary(), nullable=False),
        sa.UniqueConstraint("problem_id", "role", name="uq_solution_problem_role"),
    )
    op.create_index("ix_solutions_problem_id", "solutions", ["problem_id"])
    op.create_table(
        "generators",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("problem_id", sa.Integer(), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(30), nullable=False, server_default="python3"),
        sa.Column("code_gz", sa.LargeBinary(), nullable=False),
        sa.Column("params_json", sa.Text(), nullable=False, server_default="{}"),
        sa.UniqueConstraint("problem_id"),
    )
    op.create_index("ix_generators_problem_id", "generators", ["problem_id"], unique=True)
    op.create_table(
        "generation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("problem_id", sa.Integer(), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="QUEUED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("tests_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("warning", sa.Text(), nullable=False, server_default=""),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_generation_runs_problem_id", "generation_runs", ["problem_id"])
    op.create_index("ix_generation_runs_status", "generation_runs", ["status"])

    with op.batch_alter_table("jobs") as batch:
        batch.alter_column("submission_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("job_type", sa.String(20), nullable=False, server_default="submission"))
        batch.add_column(sa.Column("generation_run_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_jobs_generation_run_id_generation_runs", "generation_runs", ["generation_run_id"], ["id"], ondelete="CASCADE")
        batch.create_unique_constraint("uq_jobs_generation_run_id", ["generation_run_id"])
    op.create_index("ix_jobs_generation_run_id", "jobs", ["generation_run_id"], unique=True)


def downgrade():
    op.drop_index("ix_jobs_generation_run_id", table_name="jobs")
    with op.batch_alter_table("jobs") as batch:
        batch.drop_constraint("uq_jobs_generation_run_id", type_="unique")
        batch.drop_constraint("fk_jobs_generation_run_id_generation_runs", type_="foreignkey")
        batch.drop_column("generation_run_id")
        batch.drop_column("job_type")
        batch.alter_column("submission_id", existing_type=sa.Integer(), nullable=False)
    op.drop_index("ix_generation_runs_status", table_name="generation_runs")
    op.drop_index("ix_generation_runs_problem_id", table_name="generation_runs")
    op.drop_table("generation_runs")
    op.drop_index("ix_generators_problem_id", table_name="generators")
    op.drop_table("generators")
    op.drop_index("ix_solutions_problem_id", table_name="solutions")
    op.drop_table("solutions")

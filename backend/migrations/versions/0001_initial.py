"""Initial schema for problems, submissions, queue, and judge results."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("problems",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("title", sa.String(300), nullable=False), sa.Column("statement_md", sa.Text(), nullable=False),
        sa.Column("input_format", sa.Text(), nullable=False), sa.Column("output_format", sa.Text(), nullable=False),
        sa.Column("constraints", sa.Text(), nullable=False), sa.Column("time_limit_ms", sa.Integer(), nullable=False),
        sa.Column("memory_limit_mb", sa.Integer(), nullable=False), sa.Column("samples_json", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(30)), sa.Column("tags_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_problems_slug", "problems", ["slug"], unique=True)
    op.create_index("ix_problems_title", "problems", ["title"])
    op.create_table("testcases", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("problem_id", sa.Integer(), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False), sa.Column("in_hash", sa.String(64), nullable=False),
        sa.Column("out_hash", sa.String(64), nullable=False), sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.UniqueConstraint("problem_id", "idx", name="uq_testcase_problem_idx"))
    op.create_index("ix_testcases_problem_id", "testcases", ["problem_id"])
    op.create_index("ix_testcases_in_hash", "testcases", ["in_hash"])
    op.create_index("ix_testcases_out_hash", "testcases", ["out_hash"])
    op.create_table("submissions", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("problem_id", sa.Integer(), sa.ForeignKey("problems.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("language", sa.String(30), nullable=False), sa.Column("verdict", sa.String(20), nullable=False),
        sa.Column("score", sa.Float(), nullable=False), sa.Column("time_ms", sa.Integer()),
        sa.Column("memory_kb", sa.Integer()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_submissions_problem_id", "submissions", ["problem_id"])
    op.create_index("ix_submissions_verdict", "submissions", ["verdict"])
    op.create_index("ix_submissions_created_at", "submissions", ["created_at"])
    op.create_index("ix_submissions_problem_created", "submissions", ["problem_id", "created_at"])
    op.create_table("submission_code", sa.Column("submission_id", sa.Integer(),
        sa.ForeignKey("submissions.id", ondelete="CASCADE"), primary_key=True), sa.Column("code_gz", sa.LargeBinary(), nullable=False))
    op.create_table("submission_results", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_idx", sa.Integer(), nullable=False), sa.Column("verdict", sa.String(20), nullable=False),
        sa.Column("time_ms", sa.Integer()), sa.Column("memory_kb", sa.Integer()), sa.Column("log", sa.Text(), nullable=False),
        sa.UniqueConstraint("submission_id", "test_idx", name="uq_result_submission_test"))
    op.create_index("ix_submission_results_submission_id", "submission_results", ["submission_id"])
    op.create_table("jobs", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False), sa.Column("locked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("submission_id"))
    op.create_index("ix_jobs_submission_id", "jobs", ["submission_id"], unique=True)
    op.create_index("ix_jobs_status", "jobs", ["status"])
    op.create_table("settings", sa.Column("key", sa.String(100), primary_key=True), sa.Column("value", sa.Text(), nullable=False))

def downgrade():
    op.drop_table("settings")
    op.drop_index("ix_jobs_status", table_name="jobs")
    op.drop_index("ix_jobs_submission_id", table_name="jobs")
    op.drop_table("jobs")
    op.drop_index("ix_submission_results_submission_id", table_name="submission_results")
    op.drop_table("submission_results")
    op.drop_table("submission_code")
    op.drop_index("ix_submissions_problem_created", table_name="submissions")
    op.drop_index("ix_submissions_created_at", table_name="submissions")
    op.drop_index("ix_submissions_verdict", table_name="submissions")
    op.drop_index("ix_submissions_problem_id", table_name="submissions")
    op.drop_table("submissions")
    op.drop_index("ix_testcases_out_hash", table_name="testcases")
    op.drop_index("ix_testcases_in_hash", table_name="testcases")
    op.drop_index("ix_testcases_problem_id", table_name="testcases")
    op.drop_table("testcases")
    op.drop_index("ix_problems_title", table_name="problems")
    op.drop_index("ix_problems_slug", table_name="problems")
    op.drop_table("problems")

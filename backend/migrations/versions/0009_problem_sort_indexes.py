"""Add indexes used by problem sorting."""
from alembic import op

revision = "0009_problem_sort_indexes"
down_revision = "0008_all_or_nothing_scoring"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_problems_difficulty", "problems", ["difficulty"])
    op.create_index("ix_problems_tags_json", "problems", ["tags_json"])
    op.create_index("ix_submissions_problem_verdict", "submissions", ["problem_id", "verdict"])


def downgrade():
    op.drop_index("ix_submissions_problem_verdict", table_name="submissions")
    op.drop_index("ix_problems_tags_json", table_name="problems")
    op.drop_index("ix_problems_difficulty", table_name="problems")

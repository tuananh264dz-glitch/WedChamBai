"""Add SQLite FTS5 index for problem title and statement."""
from alembic import op

revision = "0002_problem_fts"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("CREATE VIRTUAL TABLE problem_fts USING fts5(title, statement_md, tokenize='unicode61 remove_diacritics 0')")
    op.execute("INSERT INTO problem_fts(rowid, title, statement_md) SELECT id, title, statement_md FROM problems")
    op.execute("""CREATE TRIGGER problems_ai AFTER INSERT ON problems BEGIN
        INSERT INTO problem_fts(rowid, title, statement_md) VALUES (new.id, new.title, new.statement_md);
    END""")
    op.execute("""CREATE TRIGGER problems_ad AFTER DELETE ON problems BEGIN
        DELETE FROM problem_fts WHERE rowid = old.id;
    END""")
    op.execute("""CREATE TRIGGER problems_au AFTER UPDATE OF title, statement_md ON problems BEGIN
        DELETE FROM problem_fts WHERE rowid = old.id;
        INSERT INTO problem_fts(rowid, title, statement_md) VALUES (new.id, new.title, new.statement_md);
    END""")

def downgrade():
    op.execute("DROP TRIGGER IF EXISTS problems_au")
    op.execute("DROP TRIGGER IF EXISTS problems_ad")
    op.execute("DROP TRIGGER IF EXISTS problems_ai")
    op.execute("DROP TABLE IF EXISTS problem_fts")

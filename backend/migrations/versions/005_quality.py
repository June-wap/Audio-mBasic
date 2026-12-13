from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""CREATE TABLE quality_runs(
        story_id TEXT PRIMARY KEY REFERENCES stories(id) ON DELETE CASCADE,
        version INTEGER NOT NULL, stage TEXT NOT NULL, auto INTEGER NOT NULL,
        rounds INTEGER NOT NULL DEFAULT 0 CHECK(rounds BETWEEN 0 AND 2))""")
    op.execute("""CREATE TABLE quality_reports(
        story_id TEXT REFERENCES stories(id) ON DELETE CASCADE,version INTEGER,
        report TEXT NOT NULL,created REAL NOT NULL, PRIMARY KEY(story_id,version))""")
    op.execute("""CREATE TABLE rewrites(
        story_id TEXT REFERENCES stories(id) ON DELETE CASCADE,round INTEGER,
        before_version INTEGER,after_version INTEGER,details TEXT, PRIMARY KEY(story_id,round))""")
    # Old approvals predate the quality gate. Preserve the audit trail.
    op.execute("ALTER TABLE stories ADD COLUMN legacy_approval TEXT")
    op.execute(
        "UPDATE stories SET legacy_approval=approved_script_id,approved_script_id=NULL WHERE script_version>0"
    )

"""Persistent schedule and worker ownership for script jobs only."""
from alembic import op

revision = "009"
down_revision = "008"


def upgrade():
    op.execute("""CREATE TABLE script_queue(
        story_id TEXT PRIMARY KEY REFERENCES stories(id) ON DELETE CASCADE,
        strategy TEXT NOT NULL CHECK(strategy IN ('manual','semi','auto')),
        state TEXT NOT NULL,
        run_at REAL NOT NULL,
        owner TEXT,
        lease_until REAL,
        error TEXT,
        updated REAL NOT NULL
    )""")
    op.execute("CREATE INDEX script_due ON script_queue(state,run_at)")
    op.execute("""INSERT INTO script_queue(story_id,strategy,state,run_at,updated)
        SELECT story_id,'manual',CASE WHEN status='COMPLETED' THEN 'COMPLETED' ELSE 'IDLE' END,
               created_at,updated_at FROM jobs WHERE json_extract(config_snapshot,'$.engine')='story_local'""")

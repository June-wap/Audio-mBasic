from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""CREATE TABLE catalog(kind TEXT NOT NULL,name TEXT NOT NULL,
                weight INTEGER NOT NULL,locked INTEGER NOT NULL,PRIMARY KEY(kind,name))""")
    op.execute("ALTER TABLE stories ADD COLUMN bible_json TEXT")
    op.execute("ALTER TABLE stories ADD COLUMN state_json TEXT")
    op.execute(
        "ALTER TABLE stories ADD COLUMN script_version INTEGER NOT NULL DEFAULT 0"
    )
    op.execute("ALTER TABLE stories ADD COLUMN stale_from INTEGER")
    op.execute("ALTER TABLE chapters ADD COLUMN text TEXT")
    op.execute("ALTER TABLE chapters ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
    op.execute("CREATE UNIQUE INDEX chapter_order ON chapters(story_id,ordinal)")
    op.execute("ALTER TABLE usage ADD COLUMN story_id TEXT REFERENCES stories(id)")
    op.execute("CREATE INDEX usage_story ON usage(story_id)")
    op.execute("""CREATE TABLE story_prompts(story_id TEXT REFERENCES stories(id) ON DELETE CASCADE,
        task TEXT,prompt_id INTEGER REFERENCES prompts(id), PRIMARY KEY(story_id,task))""")
    op.execute("""CREATE TABLE script_versions(story_id TEXT REFERENCES stories(id) ON DELETE CASCADE,
        version INTEGER,manifest_id TEXT REFERENCES artifacts(id),created_at REAL,
        PRIMARY KEY(story_id,version))""")
    op.execute("CREATE INDEX queue_steps ON steps(job_id,unit_index)")

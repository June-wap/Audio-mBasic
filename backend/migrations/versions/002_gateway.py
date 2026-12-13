from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("ALTER TABLE providers ADD COLUMN timeout INTEGER NOT NULL DEFAULT 30")
    op.execute("ALTER TABLE providers ADD COLUMN budget INTEGER NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE providers ADD COLUMN rpm INTEGER NOT NULL DEFAULT 20")
    op.execute("""CREATE TABLE models(
        id TEXT PRIMARY KEY, provider TEXT NOT NULL REFERENCES providers(id),
        name TEXT NOT NULL, input_price INTEGER NOT NULL, output_price INTEGER NOT NULL,
        UNIQUE(provider,name))""")
    op.execute("ALTER TABLE usage ADD COLUMN task TEXT")
    op.execute("ALTER TABLE usage ADD COLUMN created_at REAL")
    op.execute("ALTER TABLE usage ADD COLUMN reserved INTEGER NOT NULL DEFAULT 0")
    op.execute("CREATE INDEX usage_window ON usage(provider,created_at)")
    op.execute("CREATE UNIQUE INDEX attempts ON usage(attempt_id)")

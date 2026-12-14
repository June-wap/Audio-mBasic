"""Migration 007: V1.2 Account & Local AI execution modes.

Preserves migrations 001..006 unchanged.
Note: `providers.base_url` already exists from `001_core.py` and is reused directly.
OAuth tokens are NEVER persisted in SQLite (exclusively in WindowsVault).
"""

from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.execute(
        "ALTER TABLE providers ADD COLUMN auth_mode TEXT NOT NULL DEFAULT 'API_KEY'"
    )
    op.execute(
        "ALTER TABLE routes ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'API'"
    )
    op.execute(
        """CREATE TABLE account_sessions(
            provider TEXT PRIMARY KEY,
            auth_mode TEXT NOT NULL DEFAULT 'OAUTH_SIWC'
                CHECK(auth_mode IN ('OAUTH_SIWC', 'LOCAL_LOOPBACK', 'API_KEY', 'MOCK')),
            account_id TEXT,
            email TEXT,
            scope TEXT,
            status TEXT NOT NULL DEFAULT 'DISCONNECTED'
                CHECK(status IN ('DISCONNECTED', 'CONNECTED', 'QUOTA_EXHAUSTED', 'REVOKED', 'ERROR')),
            quota_reset_at REAL,
            updated_at REAL NOT NULL
        )"""
    )
    op.execute(
        "CREATE INDEX idx_account_sessions_status ON account_sessions(status)"
    )
    # Safe backfill for existing V1.1 mock rows
    op.execute("UPDATE providers SET auth_mode = 'MOCK' WHERE id = 'mock'")
    op.execute(
        """UPDATE routes SET execution_mode = 'MOCK'
           WHERE primary_model IN (SELECT id FROM models WHERE provider = 'mock')"""
    )

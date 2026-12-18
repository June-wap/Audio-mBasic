"""Record per-attempt local timings, including failed retries."""
from alembic import op

revision = "008"
down_revision = "007"


def upgrade():
    op.execute("ALTER TABLE usage ADD COLUMN elapsed_ms INTEGER")
    op.execute("ALTER TABLE usage ADD COLUMN retry_index INTEGER")

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    # Completed rows from 002 no longer have their original reservation.
    op.execute("ALTER TABLE usage ADD COLUMN initial_hold INTEGER")
    op.execute("ALTER TABLE usage ADD COLUMN budget_excess INTEGER")
    op.execute("UPDATE usage SET initial_hold=reserved WHERE reserved>0")

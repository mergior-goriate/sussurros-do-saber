"""Add instructor directory and disabled-by-default trial durations."""
from alembic import op
from premium_schema import upgrade_instructor_schema, upgrade_trial_schema

revision = '20261128_24'
down_revision = '20261127_23'
branch_labels = None
depends_on = None


def upgrade():
    upgrade_instructor_schema(op.get_bind())
    upgrade_trial_schema(op.get_bind())


def downgrade():
    raise RuntimeError('Preserve educator profiles and resource associations when reverting the application.')

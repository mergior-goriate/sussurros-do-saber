"""Add optional course quota period without changing existing snapshots."""
from alembic import op
from premium_schema import upgrade_quota_schema

revision = '20261210_27'
down_revision = '20261209_26'
branch_labels = None
depends_on = None


def upgrade():
    upgrade_quota_schema(op.get_bind())


def downgrade():
    raise RuntimeError('Preserve contracted quota configuration and snapshots.')

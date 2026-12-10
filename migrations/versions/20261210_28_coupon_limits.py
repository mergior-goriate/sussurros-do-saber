"""Preserve existing coupons and add campaign capacity tracking."""
from alembic import op
from premium_schema import upgrade_coupon_limits_schema

revision = '20261210_28'
down_revision = '20261210_27'
branch_labels = None
depends_on = None


def upgrade():
    upgrade_coupon_limits_schema(op.get_bind())


def downgrade():
    raise RuntimeError('Preserve coupon redemption history.')

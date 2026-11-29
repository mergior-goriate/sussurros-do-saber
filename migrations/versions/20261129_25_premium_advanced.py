"""Advanced Premium editorial pairs, coupons and private storage."""
from alembic import op
from premium_schema import upgrade_advanced_schema
revision = '20261129_25'
down_revision = '20261128_24'
branch_labels = None
depends_on = None

def upgrade():
    upgrade_advanced_schema(op.get_bind())

def downgrade():
    raise RuntimeError('Preserve coupon and editorial records and private media references.')

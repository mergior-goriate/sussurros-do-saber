"""Persist Crossref deposit status across requests and protect DOI uniqueness."""
from alembic import op
from crossref_deposit import CrossrefDeposit

revision = "20261209_26"
down_revision = "20261129_25"
branch_labels = None
depends_on = None


def upgrade():
    CrossrefDeposit.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    raise RuntimeError("Preserve Crossref deposit history and DOI reservations.")

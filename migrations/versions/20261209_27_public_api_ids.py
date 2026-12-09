"""Allocate stable opaque publication identities without changing existing URLs."""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "20261209_27"
down_revision = "20261209_26"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    for name in ('article', 'journal', 'news_version'):
        inspector = sa.inspect(connection)
        if not inspector.has_table(name):
            continue  # Some historical installations omit optional tables.
        if 'public_id' not in {column['name'] for column in inspector.get_columns(name)}:
            op.add_column(name, sa.Column('public_id', sa.Uuid()))
        table = sa.table(name, sa.column('id', sa.Integer), sa.column('public_id', sa.Uuid()))
        update = table.update().where(table.c.id == sa.bindparam('row_id'))
        while ids := connection.scalars(sa.select(table.c.id).where(
            table.c.public_id.is_(None),
        ).order_by(table.c.id).limit(500)).all():
            connection.execute(update, [{'row_id': ident, 'public_id': uuid4()} for ident in ids])
        index = 'ix_' + name + '_public_id'
        if index not in {item['name'] for item in inspector.get_indexes(name)}:
            op.create_index(index, name, ['public_id'], unique=True)


def downgrade():
    raise RuntimeError('Conserve os identificadores públicos. Reverta primeiro o código, mantendo a migração aditiva.')

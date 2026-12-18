"""Add per-language article slugs and cover alternative text."""
from alembic import op
import sqlalchemy as sa

revision = "20261218_28"
down_revision = "20261210_28"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    columns = {column["name"] for column in sa.inspect(connection).get_columns("article")}
    if "slug_en" not in columns:
        op.add_column("article", sa.Column("slug_en", sa.String(260), nullable=True))
    if "image_alt" not in columns:
        op.add_column("article", sa.Column("image_alt", sa.String(300), nullable=False, server_default=""))
    if "image_alt_en" not in columns:
        op.add_column("article", sa.Column("image_alt_en", sa.String(300), nullable=False, server_default=""))
    inspector = sa.inspect(connection)
    if inspector.has_table("journal"):
        journal_columns = {column["name"] for column in inspector.get_columns("journal")}
        if "cover_alt_en" not in journal_columns:
            op.add_column("journal", sa.Column("cover_alt_en", sa.String(300), nullable=False, server_default=""))
    indexes = {index["name"] for index in sa.inspect(connection).get_indexes("article")}
    if "ix_article_slug_en" not in indexes:
        op.create_index("ix_article_slug_en", "article", ["slug_en"], unique=True)


def downgrade():
    connection = op.get_bind()
    indexes = {index["name"] for index in sa.inspect(connection).get_indexes("article")}
    if "ix_article_slug_en" in indexes:
        op.drop_index("ix_article_slug_en", table_name="article")
    inspector = sa.inspect(connection)
    if inspector.has_table("journal"):
        journal_columns = {column["name"] for column in inspector.get_columns("journal")}
        if "cover_alt_en" in journal_columns:
            op.drop_column("journal", "cover_alt_en")
    columns = {column["name"] for column in sa.inspect(connection).get_columns("article")}
    # Downgrade removes only the fields introduced by this revision.
    # Export slug_en and ALT values before downgrading if they have been populated.
    for name in ("image_alt_en", "image_alt", "slug_en"):
        if name in columns:
            op.drop_column("article", name)

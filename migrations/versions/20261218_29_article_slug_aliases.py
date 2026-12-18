"""Preserve old Portuguese and English article URLs after manual slug edits."""
from alembic import op
import sqlalchemy as sa

revision = "20261218_29"
down_revision = "20261218_28"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "article_slug_alias" not in inspector.get_table_names():
        op.create_table(
            "article_slug_alias",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("article_id", sa.Integer(), sa.ForeignKey("article.id", ondelete="CASCADE"), nullable=False),
            sa.Column("language", sa.String(2), nullable=False),
            sa.Column("slug", sa.String(260), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("language", "slug", name="uq_article_slug_alias_language_slug"),
        )
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("article_slug_alias")}
    if "ix_article_slug_alias_article_id" not in indexes:
        op.create_index("ix_article_slug_alias_article_id", "article_slug_alias", ["article_id"])


def downgrade():
    op.drop_table("article_slug_alias")

"""Regression tests for generated and editable English article slugs."""
import unittest

import test_platform
from app import app
from models import db, Article, ArticleSlugAlias, Author, Category
from translation_admin import assign_english_slug, suggested_english_slug
from dissemination_ai import GenerationError


class TranslationEnglishSlugTests(unittest.TestCase):
    def setUp(self):
        with app.app_context():
            self.author_id = Author.query.first().id
            self.category = Category.query.filter_by(name="Biologia").first()
            if not self.category:
                self.category = Category(name="Biologia", slug="translation-slug-test")
                db.session.add(self.category)
                db.session.flush()
            self.category_id = self.category.id
            article = Article(
                title="Artigo de teste para slug inglês",
                slug="artigo-teste-slug-ingles",
                summary="Resumo de teste suficientemente longo.",
                body="Conteúdo científico de teste suficientemente longo para publicação.",
                status="published", author_id=self.author_id, category_id=self.category_id,
            )
            db.session.add(article)
            db.session.commit()
            self.article_id = article.id

    def tearDown(self):
        with app.app_context():
            ArticleSlugAlias.query.filter_by(article_id=self.article_id).delete()
            Article.query.filter_by(id=self.article_id).delete()
            db.session.commit()

    def test_suggestion_is_generated_from_english_title(self):
        with app.app_context():
            self.assertEqual(
                suggested_english_slug("The Importance of Endophytic Bacteria"),
                "the-importance-of-endophytic-bacteria",
            )

    def test_suggestion_adds_suffix_when_slug_is_taken(self):
        with app.app_context():
            article = db.session.get(Article, self.article_id)
            article.slug_en = "the-importance-of-endophytic-bacteria"
            db.session.commit()
            self.assertEqual(
                suggested_english_slug("The Importance of Endophytic Bacteria"),
                "the-importance-of-endophytic-bacteria-2",
            )

    def test_assignment_keeps_previous_url_as_alias(self):
        with app.app_context():
            article = db.session.get(Article, self.article_id)
            article.slug_en = "previous-english-address"
            db.session.commit()
            result = assign_english_slug(
                article, "Importance of Endophytic Bacteria",
                "The Importance of Endophytic Bacteria",
            )
            db.session.commit()
            self.assertEqual(result, "importance-of-endophytic-bacteria")
            alias = ArticleSlugAlias.query.filter_by(
                article_id=self.article_id, language="en",
                slug="previous-english-address",
            ).one()
            self.assertIsNotNone(alias)

    def test_assignment_rejects_slug_owned_by_another_article(self):
        with app.app_context():
            article = db.session.get(Article, self.article_id)
            other = Article(
                title="Outro artigo para teste",
                slug="outro-artigo-slug-ingles",
                slug_en="existing-english-slug",
                summary="Resumo de teste suficientemente longo.",
                body="Conteúdo científico de teste suficientemente longo para publicação.",
                status="published", author_id=self.author_id, category_id=self.category_id,
            )
            db.session.add(other)
            db.session.commit()
            with self.assertRaises(GenerationError):
                assign_english_slug(article, "existing-english-slug", "A different title")
            db.session.rollback()
            db.session.delete(other)
            db.session.commit()


if __name__ == "__main__":
    unittest.main()

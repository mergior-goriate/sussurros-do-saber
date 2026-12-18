"""Regression tests for independent English article slugs and localized cover ALT."""
import unittest
from unittest.mock import patch

import test_platform
from app import app, SITE_URL
from models import db, Article, ArticleSlugAlias, Author, Category
from translation_models import ContentTranslation, TranslationVersion
from translation_service import source, digest


class ArticleLocaleURLTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with app.app_context():
            self.author = Author.query.first()
            self.category = Category.query.filter_by(name="Biologia").first()
            if not self.category:
                self.category = Category(name="Biologia", slug="biologia-locale-test")
                db.session.add(self.category)
                db.session.flush()
            self.author_id = self.author.id
            self.category_id = self.category.id
            self.article = Article(
                title="Bases genéticas do comportamento animal",
                slug="bases-geneticas-comportamento-locale-test",
                slug_en="genetic-bases-animal-behaviour-locale-test",
                summary="Resumo português suficientemente longo para os testes.",
                body="Conteúdo científico de teste com extensão suficiente para publicação.",
                status="published", author_id=self.author_id, category_id=self.category_id,
                image="https://example.org/cover.jpg",
                image_alt="Animal observado no seu habitat natural.",
                image_alt_en="Animal observed in its natural habitat.",
            )
            db.session.add(self.article)
            db.session.flush()
            self.translation = ContentTranslation(
                kind="article", source_id=self.article.id, language="en",
                state="published", version=1, published_version=1,
            )
            db.session.add(self.translation)
            db.session.flush()
            original = source("article", self.article.id)
            translated = dict(original)
            translated.update({
                "title": "Genetic bases of animal behaviour",
                "summary": "An English summary for the localized URL regression test.",
                "body": "Scientific test content long enough to represent a published translation.",
                "keywords": "animal behaviour, genetics",
            })
            db.session.add(TranslationVersion(
                translation_id=self.translation.id, number=1,
                source_hash=digest(original), source=original,
                content=translated, report={},
            ))
            db.session.commit()
            self.article_id = self.article.id
            self.pt_slug = self.article.slug
            self.en_slug = self.article.slug_en
            self.translation_id = self.translation.id

    def tearDown(self):
        with app.app_context():
            ArticleSlugAlias.query.filter_by(article_id=self.article_id).delete()
            TranslationVersion.query.filter_by(translation_id=self.translation_id).delete()
            ContentTranslation.query.filter_by(id=self.translation_id).delete()
            Article.query.filter_by(id=self.article_id).delete()
            db.session.commit()

    def test_english_slug_resolves_to_same_article(self):
        with patch("internationalization.interface_ready", return_value=True):
            response = self.client.get("/en/articles/" + self.en_slug)
            self.assertEqual(response.status_code, 200)
            self.assertIn("Genetic bases of animal behaviour", response.text)
            self.assertIn(SITE_URL + "/en/articles/" + self.en_slug, response.text)

    def test_legacy_english_route_redirects_permanently(self):
        response = self.client.get("/en/artigo/" + self.pt_slug)
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.headers["Location"], "/en/articles/" + self.en_slug)

    def test_language_switch_keeps_the_same_article(self):
        response = self.client.get("/idioma/pt?next=/en/articles/" + self.en_slug)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/artigo/" + self.pt_slug)

    def test_changed_english_slug_keeps_a_permanent_alias(self):
        with app.app_context():
            db.session.add(ArticleSlugAlias(article_id=self.article_id, language="en", slug="previous-english-slug"))
            db.session.commit()
        response = self.client.get("/en/articles/previous-english-slug")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.headers["Location"], "/en/articles/" + self.en_slug)

    def test_changed_portuguese_slug_keeps_a_permanent_alias(self):
        with app.app_context():
            db.session.add(ArticleSlugAlias(article_id=self.article_id, language="pt", slug="previous-portuguese-slug"))
            db.session.commit()
        response = self.client.get("/artigo/previous-portuguese-slug")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.headers["Location"], "/artigo/" + self.pt_slug)

    def test_published_english_url_has_localized_canonical_and_hreflang(self):
        with patch("internationalization.interface_ready", return_value=True):
            response = self.client.get("/en/articles/" + self.en_slug)
        self.assertEqual(response.status_code, 200)
        self.assertIn('rel="canonical" href="' + SITE_URL + "/en/articles/" + self.en_slug, response.text)
        self.assertIn('hreflang="pt-MZ" href="' + SITE_URL + "/artigo/" + self.pt_slug, response.text)
        self.assertIn('hreflang="en" href="' + SITE_URL + "/en/articles/" + self.en_slug, response.text)
        self.assertIn('hreflang="x-default" href="' + SITE_URL + "/artigo/" + self.pt_slug, response.text)

    def test_rss_contains_published_english_item_with_canonical_url(self):
        response = self.client.get("/feed.xml")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Genetic bases of animal behaviour", response.text)
        self.assertIn(SITE_URL + "/en/articles/" + self.en_slug, response.text)
        self.assertIn("<dc:language>en</dc:language>", response.text)

    def test_duplicate_english_slug_is_rejected_by_database(self):
        from sqlalchemy.exc import IntegrityError
        with app.app_context():
            duplicate = Article(
                title="Duplicate English slug fixture",
                slug="duplicate-pt-locale-test",
                slug_en=self.en_slug,
                summary="Resumo de teste suficientemente longo.",
                status="draft", author_id=self.author_id, category_id=self.category_id,
            )
            db.session.add(duplicate)
            with self.assertRaises(IntegrityError):
                db.session.flush()
            db.session.rollback()


if __name__ == "__main__":
    unittest.main()

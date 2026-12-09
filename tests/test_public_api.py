"""Exercise the public API with isolated editorial data."""
import os
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy.exc import OperationalError

if os.getenv('PUBLIC_API_TEST_DATABASE_URL'):
    os.environ['DATABASE_URL'] = os.environ['PUBLIC_API_TEST_DATABASE_URL']
else:
    import test_platform  # Configure the isolated SQLite application database.
from app import app
from crossref_deposit import CrossrefDeposit
from extensions import limiter
from models import Article, Author, Category, Journal, db, utcnow
from news_models import NewsStory, NewsVersion
from translation_models import ContentTranslation, TranslationVersion


class PublicApiTests(unittest.TestCase):
    def setUp(self):
        self.context = app.app_context()
        self.context.push()
        self.addCleanup(self.context.pop)
        previous_limit = limiter.enabled
        limiter.enabled = False
        self.addCleanup(setattr, limiter, 'enabled', previous_limit)
        self.config = patch.dict(app.config, {'PUBLIC_API_ENABLED': True})
        self.config.start()
        self.addCleanup(self.config.stop)
        self.client = app.test_client()
        self.marker = 'api-' + uuid4().hex
        self.author = Author(name='Autoria pública', slug=self.marker, email=self.marker+'@example.test')
        self.category = Category(name=self.marker, slug=self.marker)
        db.session.add_all([self.author, self.category])
        db.session.commit()
        self.addCleanup(self.clear)
        self.objects = []

    def clear(self):
        db.session.rollback()
        for obj in reversed(self.objects):
            db.session.delete(obj)
            db.session.flush()
        db.session.delete(self.author)
        db.session.delete(self.category)
        db.session.commit()

    def add(self, obj):
        db.session.add(obj)
        db.session.flush()
        self.objects.append(obj)
        db.session.commit()
        return obj

    def article(self, status='published', **changes):
        return self.add(Article(**({
            'title': 'Artigo '+self.marker, 'slug': uuid4().hex, 'summary': 'Resumo público',
            'body': 'PRIVATE_FULL_TEXT', 'author_rel': self.author, 'category_rel': self.category,
            'status': status, 'published_at': utcnow() - timedelta(days=1),
        } | changes)))

    def news(self, language='pt', status='published', **changes):
        story = self.add(NewsStory())
        return self.add(NewsVersion(**({
            'title': 'Notícia '+self.marker, 'slug': uuid4().hex, 'summary': 'Resumo público',
            'body': 'PRIVATE_NEWS_BODY', 'review_note': 'PRIVATE_EDITOR_NOTE',
            'author': self.author, 'category': self.category, 'story_id': story.id,
            'language': language, 'status': status, 'published_at': utcnow() - timedelta(days=1),
        } | changes)))

    def check_detail(self, kind, obj, locale='pt', status=200):
        response = self.client.get(f'/api/v1/{kind}/{obj.public_id}', query_string={'lang': locale})
        self.assertEqual(response.status_code, status)
        self.assertIn('no-store', response.headers['Cache-Control'])
        return response.json

    def test_article_visibility_doi_and_no_private_fields(self):
        obj = self.article(doi='10.68731/fixture', image='https://res.cloudinary.com/test/image/upload/image.jpg?token=secret')
        for status in ('draft', 'review', 'approved', 'scheduled', 'withdrawn', 'private'):
            hidden = self.article(status)
            self.assertEqual(self.check_detail('articles', hidden, status=404),
                             self.client.get('/api/v1/articles/'+str(uuid4())).json)
        future = self.article(published_at=utcnow()+timedelta(days=1))
        self.check_detail('articles', future, status=404)
        self.check_detail('articles', self.article(published_at=None), status=404)
        response = self.client.get('/api/v1/articles', query_string={'category': self.category.slug})
        self.assertEqual(response.json['pagination']['total'], 1)
        row = response.json['data'][0]
        self.assertIsNone(row['doi'])
        self.assertIsNone(row['cover_image'])
        self.assertEqual(set(row), {'public_id', 'type', 'title', 'abstract', 'author', 'category',
                                   'published_at', 'language', 'canonical_url', 'doi', 'cover_image'})
        self.assertNotIn(self.author.email, response.text)
        self.assertNotIn('PRIVATE_FULL_TEXT', response.text)
        deposit = self.add(CrossrefDeposit(environment='test', kind='article', record_id=obj.id,
                                           doi=obj.doi, batch='test-fixture', status='registered'))
        self.assertIsNone(self.check_detail('articles', obj)['data']['doi'])
        deposit.environment = 'live'
        db.session.commit()
        self.assertEqual(self.check_detail('articles', obj)['data']['doi'], obj.doi)
        obj.doi = '10.68731/replacement'
        db.session.commit()
        self.assertIsNone(self.check_detail('articles', obj)['data']['doi'])

    def test_article_translation_requires_published_pointer(self):
        obj = self.article()
        item = self.add(ContentTranslation(kind='article', source_id=obj.id, language='en'))
        self.add(TranslationVersion(translation_id=item.id, number=1, source_hash='f'*64,
                                    content={'title': 'English edition', 'summary': 'English summary', 'body': 'PRIVATE_TRANSLATION'},
                                    source={}, report={}))
        self.check_detail('articles', obj, 'en', 404)
        item.published_version = 1
        db.session.commit()
        row = self.check_detail('articles', obj, 'en')['data']
        self.assertEqual(row['title'], 'English edition')
        self.assertTrue(row['canonical_url'].endswith('/en/artigo/'+obj.slug))
        self.assertNotIn('PRIVATE_TRANSLATION', str(row))

    def test_journal_article_uses_public_bibliographic_fields(self):
        journal = self.add(Journal(
            slug=self.marker, title='Revista', article_title='Artigo académico', summary='Resumo académico',
            field='Biologia', description='Descrição da revista', content_markdown='Texto da publicação',
            authors_data='[{"name":"Nome público","description":"PRIVATE_AUTHOR_DATA"}]',
            published=True, publication_date=date(2020, 2, 1),
        ))
        row = self.check_detail('articles', journal)['data']
        self.assertEqual(row['author'], {'name': 'Nome público'})
        self.assertNotIn('PRIVATE_AUTHOR_DATA', str(row))
        self.assertTrue(row['canonical_url'].endswith('/revistas/'+journal.slug))

    def test_sscix_news_first_five_update_and_withdrawal(self):
        items = [self.news(published_at=utcnow()-timedelta(hours=i)) for i in range(6)]
        self.news('en')
        for status in ('draft', 'review', 'reviewed', 'approved', 'withdrawn'):
            self.check_detail('news', self.news(status=status), status=404)
        self.check_detail('news', self.news(published_at=utcnow()+timedelta(days=1)), status=404)

        def feed(**options):
            from scripts.sscix_news_reference import news_feed
            query = {'category': self.category.slug} | options
            return news_feed(lambda params: self.client.get('/api/v1/news', query_string=params | query).json)

        self.assertEqual([item['public_id'] for item in feed()], [str(obj.public_id) for obj in items[:5]])
        items[0].title = 'Título corrigido'
        db.session.commit()
        self.assertEqual(feed()[0]['title'], 'Título corrigido')
        items[0].status = 'withdrawn'
        db.session.commit()
        self.assertNotIn(str(items[0].public_id), [item['public_id'] for item in feed()])
        self.check_detail('news', items[0], status=404)
        self.assertEqual(feed(page=10), [])

    def test_text_bounds_pagination_and_query_validation(self):
        first = self.news(title='<b>Sinal público</b>', summary='x'*4000)
        other = self.news(published_at=first.published_at)
        params = {'category': self.category.slug, 'per_page': 1}
        p1 = self.client.get('/api/v1/news', query_string=params).json
        p2 = self.client.get('/api/v1/news', query_string=params | {'page': 2}).json
        self.assertEqual([p1['data'][0]['public_id'], p2['data'][0]['public_id']],
                         sorted([str(first.public_id), str(other.public_id)]))
        self.assertEqual(p1['pagination']['total_pages'], 2)
        row = self.check_detail('news', first)['data']
        self.assertEqual(row['title'], 'Sinal público')
        self.assertEqual(len(row['abstract']), 2000)
        for query in ({'lang': 'es'}, {'per_page': 101}, {'page': 0}, {'q': 'a'*121},
                      {'category': '???'}, {'sort': 'body'}, {'unknown': '1'}, [('lang','pt'),('lang','en')]):
            self.assertEqual(self.client.get('/api/v1/news', query_string=query).status_code, 400)
        empty = self.client.get('/api/v1/news', query_string={'category': self.category.slug, 'lang': 'en'})
        self.assertEqual(empty.json['pagination']['total'], 0)
        self.assertNotIn('Access-Control-Allow-Origin', empty.headers)
        search = self.client.get('/api/v1/news', query_string={'category': self.category.slug, 'q': 'Sinal'})
        self.assertEqual([item['title'] for item in search.json['data']], ['Sinal público'])
        self.assertEqual(self.client.get('/api/v1/news', query_string={'q': 'a'*2050}).status_code, 414)
        self.assertEqual(self.client.post('/api/v1/news').json['error']['code'], 'METHOD_NOT_ALLOWED')
        self.assertEqual(self.client.get('/api/v1/news/'+str(first.id)).json['error']['code'], 'NOT_FOUND')

    def test_public_contract_rate_limit_and_stable_id(self):
        news = self.news('en')
        identifier = news.public_id
        news.slug = 'new-' + uuid4().hex
        db.session.commit()
        self.assertEqual(self.check_detail('news', news, 'en')['data']['public_id'], str(identifier))
        spec = self.client.get('/api/openapi.json')
        self.assertEqual(spec.status_code, 200)
        self.assertIn('/api/v1/news/{public_id}', spec.json['paths'])
        spec.close()
        self.assertEqual(self.client.get('/api/docs').status_code, 200)
        limiter.enabled = True
        try:
            for i in range(31):
                response = self.client.get('/api/v1/health', environ_overrides={'REMOTE_ADDR': '192.0.2.42'})
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.json['error']['code'], 'RATE_LIMITED')
            self.assertIn('Retry-After', response.headers)
        finally:
            limiter.enabled = False

    def test_health_errors_and_no_scheduled_writes(self):
        with patch.object(Article, 'publish_due_scheduled') as publish:
            self.assertEqual(self.client.get('/api/v1/health').json['data'], {'status': 'ok'})
            publish.assert_not_called()
        with patch.object(db.session, 'execute', side_effect=OperationalError('sql secret', {}, Exception())):
            reply = self.client.get('/api/v1/health')
        self.assertEqual(reply.status_code, 503)
        self.assertNotIn('sql secret', reply.text)
        with patch.dict(app.config, {'PUBLIC_API_ENABLED': False}):
            self.assertEqual(self.client.get('/api/v1/health').status_code, 404)

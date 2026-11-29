"""The curated catalogue never publishes or overwrites existing books."""
import unittest
import test_premium as existing
from models import db
from premium_models import PremiumContent, PremiumResource, PremiumFile
from premium_open_books import BOOKS, KEY


class OpenBookImportTests(unittest.TestCase):
    setUp = existing.PremiumTests.setUp
    tearDown = existing.PremiumTests.tearDown
    admin = existing.PremiumTests.admin

    def test_import_requires_admin(self):
        response = self.client.get('/admin/premium/catalogo/livros-abertos')
        self.assertNotEqual(response.status_code, 200)

    def test_import_drafts_is_repeatable_and_editable(self):
        self.admin()
        url = '/admin/premium/catalogo/livros-abertos'
        self.assertEqual(self.client.get(url).status_code, 200)
        for _ in range(2):
            response = self.client.post(url, data={'csrf_token':'premium-csrf','action':'create'})
            self.assertEqual(response.status_code, 302)
        imported = PremiumResource.query.filter_by(resource_type='ebook').all()
        self.assertEqual(len(imported), len(BOOKS))
        for resource in imported:
            self.assertEqual(resource.state, 'draft')
            self.assertFalse(resource.content.published)
            self.assertTrue(resource.download_allowed)
            self.assertFalse(resource.metadata_fields['rights_confirmed'])
            self.assertIn(KEY, resource.metadata_fields)
            self.assertEqual(PremiumFile.query.filter_by(content_id=resource.content_id).count(), 0)
            self.assertEqual(self.client.get('/admin/premium/conteudos/'+str(resource.content_id)).status_code, 200)
        self.assertEqual(len({r.metadata_fields[KEY] for r in imported}), len(BOOKS))

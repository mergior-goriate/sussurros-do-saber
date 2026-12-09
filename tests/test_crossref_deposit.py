"""Crossref state transitions and both editorial entry points without network traffic."""
from datetime import date, datetime
import time
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

import test_platform

from app import app
from crossref_deposit import NS, CrossrefDeposit, build_xml, deposit, interpret_log, refresh
from models import Article, Author, Category, Journal, db
from security_test_support import authenticate_test_session
import unittest


ENV = {
    "CROSSREF_ENVIRONMENT": "test",
    "CROSSREF_LOGIN": "test-role",
    "CROSSREF_PASSWORD": "fixture-secret",
    "CROSSREF_DEPOSIT_EMAIL": "editor@example.org",
}


class CrossrefDepositTests(unittest.TestCase):
    def setUp(self):
        self.context = app.app_context()
        self.context.push()
        self.addCleanup(self.context.pop)
        self.env = patch.dict("os.environ", ENV)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.article = Article(title="Água & solo", summary="Resumo do estudo", slug="crossref-deposit-article",
                               status="published", doi="10.68731/test-article",
                               author_rel=Author.query.first(), category_rel=Category.query.first(),
                               published_at=datetime(2026, 12, 9))
        self.journal = Journal(title="Revista de teste", article_title="Solo agrícola", slug="crossref-deposit-journal",
                               field="Ciência", description="Artigo de teste", published=True, issn="1234-567X",
                               doi="10.68731/test-journal", publication_date=date(2026, 12, 9),
                               authors_data='[{"name": "Maria João", "orcid": ""}]')
        db.session.add_all([self.article, self.journal])
        db.session.commit()

    def tearDown(self):
        db.session.rollback()
        CrossrefDeposit.query.filter(CrossrefDeposit.doi.in_([self.article.doi, self.journal.doi])).delete(
            synchronize_session=False)
        db.session.delete(self.article)
        db.session.delete(self.journal)
        db.session.commit()

    def test_payload_uses_the_correct_publication_type_and_escapes_xml(self):
        for kind, record, node in (
            ("article", self.article, "posted_content"),
            ("journal", self.journal, "journal/journal_article"),
        ):
            payload = build_xml(kind, record, "https://example.org/work", record.doi, "fixture", ENV["CROSSREF_DEPOSIT_EMAIL"])
            root = ET.fromstring(payload)
            n = {"x": NS}
            target = "x:body/" + "/".join("x:" + level for level in node.split("/"))
            self.assertEqual(root.findtext(target + "/x:doi_data/x:doi", namespaces=n), record.doi)
            self.assertEqual(root.findtext(target + "/x:titles/x:title", namespaces=n),
                             record.title if kind == "article" else record.article_title)

    def test_confirmation_requires_the_correct_batch_and_doi(self):
        with patch("crossref_deposit.requests.post", return_value=Mock(
            status_code=200, text="SUCCESS - Your batch submission was successfully received."
        )) as send:
            entry = deposit("article", self.article, "https://example.org/work")
            self.assertEqual(entry.status, "processing")
            self.assertTrue(send.call_args.args[0].startswith("https://test.crossref.org/"))
            with self.assertRaisesRegex(ValueError, "Já existe"):
                deposit("article", self.article, "https://example.org/work")
            self.assertEqual(send.call_count, 1)
        log = f'<doi_batch_diagnostic><batch_id>{entry.batch}</batch_id><record_diagnostic status="Success"><doi>{entry.doi}</doi></record_diagnostic></doi_batch_diagnostic>'
        self.assertIsNone(interpret_log(log.encode(), "different-batch", entry.doi))
        self.assertIsNone(interpret_log(log.encode(), entry.batch, "10.68731/different-doi"))
        with patch("crossref_deposit.requests.get", return_value=Mock(status_code=200, content=log.encode())):
            self.assertEqual(refresh(entry).status, "registered")

    def test_admin_requires_csrf_and_sends_from_each_saved_editor(self):
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(admin_authenticated=True, admin_superuser=True, csrf_token="crossref-fixture",
                           admin_last_activity_at=time.time())
            authenticate_test_session(session)
        with patch("crossref_deposit.requests.post", return_value=Mock(
            status_code=200, text="SUCCESS - Your batch submission was successfully received."
        )) as send:
            for kind, item, editor in (
                ("article", self.article, f"/admin/artigos/{self.article.id}/editar"),
                ("journal", self.journal, f"/admin/revistas/{self.journal.id}/editar"),
            ):
                route = f"/admin/crossref/{kind}/{item.id}"
                page = client.get(editor)
                self.assertIn(b"Registar DOI na Crossref", page.data, editor)
                self.assertEqual(client.post(route, data={"action": "deposit"}).status_code, 400)
                response = client.post(route, data={"action": "deposit", "csrf_token": "crossref-fixture"})
                self.assertEqual(response.status_code, 303)
                self.assertIn(b"Em processamento", client.get(editor).data)
            self.assertEqual(send.call_count, 2)

"""Authenticated XML deposits and confirmation from Crossref's submission log."""
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import uuid4
from xml.etree import ElementTree as ET

import requests
from lxml import etree
from sqlalchemy.exc import IntegrityError

from journal_metadata import journal_authors, normalize_orcid
from models import db, utcnow
from scientific_metrics_sources import normalize_doi


ORIGINS = {"test": "https://test.crossref.org", "live": "https://doi.crossref.org"}
PREFIX = "10.68731"
PUBLISHER = "Sussurros do Saber"
NS = "http://www.crossref.org/schema/5.4.0"
IN_PROGRESS = ("sending", "processing", "uncertain")


class CrossrefDeposit(db.Model):
    __table_args__ = (
        db.UniqueConstraint("environment", "kind", "record_id", name="uq_crossref_content"),
        db.UniqueConstraint("environment", "doi", name="uq_crossref_doi"),
    )

    id = db.Column(db.Integer, primary_key=True)
    environment = db.Column(db.String(4), nullable=False)
    kind = db.Column(db.String(12), nullable=False)
    record_id = db.Column(db.Integer, nullable=False)
    doi = db.Column(db.String(180), nullable=False)
    batch = db.Column(db.String(40), nullable=False)
    status = db.Column(db.String(16), nullable=False)
    detail = db.Column(db.Text, nullable=False, default="")
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow)


def environment():
    value = os.getenv("CROSSREF_ENVIRONMENT", "").strip()
    return value if value in ORIGINS else ""


def current_deposit(kind, record_id, mode=None):
    mode = mode or environment()
    if not mode:
        return None
    return CrossrefDeposit.query.filter_by(environment=mode, kind=kind, record_id=record_id).first()


def config(mode):
    if mode not in ORIGINS:
        raise ValueError("Configure primeiro o ambiente de depósito Crossref.")
    login = os.getenv("CROSSREF_LOGIN", "").strip()
    password = os.getenv("CROSSREF_PASSWORD", "")
    email = os.getenv("CROSSREF_DEPOSIT_EMAIL", "").strip()
    if not (login and password and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
        raise ValueError("As credenciais de depósito da Crossref ainda não estão configuradas no servidor.")
    return login, password, email


def own_doi(value):
    doi = normalize_doi(value)
    if not doi.startswith(PREFIX + "/"):
        raise ValueError("Guarde um DOI válido do Sussurros do Saber com o prefixo " + PREFIX + ".")
    return doi


def add(parent, tag, text=None, **attributes):
    child = ET.SubElement(parent, tag, attributes)
    child.text = text
    return child


def identifier(node, doi, url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Configure um endereço HTTPS público para o DOI.")
    data = add(node, "doi_data")
    add(data, "doi", doi)
    add(data, "resource", url)


def contributors(node, authors):
    authors = [row for row in authors if row["name"].strip()]
    if not authors:
        raise ValueError("Guarde os nomes dos autores antes de enviar o depósito.")
    people = add(node, "contributors")
    for index, author in enumerate(authors):
        name = author["name"].strip().rsplit(maxsplit=1)
        person = add(people, "person_name", sequence="first" if index == 0 else "additional",
                     contributor_role="author")
        if len(name) == 2:
            add(person, "given_name", name[0])
        add(person, "surname", name[-1])
        if author["orcid"]:
            add(person, "ORCID", normalize_orcid(author["orcid"]))


def date_element(parent, tag, date, **attributes):
    if not date:
        raise ValueError("Guarde a data de publicação antes de enviar o depósito.")
    node = add(parent, tag, **attributes)
    add(node, "month", f"{date.month:02}")
    add(node, "day", f"{date.day:02}")
    add(node, "year", str(date.year))


def build_xml(kind, record, url, doi, batch, email):
    root = ET.Element("doi_batch", {"version": "5.4.0", "xmlns": NS})
    head = add(root, "head")
    add(head, "doi_batch_id", batch)
    add(head, "timestamp", str(int(datetime.now(timezone.utc).timestamp() * 1000)))
    depositor = add(head, "depositor")
    add(depositor, "depositor_name", PUBLISHER)
    add(depositor, "email_address", email)
    add(head, "registrant", PUBLISHER)
    body = add(root, "body")

    if kind == "article":
        if not record.is_public:
            raise ValueError("Publique o artigo antes de enviar o depósito.")
        item = add(body, "posted_content", type="other")
        add(item, "group_title", PUBLISHER)
        author = record.author_rel
        contributors(item, [{"name": author.name, "orcid": author.orcid}])
        add(add(item, "titles"), "title", record.title)
        date_element(item, "posted_date", record.published_at or record.created_at)
    else:
        if not record.published:
            raise ValueError("Publique a página da revista antes de enviar o depósito.")
        journal = add(body, "journal")
        metadata = add(journal, "journal_metadata")
        add(metadata, "full_title", record.title)
        if record.issn:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{3}[0-9X]", record.issn):
                raise ValueError("Guarde um ISSN válido para a revista.")
            add(metadata, "issn", record.issn, media_type="electronic")
        if not (record.article_title or "").strip():
            identifier(metadata, doi, url)
            return ET.tostring(root, encoding="utf-8", xml_declaration=True)
        if not record.issn:
            title_doi = own_doi(os.getenv("CROSSREF_JOURNAL_TITLE_DOI", ""))
            if title_doi == doi:
                raise ValueError("O DOI do título da revista deve ser diferente do DOI do artigo.")
            identifier(metadata, title_doi, os.getenv("CROSSREF_JOURNAL_TITLE_URL", ""))
        item = add(journal, "journal_article", publication_type="full_text")
        add(add(item, "titles"), "title", record.article_title)
        contributors(item, journal_authors(record))
        date_element(item, "publication_date", record.publication_date, media_type="online")

    identifier(item, doi, url)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def deposit(kind, record, url):
    mode = environment()
    login, password, email = config(mode)
    previous = current_deposit(kind, record.id, mode)
    if previous and previous.status != "rejected":
        raise ValueError("Já existe um depósito para este conteúdo. Consulte o seu estado.")
    doi = own_doi(record.doi)
    if previous and previous.doi != doi:
        raise ValueError("Use o mesmo DOI do depósito anterior.")
    batch = "sds-" + uuid4().hex
    payload = build_xml(kind, record, url, doi, batch, email)
    if previous:
        claimed = CrossrefDeposit.query.filter_by(id=previous.id, status="rejected", batch=previous.batch).update(
            {"batch": batch, "status": "sending", "detail": "", "updated_at": utcnow()})
        if not claimed:
            db.session.rollback()
            raise ValueError("Outro editor já iniciou o envio deste depósito.")
        entry = previous
    else:
        entry = CrossrefDeposit(environment=mode, kind=kind, record_id=record.id, doi=doi, batch=batch, status="sending")
        db.session.add(entry)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise ValueError("Já existe um depósito para este conteúdo ou DOI.") from error

    try:
        response = requests.post(
            ORIGINS[mode] + "/servlet/deposit",
            data={"operation": "doMDUpload", "login_id": login, "login_passwd": password},
            files={"fname": (batch + ".xml", payload, "application/xml")},
            timeout=(5, 20), allow_redirects=False,
        )
        if response.status_code in (200, 201, 202) and "your batch submission was successfully received" in response.text.casefold():
            status, detail = "processing", "Recebido pela Crossref. Aguarda processamento."
        elif response.status_code in (400, 401, 403, 413, 429):
            status, detail = "rejected", f"A Crossref recusou o envio (HTTP {response.status_code})."
        else:
            status, detail = "uncertain", "Recepção por confirmar. Consulte o relatório antes de reenviar."
    except requests.RequestException:
        status, detail = "uncertain", "Recepção por confirmar. Consulte o relatório antes de reenviar."
    CrossrefDeposit.query.filter_by(id=entry.id, batch=batch, status="sending").update(
        {"status": status, "detail": detail, "updated_at": utcnow()})
    db.session.commit()
    return entry


def interpret_log(data, batch, doi):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    try:
        root = etree.fromstring(data, parser)
    except etree.XMLSyntaxError:
        return None
    if root.tag != "doi_batch_diagnostic" or root.findtext("batch_id") not in (batch, batch + ".xml"):
        return None
    for record in root.findall("record_diagnostic"):
        status = (record.get("status") or "").casefold()
        record_doi = normalize_doi(record.findtext("doi"))
        message = " ".join((record.findtext("msg") or "").split())[:400]
        if record_doi == doi and status in ("success", "warning"):
            return "registered", message or "Registo confirmado pela Crossref."
        if status == "failure" and record_doi in ("", doi):
            return "rejected", message or "A Crossref rejeitou este depósito."
    return None


def refresh(entry):
    if entry.status not in IN_PROGRESS:
        return entry
    login, password, _ = config(entry.environment)
    try:
        response = requests.get(
            ORIGINS[entry.environment] + "/servlet/submissionDownload",
            params={"usr": login, "pwd": password, "file_name": entry.batch + ".xml", "type": "result"},
            timeout=(5, 15), allow_redirects=False,
        )
    except requests.RequestException:
        return entry
    if response.status_code != 200:
        return entry
    result = interpret_log(response.content, entry.batch, entry.doi)
    if result:
        status, detail = result
        detail = detail.replace(password, "[oculto]") if password else detail
        CrossrefDeposit.query.filter(
            CrossrefDeposit.id == entry.id, CrossrefDeposit.batch == entry.batch,
            CrossrefDeposit.status.in_(IN_PROGRESS),
        ).update({"status": status, "detail": detail, "updated_at": utcnow()})
        db.session.commit()
    return entry

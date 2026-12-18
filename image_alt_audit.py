"""Read-only audit of editorial image alternative text.

Run with: flask audit-image-alt [--format json|csv]
The report identifies metadata issues; visual correspondence still requires human review.
"""
import argparse
import csv
import json
import re
import sys

from models import Article, Journal
from translation_models import ContentTranslation, TranslationVersion

MARKDOWN_IMAGE = re.compile(r"!\[([^\]]*)\]\((https?://[^\s)]+|/[^\s)]+)(?:\s+[^)]*)?\)")
HTML_IMAGE = re.compile(r"<img\b([^>]*)>", re.I | re.S)
HTML_ALT = re.compile(r"\balt\s*=\s*(['\"])(.*?)\1", re.I | re.S)
GENERIC = re.compile(
    r"^(?:imagem|fotografia|foto|image|photo|picture|imagem de apoio|"
    r"imagem científica|capa do artigo)(?:\s+(?:de|do|da|for|of).*)?$",
    re.I,
)


def _issue(record, language, location, alt, image_url):
    value = (alt or "").strip()
    if not value:
        return dict(record=record, language=language, location=location,
                    issue="empty-alt-review", alt="", image=image_url)
    if len(value) > 300:
        return dict(record=record, language=language, location=location,
                    issue="alt-too-long", alt=value, image=image_url)
    if GENERIC.fullmatch(value):
        return dict(record=record, language=language, location=location,
                    issue="generic-alt", alt=value, image=image_url)
    return None


def audit():
    rows = []
    for article in Article.query.order_by(Article.id):
        record = f"article:{article.id}:{article.slug}"
        if article.image:
            if not (article.image_alt or "").strip():
                rows.append(dict(record=record, language="pt", location="cover",
                                 issue="missing-cover-alt", alt="", image=article.image))
            else:
                issue = _issue(record, "pt", "cover", article.image_alt, article.image)
                if issue:
                    rows.append(issue)
            if article.slug_en and article.image_alt_en:
                issue = _issue(record, "en", "cover", article.image_alt_en, article.image)
                if issue:
                    rows.append(issue)
            elif article.slug_en:
                rows.append(dict(record=record, language="en", location="cover",
                                 issue="missing-cover-alt", alt="", image=article.image))
        body = article.body or ""
        for number, match in enumerate(MARKDOWN_IMAGE.finditer(body), 1):
            issue = _issue(record, "source", f"body-image:{number}", match.group(1), match.group(2))
            if issue:
                rows.append(issue)
        for number, match in enumerate(HTML_IMAGE.finditer(body), 1):
            alt_match = HTML_ALT.search(match.group(1))
            alt = alt_match.group(2) if alt_match else None
            issue = _issue(record, "source", f"body-html-image:{number}", alt, "")
            if issue:
                issue["issue"] = "missing-alt" if alt is None else issue["issue"]
                rows.append(issue)
    for journal in Journal.query.order_by(Journal.id):
        if journal.cover_image:
            if not (journal.cover_alt or "").strip():
                rows.append(dict(record=f"journal:{journal.id}:{journal.slug}", language="pt",
                                 location="cover", issue="missing-cover-alt", alt="",
                                 image=journal.cover_image))
            else:
                issue = _issue(f"journal:{journal.id}:{journal.slug}", "pt",
                               "cover", journal.cover_alt, journal.cover_image)
                if issue:
                    rows.append(issue)
    seen = {}
    for row in rows:
        value = (row.get("language"), (row.get("alt") or "").strip().casefold())
        if value[1]:
            seen.setdefault(value, []).append(row)
    for (language, alt), matches in seen.items():
        if len(matches) > 1:
            for row in matches:
                row["duplicate_count"] = len(matches)
                if row["issue"] == "empty-alt-review":
                    continue
                row["issue"] = "duplicate-alt"
    return rows


def register(app):
    @app.cli.command("audit-image-alt")
    def audit_image_alt():
        """Export a read-only report of image ALT metadata issues."""
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--format", choices=("json", "csv"), default="json")
        try:
            options, _ = parser.parse_known_args(sys.argv[2:])
            rows = audit()
            if options.format == "csv":
                fields = ("record", "language", "location", "issue", "alt", "image", "duplicate_count")
                writer = csv.DictWriter(sys.stdout, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
            else:
                print(json.dumps(rows, ensure_ascii=False, indent=2))
        except Exception as error:
            raise app.cli.ClickException(str(error)) from error

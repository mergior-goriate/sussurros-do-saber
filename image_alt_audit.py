"""Read-only audit of editorial image alternative text.

Run with: flask audit-image-alt [--format json|csv]
The report identifies metadata issues; visual correspondence still requires human review.
"""
import csv
import json
import re
import sys
from pathlib import Path
import click
from flask import current_app

from models import Article, Journal
from translation_models import ContentTranslation, TranslationVersion

MARKDOWN_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^\s)]+)(?:\s+[^)]*)?\)")
HTML_IMAGE = re.compile(r"<img\b([^>]*)>", re.I | re.S)
HTML_ALT = re.compile(r"\balt\s*=\s*(['\"])(.*?)\1", re.I | re.S)
GENERIC = re.compile(
    r"^(?:imagem(?: de (?:apoio|capa))?|fotografia|foto|image|photo|picture|"
    r"imagem científica|capa do artigo)(?:\s*[:\-].*|\s+(?:de|do|da|for|of).*)?$",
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
    issues = []
    candidates = []

    def inspect_image(record, language, location, alt, image_url, cover=False):
        value = (alt or "").strip()
        candidates.append((record, language, location, value, image_url))
        if not value:
            issues.append(dict(record=record, language=language, location=location,
                               issue="missing-cover-alt" if cover else "empty-alt-review",
                               alt="", image=image_url))
        elif len(value) > 300:
            issues.append(dict(record=record, language=language, location=location,
                               issue="alt-too-long", alt=value, image=image_url))
        elif GENERIC.fullmatch(value):
            issues.append(dict(record=record, language=language, location=location,
                               issue="generic-alt", alt=value, image=image_url))

    for article in Article.query.order_by(Article.id):
        record = f"article:{article.id}:{article.slug}"
        translation = ContentTranslation.query.filter_by(
            kind="article", source_id=article.id, language="en"
        ).filter(ContentTranslation.published_version.isnot(None)).first()
        if article.image:
            inspect_image(record, "pt", "cover", article.image_alt, article.image, cover=True)
            if translation:
                inspect_image(record, "en", "cover", article.image_alt_en, article.image, cover=True)
        for number, match in enumerate(MARKDOWN_IMAGE.finditer(article.body or ""), 1):
            inspect_image(record, "pt", f"body-image:{number}", match.group(1), match.group(2))
        for number, match in enumerate(HTML_IMAGE.finditer(article.body or ""), 1):
            alt_match = HTML_ALT.search(match.group(1))
            inspect_image(record, "pt", f"body-html-image:{number}",
                          alt_match.group(2) if alt_match else None, "")
        if translation:
            translated = TranslationVersion.query.filter_by(
                translation_id=translation.id, number=translation.published_version
            ).first()
            translated_body = (translated.content or {}).get("body", "") if translated else ""
            for number, match in enumerate(MARKDOWN_IMAGE.finditer(translated_body), 1):
                inspect_image(record, "en", f"body-image:{number}", match.group(1), match.group(2))
            for number, match in enumerate(HTML_IMAGE.finditer(translated_body), 1):
                alt_match = HTML_ALT.search(match.group(1))
                inspect_image(record, "en", f"body-html-image:{number}",
                              alt_match.group(2) if alt_match else None, "")

    for journal in Journal.query.order_by(Journal.id):
        if not journal.cover_image:
            continue
        record = f"journal:{journal.id}:{journal.slug}"
        inspect_image(record, "pt", "cover", journal.cover_alt, journal.cover_image, cover=True)
        translation = ContentTranslation.query.filter_by(
            kind="journal", source_id=journal.id, language="en"
        ).filter(ContentTranslation.published_version.isnot(None)).first()
        if translation:
            inspect_image(record, "en", "cover", journal.cover_alt_en, journal.cover_image, cover=True)

    # Inspect reusable components and institutional/category templates as source.
    # Jinja expressions are reported, not interpreted as evidence of visual content.
    template_root = Path(current_app.root_path) / "templates"
    for template_path in sorted(template_root.rglob("*.html")):
        relative = str(template_path.relative_to(current_app.root_path))
        source_text = template_path.read_text(encoding="utf-8")
        for number, match in enumerate(HTML_IMAGE.finditer(source_text), 1):
            tag = match.group(1)
            alt_match = HTML_ALT.search(tag)
            src_match = re.search(r"\\bsrc\\s*=\\s*(['\\\"])(.*?)\\1", tag, re.I | re.S)
            image_url = src_match.group(2) if src_match else ""
            if not alt_match:
                issues.append(dict(record=f"template:{relative}", language="template",
                                   location=f"img:{number}", issue="missing-alt",
                                   alt="", image=image_url))
                continue
            alt = alt_match.group(2).strip()
            if not alt:
                issues.append(dict(record=f"template:{relative}", language="template",
                                   location=f"img:{number}", issue="empty-alt-review",
                                   alt="", image=image_url))
            elif re.search(r"(?:Imagem de apoio|Imagem de capa|Capa de )", alt, re.I):
                issues.append(dict(record=f"template:{relative}", language="template",
                                   location=f"img:{number}", issue="generic-alt-template",
                                   alt=alt, image=image_url))

    grouped = {}
    for record, language, location, alt, image_url in candidates:
        if alt:
            grouped.setdefault((language, alt.casefold()), []).append(
                (record, location, alt, image_url)
            )
    existing = {(row["record"], row["language"], row["location"]) for row in issues}
    for (language, _), matches in grouped.items():
        if len(matches) < 2:
            continue
        for record, location, alt, image_url in matches:
            key = (record, language, location)
            if key not in existing:
                issues.append(dict(record=record, language=language, location=location,
                                   issue="duplicate-alt", alt=alt, image=image_url))
            else:
                for row in issues:
                    if (row["record"], row["language"], row["location"]) == key:
                        row["issue"] = "duplicate-alt"
                        row["duplicate_count"] = len(matches)
    return issues


def register(app):
    @app.cli.command("audit-image-alt")
    @click.option("--format", "output_format", type=click.Choice(("json", "csv")), default="json")
    def audit_image_alt(output_format):
        """Export a read-only report of image ALT metadata issues."""
        rows = audit()
        if output_format == "csv":
            fields = ("record", "language", "location", "issue", "alt", "image", "duplicate_count")
            writer = csv.DictWriter(sys.stdout, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        else:
            click.echo(json.dumps(rows, ensure_ascii=False, indent=2))

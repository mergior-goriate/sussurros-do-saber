"""Database projections for the public catalogue. Never load private model fields."""
from sqlalchemy import String, and_, cast, func, literal, null, select

from crossref_deposit import CrossrefDeposit
from models import Article, Author, Category, Journal, utcnow
from news_models import NewsVersion
from translation_models import ContentTranslation, TranslationVersion


def publication_rows(kind, language, category=None, search=None):
    """Return a single selectable for listings and details."""
    if kind == 'news':
        statements = [news_rows(language)]
    else:
        statements = [article_rows(language)]
        if category is None:
            statements.append(journal_rows(language))
    projection = statements[0] if len(statements) == 1 else statements[0].union_all(*statements[1:])
    rows = projection.subquery()
    query = select(rows).where(rows.c.public_id.is_not(None), func.trim(rows.c.title) != '')
    if category is not None:
        query = query.where(rows.c.category_slug == category)
    if search:
        query = query.where(
            rows.c.title.icontains(search, autoescape=True) |
            rows.c.abstract.icontains(search, autoescape=True),
        )
    return query, rows.c


def translated_fields(model, kind):
    join = (
        ContentTranslation.source_id == model.id,
        ContentTranslation.kind == kind,
        ContentTranslation.language == 'en',
    )
    version = (
        TranslationVersion.translation_id == ContentTranslation.id,
        TranslationVersion.number == ContentTranslation.published_version,
    )
    return join, version


def doi_join(model, kind):
    return (
        CrossrefDeposit.record_id == model.id,
        CrossrefDeposit.kind == kind,
        CrossrefDeposit.environment == 'live',
        CrossrefDeposit.status == 'registered',
    )


def columns(source, model, title, abstract, author, category_name, category_slug, date, image, doi, saved_doi):
    return (
        literal(source).label('source'), model.public_id.label('public_id'),
        model.slug.label('slug'), func.substr(title, 1, 300).label('title'),
        func.substr(abstract, 1, 2000).label('abstract'), author.label('author'),
        category_name.label('category'), category_slug.label('category_slug'),
        func.substr(cast(date, String), 1, 19).label('published_at'), image.label('image'), doi.label('doi'),
        saved_doi.label('saved_doi'),
    )


def article_rows(language):
    title, abstract = Article.title, Article.summary
    if language == 'en':
        title = TranslationVersion.content['title'].as_string()
        abstract = TranslationVersion.content['summary'].as_string()
    query = select(*columns(
        'article', Article, title, abstract, Author.name, Category.name, Category.slug,
        Article.published_at, Article.image, CrossrefDeposit.doi, Article.doi,
    )).select_from(Article).join(Author, Article.author_id == Author.id).join(
        Category, Article.category_id == Category.id,
    ).outerjoin(CrossrefDeposit, and_(*doi_join(Article, 'article'))).where(
        Article.public_clause(), Article.published_at <= utcnow(),
    )
    return join_translation(query, Article, 'article') if language == 'en' else query


def journal_rows(language):
    title, abstract = Journal.article_title, Journal.summary
    if language == 'en':
        title = TranslationVersion.content['article_title'].as_string()
        abstract = TranslationVersion.content['summary'].as_string()
    query = select(*columns(
        'journal', Journal, title, abstract, func.substr(Journal.authors_data, 1, 28000),
        null(), null(), cast(Journal.publication_date, String) + literal(' 00:00:00'), Journal.cover_image, CrossrefDeposit.doi, Journal.doi,
    )).select_from(Journal).outerjoin(CrossrefDeposit, and_(*doi_join(Journal, 'journal'))).where(
        Journal.published.is_(True), Journal.publication_date <= utcnow().date(),
        func.trim(Journal.content_markdown) != '',
    )
    return join_translation(query, Journal, 'journal') if language == 'en' else query


def news_rows(language):
    return select(*columns(
        'news', NewsVersion, NewsVersion.title, NewsVersion.summary, Author.name,
        Category.name, Category.slug, NewsVersion.published_at, NewsVersion.image, null(), null(),
    )).select_from(NewsVersion).outerjoin(Author, NewsVersion.author_id == Author.id).outerjoin(
        Category, NewsVersion.category_id == Category.id,
    ).where(NewsVersion.public_clause(language))


def join_translation(query, model, kind):
    join, version = translated_fields(model, kind)
    return query.join(ContentTranslation, and_(*join)).join(TranslationVersion, and_(*version))

"""Versioned, read-only public metadata API."""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from bleach import clean
from flask import Blueprint, abort, current_app, jsonify, request, send_file, url_for
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from extensions import limiter
from i18n_catalog import EN
from models import Category, db
from scientific_metrics_sources import normalize_doi

from .queries import publication_rows

bp = Blueprint('public_api', __name__, url_prefix='/api')
PUBLIC_PATHS = {'/api/docs', '/api/openapi.json'}
SPEC = Path(__file__).with_name('openapi.json')
META = {'api_version': 'v1'}
ERRORS = {
    400: ('INVALID_PARAMETER', 'Um ou mais parâmetros são inválidos.'),
    404: ('NOT_FOUND', 'Publicação ou recurso indisponível.'),
    405: ('METHOD_NOT_ALLOWED', 'Método não permitido.'),
    414: ('URI_TOO_LONG', 'O endereço excede o limite permitido.'),
    429: ('RATE_LIMITED', 'Limite temporário de pedidos atingido.'),
    500: ('INTERNAL_ERROR', 'O serviço encontrou um erro interno.'),
    503: ('UNAVAILABLE', 'O serviço está temporariamente indisponível.'),
}


def is_api_path(path):
    return path == '/api/v1' or path.startswith('/api/v1/') or path in PUBLIC_PATHS


def install(app, origin):
    app.config.setdefault('PUBLIC_API_ORIGIN', origin)
    app.config.setdefault('PUBLIC_API_ENABLED', os.environ.get('PUBLIC_API_ENABLED', 'false').lower() == 'true')
    app.register_blueprint(bp)

    @app.after_request
    def public_api_headers(response):
        if not is_api_path(request.path):
            return response
        if response.status_code >= 400 and not response.headers.pop('X-Public-API-Error', None):
            status = response.status_code
            formatted = error_response(status)
            for name in ('Allow', 'Retry-After'):
                if name in response.headers:
                    formatted.headers[name] = response.headers[name]
            response = formatted
            response.headers.pop('X-Public-API-Error', None)
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        return response


@bp.before_request
def validate_request():
    if not current_app.config['PUBLIC_API_ENABLED']:
        abort(404)
    if len(request.query_string) > 2048:
        abort(414)


@bp.errorhandler(HTTPException)
def http_error(error):
    return error_response(error.code)


@bp.errorhandler(SQLAlchemyError)
def database_error(error):
    db.session.rollback()
    current_app.logger.warning('Public API database operation failed (%s)', type(error).__name__)
    return error_response(503)


@bp.errorhandler(Exception)
def unexpected_error(error):
    db.session.rollback()
    current_app.logger.error('Public API operation failed (%s)', type(error).__name__)
    return error_response(500)


def error_response(status):
    code, message = ERRORS.get(status, ('REQUEST_FAILED', 'Não foi possível processar o pedido.'))
    response = jsonify(success=False, error={'code': code, 'message': message})
    response.status_code = status
    response.headers['X-Public-API-Error'] = '1'
    if status == 429:
        active_limit = limiter.current_limit
        wait = active_limit.reset_at - int(time.time()) if active_limit else 60
        response.headers['Retry-After'] = str(max(1, wait))
    return response


def read_options(*allowed):
    if any(name not in allowed or len(values) != 1 for name, values in request.args.lists()):
        abort(400)
    lang = request.args.get('lang', 'pt')
    if lang not in {'pt', 'en'}:
        abort(400)
    if lang == 'en' and os.getenv('I18N_ENABLED', 'true') != 'true':
        return None
    return lang


def positive(name, default, maximum):
    value = request.args.get(name, str(default))
    if not re.fullmatch(r'[1-9][0-9]{0,4}', value) or int(value) > maximum:
        abort(400)
    return int(value)


def read_timeout():
    if db.session.get_bind().dialect.name == 'postgresql':
        db.session.execute(text("SET LOCAL statement_timeout = '2000ms'"))


def plain(value, length):
    return ' '.join(clean(value or '', tags=[], attributes={}, strip=True).split())[:length]


def public_cover(value):
    if not value or not re.fullmatch(
        r'https://res\.cloudinary\.com/[A-Za-z0-9_-]+/image/upload/[A-Za-z0-9_./-]+\.(?:jpe?g|png|webp|avif)',
        value, re.I,
    ):
        return None
    path = urlsplit(value).path
    if any(part.startswith('s--') or part in {'.', '..', 'authenticated', 'private', 'premium-private'} for part in path.split('/')):
        return None
    return value


def author_name(row):
    if row.source == 'journal':
        try:
            authors = json.loads(row.author or '[]')
        except (TypeError, ValueError, RecursionError):
            return None
        row_author = authors[0] if isinstance(authors, list) and authors else None
        value = row_author.get('name') if isinstance(row_author, dict) else None
        return plain(value, 120) if isinstance(value, str) and '@' not in value else None
    return plain(row.author, 120) if row.author and '@' not in row.author else None


def serialize(row, kind, lang):
    endpoint = {'article': 'article', 'journal': 'journal_detail', 'news': 'news.detail'}[row.source]
    canonical = current_app.config['PUBLIC_API_ORIGIN'] + url_for(
        endpoint, slug=row.slug, _language='en' if lang == 'en' else None,
    )
    date = datetime.fromisoformat(row.published_at).replace(tzinfo=timezone.utc)
    author = author_name(row)
    category = EN.get(row.category, row.category) if lang == 'en' else row.category
    doi = normalize_doi(row.saved_doi) if row.doi else None
    return {
        'public_id': str(row.public_id), 'type': kind, 'title': plain(row.title, 300),
        'abstract': plain(row.abstract, 2000), 'author': {'name': author} if author else None,
        'category': {'name': plain(category, 80)} if category else None,
        'published_at': date.isoformat(timespec='seconds').replace('+00:00', 'Z'),
        'language': lang, 'canonical_url': canonical,
        'doi': doi if doi and doi == row.doi else None,
        'cover_image': public_cover(row.image),
    }


@bp.get('/v1/articles', defaults={'kind': 'article'})
@bp.get('/v1/news', defaults={'kind': 'news'})
@limiter.shared_limit('60 per minute; 600 per hour', scope='public-api-v1')
def listing(kind):
    lang = read_options('lang', 'category', 'page', 'per_page', 'q', 'sort')
    page = positive('page', 1, 1000)
    per_page = positive('per_page', 20, 100)
    category = request.args.get('category')
    search = request.args.get('q', '').strip()
    order = request.args.get('sort', 'newest')
    if len(search) > 120 or order not in {'newest', 'oldest'}:
        abort(400)
    read_timeout()
    if category is not None and (
        not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,89}', category) or
        not db.session.scalar(select(Category.slug).where(Category.slug == category))
    ):
        abort(400)
    total, data = 0, []
    if lang:
        query, fields = publication_rows(kind, lang, category, search)
        total = db.session.scalar(select(func.count()).select_from(query.subquery()))
        date_order = fields.published_at.desc() if order == 'newest' else fields.published_at.asc()
        page_query = query.order_by(date_order, fields.public_id).limit(per_page).offset((page - 1) * per_page)
        data = [serialize(row, kind, lang) for row in db.session.execute(page_query)]
    return jsonify(success=True, data=data, meta=META, pagination={
        'page': page, 'per_page': per_page, 'total': total, 'total_pages': (total + per_page - 1) // per_page,
    })


@bp.get('/v1/articles/<uuid:public_id>', defaults={'kind': 'article'})
@bp.get('/v1/news/<uuid:public_id>', defaults={'kind': 'news'})
@limiter.shared_limit('60 per minute; 600 per hour', scope='public-api-v1')
def detail(kind, public_id: UUID):
    lang = read_options('lang')
    if not lang:
        abort(404)
    read_timeout()
    query, fields = publication_rows(kind, lang)
    row = db.session.execute(query.where(fields.public_id == public_id).limit(1)).first()
    if row is None:
        abort(404)
    return jsonify(success=True, data=serialize(row, kind, lang), meta=META)


@bp.get('/v1/health')
@limiter.limit('30 per minute')
def health():
    read_options()
    read_timeout()
    db.session.execute(text('SELECT 1'))
    return jsonify(success=True, data={'status': 'ok'}, meta=META)


@bp.get('/openapi.json')
@limiter.limit('30 per minute')
def openapi():
    read_options()
    return send_file(SPEC, mimetype='application/json', conditional=False)


@bp.get('/docs')
@limiter.limit('30 per minute')
def documentation():
    read_options()
    return (
        '<!doctype html><html lang="pt"><meta charset="utf-8">'
        '<title>API pública v1 · Sussurros do Saber</title><main>'
        '<h1>API pública v1</h1><p>Metadados de publicações do Sussurros do Saber.</p>'
        '<p><a href="/api/openapi.json">Especificação OpenAPI (JSON)</a></p>'
        '<p>Atribua a fonte e use a ligação canónica de cada publicação. Não reutilize respostas depois de uma retirada.</p>'
        '</main></html>'
    )

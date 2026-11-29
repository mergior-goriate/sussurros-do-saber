"""Curated, administrator-controlled import of open-licensed books.

No network operation takes place during catalogue browsing or application startup.
"""
import io
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import abort, flash, redirect, render_template, request, url_for
from werkzeug.datastructures import FileStorage

from admin import validate_csrf
from extensions import limiter
from models import db
from premium_access import required
from premium_models import PremiumContent, PremiumResource, PremiumFile
from premium_resources import save_file

BOOKS = [
    {
        "key": "educacao-diversidade",
        "title": "Educação e sua diversidade",
        "category": "Educação",
        "edition": "pt",
        "author": "Arlete Ramos dos Santos; Julia Maria da Silva Oliveira; Lívia Andrade Coelho",
        "publisher": "Editus",
        "year": "",
        "isbn": "9788574554891",
        "doi": "10.7476/9788574554891",
        "license": "CC BY 4.0",
        "source": "https://books.scielo.org/id/8t823",
        "pdf": "https://books.scielo.org/id/8t823/pdf/santos-9788574554891.pdf",
        "summary": "Estudos sobre diversidade, educação e práticas pedagógicas."
    },
    {
        "key": "profc-iamb",
        "title": "As múltiplas faces do PROFCIAMB: impactos nas ciências ambientais",
        "category": "Ciências ambientais",
        "edition": "pt",
        "author": "J. M. Chaves; M. C. Nolasco; A. L. B. Nascimento; M. C. S. Carmo (orgs.)",
        "publisher": "UEFS Editora",
        "year": "2021",
        "isbn": "9786589524021",
        "doi": "10.7476/9786589524946",
        "license": "CC BY 4.0",
        "source": "https://books.scielo.org/id/8jms4/pdf/chaves-9786589524946.pdf",
        "pdf": "https://books.scielo.org/id/8jms4/pdf/chaves-9786589524946.pdf",
        "summary": "Colectânea de estudos sobre educação ambiental e ciências ambientais."
    },
    {
        "key": "heuristica",
        "title": "Arquimedes, Pappus, Descartes e Polya: quatro episódios da história da heurística",
        "category": "Matemática",
        "edition": "pt",
        "author": "Inocêncio Fernandes Balieiro Filho",
        "publisher": "Editora UNESP",
        "year": "2017",
        "isbn": "9788595461765",
        "doi": "10.7476/9788595461765",
        "license": "CC BY 4.0",
        "source": "https://books.scielo.org/id/mvxd6/pdf/balieiro-9788595461765.pdf",
        "pdf": "https://books.scielo.org/id/mvxd6/pdf/balieiro-9788595461765.pdf",
        "summary": "História da heurística e da resolução de problemas matemáticos."
    },
    {
        "key": "python",
        "title": "Programming for Computations – Python",
        "category": "Programação científica",
        "edition": "en",
        "author": "Svein Linge; Hans Petter Langtangen",
        "publisher": "Springer",
        "year": "2020",
        "isbn": "9783030168773",
        "doi": "10.1007/978-3-030-16877-3",
        "license": "CC BY 4.0",
        "source": "https://link.springer.com/book/10.1007/978-3-030-16877-3",
        "pdf": "https://link.springer.com/content/pdf/10.1007/978-3-030-16877-3.pdf",
        "summary": "Introduction to scientific programming and numerical simulations with Python (second edition)."
    },
    {
        "key": "d2l",
        "title": "Dive into Deep Learning",
        "category": "Inteligência artificial",
        "edition": "en",
        "author": "",
        "publisher": "",
        "year": "",
        "isbn": "",
        "doi": "",
        "license": "CC BY-SA 4.0",
        "source": "https://d2l.ai/",
        "pdf": "",
        "summary": "Open textbook on deep learning. The text and code have distinct licences; verify the exact edition and third-party material before uploading."
    },
    {
        "key": "openintro",
        "title": "OpenIntro Statistics",
        "category": "Estatística",
        "edition": "en",
        "author": "David Diez; Christopher Barr; Mine Çetinkaya-Rundel",
        "publisher": "OpenIntro",
        "year": "2019",
        "isbn": "",
        "doi": "",
        "license": "CC BY-SA 3.0",
        "source": "https://openintro.org/book/os/",
        "pdf": "",
        "summary": "Introduction to statistics, fourth edition. The publisher excludes certain branding and cover materials from its open licence."
    },
    {
        "key": "computational-thinking",
        "title": "Computational Thinking Education",
        "category": "Educação e informática",
        "edition": "en",
        "author": "Siu-Cheung Kong; Harold Abelson (eds.)",
        "publisher": "Springer",
        "year": "2019",
        "isbn": "9789811365287",
        "doi": "10.1007/978-981-13-6528-7",
        "license": "CC BY 4.0",
        "source": "https://link.springer.com/book/10.1007/978-981-13-6528-7",
        "pdf": "https://link.springer.com/content/pdf/10.1007/978-981-13-6528-7.pdf",
        "summary": "Research and teaching approaches for computational thinking."
    },
    {
        "key": "finite-difference",
        "title": "Finite Difference Computing with PDEs",
        "category": "Matemática computacional",
        "edition": "en",
        "author": "Hans Petter Langtangen; Svein Linge",
        "publisher": "Springer",
        "year": "2017",
        "isbn": "9783319554563",
        "doi": "10.1007/978-3-319-55456-3",
        "license": "CC BY 4.0",
        "source": "https://link.springer.com/book/10.1007/978-3-319-55456-3",
        "pdf": "https://link.springer.com/content/pdf/10.1007/978-3-319-55456-3.pdf",
        "summary": "Numerical methods for partial differential equations."
    },
    {
        "key": "earth-observation",
        "title": "Earth Observation Open Science and Innovation",
        "category": "Ciências da Terra",
        "edition": "en",
        "author": "Pierre-Philippe Mathieu; Christoph Aubrecht (eds.)",
        "publisher": "Springer",
        "year": "2018",
        "isbn": "9783319656335",
        "doi": "10.1007/978-3-319-65633-5",
        "license": "CC BY 4.0",
        "source": "https://link.springer.com/book/10.1007/978-3-319-65633-5",
        "pdf": "https://link.springer.com/content/pdf/10.1007/978-3-319-65633-5.pdf",
        "summary": "Open science and innovation in Earth observation."
    }
]

LICENCES = {
    'CC BY 4.0': 'https://creativecommons.org/licenses/by/4.0/',
    'CC BY-SA 4.0': 'https://creativecommons.org/licenses/by-sa/4.0/',
    'CC BY-SA 3.0': 'https://creativecommons.org/licenses/by-sa/3.0/',
}
KEY = 'open_books_import_id'
MAX_PDF = 25 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def existing(book):
    # The stable provenance key remains in metadata when the administrator edits
    # the title, category or other bibliographic fields.
    return PremiumResource.query.filter(
        PremiumResource.metadata_fields[KEY].as_string() == book['key']
    ).first()


def create_draft(book):
    from premium import audit
    prior = existing(book)
    if prior:
        return prior, False
    # Do not replace a manually catalogued book with the same title.
    prior_item = PremiumContent.query.filter_by(title=book['title']).first()
    if prior_item:
        return None, False
    licence_url = LICENCES[book['license']]
    body = (
        book['summary'] + '\n\n'
        + '[Fonte oficial e edição original](' + book['source'] + ')\n\n'
        + 'Licença declarada: [' + book['license'] + '](' + licence_url + '). '
        + 'A utilização comercial não elimina os direitos de redistribuição do leitor. '
        + 'Verificar a edição, créditos e excepções aplicáveis a materiais de terceiros.\n'
    )
    item = PremiumContent(title=book['title'], summary=book['summary'],
                          category=book['category'], body=body, kind='course',
                          published=False, open_access_required=False)
    db.session.add(item)
    db.session.flush()
    resource = PremiumResource(
        content_id=item.id, resource_type='ebook', state='draft',
        download_allowed=True, metadata_fields={
            KEY: book['key'], 'author': book['author'],
            'science_area': book['category'], 'language': 'Português' if book['edition']=='pt' else 'English',
            'edition': book['edition'], 'publisher': book['publisher'], 'year': book['year'],
            'isbn': book['isbn'], 'doi': book['doi'],
            'license': book['license'] + ' — ' + licence_url + ' (excepto materiais assinalados separadamente).',
            'rights_confirmed': False,
        }, plan_ids=[], featured=False, certificate_enabled=False)
    db.session.add(resource)
    audit('open_book.import', item, {'source': book['source'], 'licence': book['license']})
    return resource, True


def download_pdf(book):
    # Only a fixed publisher URL from BOOKS is ever passed to this function.
    # Never accept an administrator-supplied URL, follow redirects, or relax TLS.
    url = book['pdf']
    if not url or url not in {entry['pdf'] for entry in BOOKS if entry['pdf']}:
        raise ValueError('Esta edição exige descarregamento manual na fonte oficial.')
    try:
        with build_opener(NoRedirect()).open(
            Request(url, headers={'User-Agent': 'Sussurros-do-Saber/1.0', 'Accept': 'application/pdf'}),
            timeout=15
        ) as response:
            payload = response.read(MAX_PDF + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise ValueError('A fonte não disponibilizou o PDF agora. Descarregue-o na página oficial e anexe-o pelo editor.') from exc
    if len(payload) > MAX_PDF or not payload.startswith(b'%PDF-'):
        raise ValueError('PDF inválido ou superior a 25 MB. Utilize outra edição autorizada no editor.')
    return FileStorage(stream=io.BytesIO(payload), filename=book['key']+'.pdf',
                       content_type='application/pdf')


def install_open_books(admin):
    @admin.route('/catalogo/livros-abertos', methods=['GET', 'POST'])
    @required('content')
    @limiter.limit('30 per hour', methods=['POST'])
    def open_books():
        from premium import audit, commit
        if request.method == 'POST':
            validate_csrf()
            action = request.form.get('action')
            if action == 'create':
                count = sum(create_draft(book)[1] for book in BOOKS)
                commit()
                flash(f'{count} rascunho(s) criado(s). Os registos existentes não foram alterados.', 'success')
            elif action == 'attach':
                book = next((b for b in BOOKS if b['key'] == request.form.get('book')), None)
                if not book:
                    abort(400)
                resource = existing(book)
                if not resource or resource.state != 'draft':
                    abort(409, description='Anexe o PDF apenas ao rascunho importado.')
                item = resource.content
                if PremiumFile.query.filter_by(content_id=item.id,role='attachment').first():
                    abort(409, description='Já existe um documento. Utilize o editor para o substituir.')
                try:
                    upload = download_pdf(book)
                    save_file(item, upload, 'attachment')
                    audit('open_book.attach', item, {'source': book['pdf']})
                    commit()
                    flash('PDF original anexado ao rascunho. Confira os direitos antes de publicar.', 'success')
                except ValueError as exc:
                    db.session.rollback()
                    flash(str(exc), 'error')
            else:
                abort(400)
            return redirect(url_for('premium_admin.open_books'))
        rows = []
        for book in BOOKS:
            resource = existing(book)
            attached = bool(resource and PremiumFile.query.filter_by(content_id=resource.content_id,role='attachment').first())
            rows.append((book, resource, attached))
        return render_template('admin/premium_open_books.html', rows=rows, licences=LICENCES)

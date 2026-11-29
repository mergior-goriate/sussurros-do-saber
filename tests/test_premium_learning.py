"""Premium-only resource, learning, delegation and scheduling integration tests."""
import io
import json
import secrets
import zipfile
import unittest
from datetime import timedelta
from unittest.mock import patch

from bs4 import BeautifulSoup
from reportlab.pdfgen.canvas import Canvas
from werkzeug.datastructures import FileStorage
from sqlalchemy import create_engine, inspect, text

import test_premium as existing
from app import app
from models import db, utcnow, AdminUser
from premium_models import (PremiumContent, PremiumResource, PremiumFile, PremiumLesson, PremiumProgress,
    PremiumEvent, PremiumRegistration, PremiumCertificate, PremiumCollectionItem, PremiumSetting,
    PremiumStaff, PremiumPlanTerms, PremiumCategory, PremiumUsage, PremiumPlan, PremiumEnrollment, PremiumInstructor)
from premium_features import process_publications, completion
from premium_resources import epub_chapters, save_file
from premium_schema import upgrade_learning_schema
from premium_settings import notify
from governance_models import StaffNotice

MODELS=(PremiumUsage,PremiumCertificate,PremiumRegistration,PremiumProgress,PremiumCollectionItem,
        PremiumLesson,PremiumFile,PremiumEvent,PremiumResource,PremiumInstructor,PremiumPlanTerms,PremiumStaff,PremiumSetting,PremiumCategory)


def pdf_bytes(named=False):
    output=io.BytesIO();canvas=Canvas(output);canvas.drawString(40,700,'Documento educativo');canvas.save()
    if named:
        from pypdf import PdfReader,PdfWriter
        writer=PdfWriter();writer.append(PdfReader(io.BytesIO(output.getvalue())))
        writer.add_named_destination('seccao',0)
        result=io.BytesIO();writer.write(result);return result.getvalue()
    return output.getvalue()


def epub_bytes(active=False):
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w') as archive:
        archive.writestr('mimetype','application/epub+zip')
        archive.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
        archive.writestr('OPS/book.opf','<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="second" href="b.xhtml"/><item id="first" href="a.xhtml"/></manifest><spine><itemref idref="second"/><itemref idref="first"/></spine></package>')
        archive.writestr('OPS/b.xhtml','<html><body><h1>Segundo no ficheiro, primeiro no livro</h1>'+('<script>alert(1)</script><img src="https://evil.test/a"><p onclick="evil()">Seguro</p>' if active else '')+'</body></html>')
        archive.writestr('OPS/a.xhtml','<html><body><h1>Último capítulo</h1></body></html>')
    return output.getvalue()


class PremiumLearningTests(unittest.TestCase):
    admin=existing.PremiumTests.admin
    login=existing.PremiumTests.login
    grant=existing.PremiumTests.grant

    def setUp(self):
        existing.PremiumTests.setUp(self)
        for model in MODELS:model.query.delete(synchronize_session=False)
        db.session.commit()

    def tearDown(self):
        db.session.rollback()
        for model in MODELS:model.query.delete(synchronize_session=False)
        db.session.commit()
        existing.PremiumTests.tearDown(self)

    def make_resource(self,kind='ebook',**values):
        resource=PremiumResource(content_id=self.item.id,resource_type=kind,state='published',
            plan_ids=[],metadata_fields={'author':'Autoria verificada','rights_confirmed':True},download_allowed=False)
        for key,value in values.items():setattr(resource,key,value)
        db.session.add(resource);db.session.commit();return resource

    def form(self,**values):
        result=dict(csrf_token='premium-csrf',title=self.item.title,kind='course',summary=self.item.summary,
            body=self.item.body,category='Investigação',version=str(self.item.version),resource_type='ebook',
            resource_state='published',rights_confirmed='on',author='Autoria verificada',language='Português')
        result.update(values);return result

    def csrf(self):
        with self.client.session_transaction() as session:session['csrf_token']='premium-csrf'

    def test_advanced_assessments_are_weighted_and_normalized(self):
        from premium_assessments import validate_questions, grade
        from werkzeug.datastructures import MultiDict
        questions=validate_questions([
            dict(prompt='Seleccione',type='multiple',options=['A','B','C'],answer=[0,2],weight=3),
            dict(prompt='Texto',type='short',answer=['Maputo'],weight=2),
            dict(prompt='Número',type='numeric',answer='3.14',tolerance='0.02',weight=4)])
        self.assertEqual(grade(questions,MultiDict([('answer_0','2'),('answer_0','0'),('answer_1',' MAPUTO '),('answer_2','3,15')])),(9,9))
        self.assertEqual(grade(questions,MultiDict([('answer_0','0'),('answer_1','errado'),('answer_2','NaN')])),(0,9))
        with self.assertRaises(ValueError):validate_questions([dict(prompt='Inválida',type='numeric',answer='Infinity')])

    def test_private_pdf_personalization_and_temporary_delivery(self):
        self.make_resource(download_allowed=True);sub=self.grant();self.login()
        original=pdf_bytes()
        with patch('premium_private_storage.configured',return_value=True),patch('premium_private_storage.store_private',return_value='premium-private/'+'a'*32+'.bin'):
            file=save_file(self.item,FileStorage(stream=io.BytesIO(original),filename='manual.pdf'),'attachment');db.session.commit()
        self.assertEqual(file.payload,b'')
        path=f'/premium/ficheiros/{file.id}'
        response=self.client.get(path)
        self.assertEqual(response.status_code,302)
        self.assertIn('lease=',response.location)
        with patch('premium_private_storage.read_payload',return_value=original):
            served=self.client.get(response.location)
            self.assertEqual(served.status_code,200)
            from pypdf import PdfReader
            self.assertIn('Conta #'+str(self.account.id),PdfReader(io.BytesIO(served.data)).pages[0].extract_text())
            self.assertNotEqual(served.data,original)
        from itsdangerous import TimestampSigner
        original_stamp=TimestampSigner.get_timestamp
        with patch.object(TimestampSigner,'get_timestamp',lambda signer: original_stamp(signer)+121):
            self.assertEqual(self.client.get(response.location).status_code,403)
        with self.client.session_transaction() as sess:sess.clear()
        self.assertEqual(self.client.get(response.location).status_code,403)
        self.login();sub.ends_at=utcnow()-timedelta(seconds=1);db.session.commit()
        self.assertEqual(self.client.get(response.location).status_code,403)

    def test_cloudinary_storage_requests_authenticated_assets_and_verifies_bytes(self):
        from premium_private_storage import store_private, read_payload
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from werkzeug.exceptions import ServiceUnavailable
        import hashlib
        payload=b'test bytes'
        def uploaded(_file, **kwargs):
            self.assertEqual(kwargs['type'],'authenticated')
            self.assertEqual(kwargs['resource_type'],'raw')
            self.assertFalse(kwargs['overwrite'])
            return dict(public_id=kwargs['public_id'],type='authenticated',resource_type='raw',bytes=len(payload))
        with patch('premium_private_storage.setup'),patch('premium_private_storage.uploader.upload',side_effect=uploaded):
            ident=store_private(payload)
        row=SimpleNamespace(external_id=ident,size=len(payload),digest=hashlib.sha256(payload).hexdigest())
        response=MagicMock();response.__enter__.return_value=response
        response.status_code=200;response.iter_content.return_value=[payload]
        with patch('premium_private_storage.setup'),patch('premium_private_storage.utils.private_download_url',return_value='https://api.cloudinary.com/v1_1/test/raw/download?fixture=1') as signed,patch('premium_private_storage.requests.get',return_value=response) as get:
            self.assertEqual(read_payload(row),payload)
            self.assertEqual(signed.call_args.kwargs['type'],'authenticated')
            self.assertFalse(get.call_args.kwargs['allow_redirects'])
            response.iter_content.return_value=[b'not original']
            with self.assertRaises(ServiceUnavailable):read_payload(row)

    def test_personalized_epub_and_office_packages_preserve_original(self):
        from premium_watermark import personalize
        import zipfile
        owner='Conta #'+str(self.account.id)
        source=epub_bytes()
        result=personalize(source,self.account,'application/epub+zip')
        with zipfile.ZipFile(io.BytesIO(result)) as z:
            self.assertIn(owner,z.read('OPS/a.xhtml').decode())
            self.assertIn(owner,z.read('OPS/b.xhtml').decode())
        with zipfile.ZipFile(io.BytesIO(source)) as z:
            self.assertNotIn(owner,z.read('OPS/a.xhtml').decode())
        word='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
        presentation='http://schemas.openxmlformats.org/presentationml/2006/main'
        for path,xml,mime in [
            ('word/document.xml',f'<w:document xmlns:w="{word}"><w:body><w:p/><w:sectPr/></w:body></w:document>','application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
            ('ppt/slides/slide1.xml',f'<p:sld xmlns:p="{presentation}"><p:cSld><p:spTree/></p:cSld></p:sld>','application/vnd.openxmlformats-officedocument.presentationml.presentation')]:
            data=io.BytesIO()
            with zipfile.ZipFile(data,'w') as z:z.writestr(path,xml)
            result=personalize(data.getvalue(),self.account,mime)
            with zipfile.ZipFile(io.BytesIO(result)) as z:self.assertIn(owner,z.read(path).decode())

    def test_editorial_pair_rechecks_versions_and_publication(self):
        from premium_models import PremiumEditionLink
        from premium_editions import alternate_edition
        self.make_resource('course',metadata_fields={'edition':'pt','rights_confirmed':True})
        other=PremiumContent(title='English course',kind='course',summary='Description',body='Protected',published=True)
        db.session.add(other);db.session.flush()
        db.session.add(PremiumResource(content_id=other.id,resource_type='course',state='published',metadata_fields={'edition':'en','rights_confirmed':True}));db.session.commit()
        self.admin()
        path=f'/admin/premium/conteudos/{self.item.id}/edicoes'
        self.assertEqual(self.client.get(path).status_code,200)
        self.assertEqual(self.client.post(path,data=dict(csrf_token='premium-csrf',item_version=self.item.version,other=other.id,other_version=other.version,reviewed='on')).status_code,302)
        self.assertEqual(alternate_edition(self.item.id,'en'),other.id)
        other.title='Updated';db.session.commit()
        self.assertIsNone(alternate_edition(self.item.id,'en'))
        db.session.delete(db.session.get(PremiumEditionLink,self.item.id));db.session.commit()

    def test_library_starts_with_filters_and_keeps_accessible_heading(self):
        for path in ('/premium/biblioteca', '/en/premium/biblioteca'):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                page = BeautifulSoup(response.text, 'html.parser')
                self.assertIsNone(page.select_one('.premium-library-heading'))
                heading = page.select_one('.premium-shell h1.premium-visually-hidden')
                self.assertIsNotNone(heading)
                self.assertEqual(heading.find_next_sibling().get('role'), 'search')
                self.assertIsNotNone(page.select_one('.premium-library-results'))

    def test_library_public_cover_uses_only_published_catalogue_resource(self):
        import hashlib
        from PIL import Image
        self.make_resource('course')
        output=io.BytesIO();Image.new('RGB',(40,20),'navy').save(output,'JPEG')
        payload=output.getvalue()
        db.session.add(PremiumFile(content_id=self.item.id,role='cover',name='capa.jpg',mime='image/jpeg',
            size=len(payload),digest=hashlib.sha256(payload).hexdigest(),payload=payload))
        db.session.commit()
        page=self.client.get('/premium/biblioteca')
        url=f'/premium/catalogo/{self.item.id}/figuras/capa.jpg'
        self.assertIn(url,page.text)
        self.assertEqual(self.client.get(url).status_code,200)
        self.item.published=False;db.session.commit()
        self.assertNotIn(url,self.client.get('/premium/biblioteca').text)
        self.assertEqual(self.client.get(url).status_code,404)

    def test_public_catalogue_programme_and_demo_are_separate_from_private_learning(self):
        resource = self.make_resource('course', metadata_fields={
            'public_demo': 'Demonstração editorial gratuita', 'requirements': 'Conhecimentos básicos',
            'duration_hours': 12, 'rights_confirmed': True})
        db.session.add_all([
            PremiumLesson(content_id=self.item.id, module='Módulo 1', title='Aula pública (título)',
                          body='Corpo exclusivo de aprendizagem', published=True),
            PremiumLesson(content_id=self.item.id, title='Aula em rascunho', published=False)])
        db.session.commit()
        path = f'/premium/catalogo/{self.item.id}'
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Demonstração editorial gratuita', response.text)
        self.assertIn('Aula pública (título)', response.text)
        self.assertNotIn('Aula em rascunho', response.text)
        self.assertNotIn('Corpo exclusivo de aprendizagem', response.text)
        self.assertNotIn('SEGREDO-PREMIUM', response.text)
        self.assertEqual(self.client.get(f'/premium/conteudos/{self.item.id}').status_code, 403)
        self.assertEqual(self.client.get('/premium/biblioteca?ordem=title').status_code, 200)
        self.assertEqual(self.client.get('/premium/biblioteca?ordem=invalid').status_code, 400)
        resource.state = 'archived'
        db.session.commit()
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_edition_filters_demo_and_editor_preview(self):
        resource = self.make_resource('course',metadata_fields={
            'edition':'en','public_demo':'Public sample lesson','public_demo_title':'Introductory lesson'})
        path=f'/premium/catalogo/{self.item.id}'
        self.assertNotIn(self.item.title,self.client.get('/premium/biblioteca').text)
        self.assertIn(self.item.title,self.client.get('/premium/biblioteca?idioma=all').text)
        self.assertIn('Public sample lesson',self.client.get(path+'/demonstracao').text)
        self.assertNotIn('SEGREDO-PREMIUM',self.client.get(path+'/demonstracao').text)
        resource.state='draft';db.session.commit()
        self.assertEqual(self.client.get(path+'/demonstracao').status_code,404)
        preview=f'/admin/premium/conteudos/{self.item.id}/previsualizar'
        self.assertIn(self.client.get(preview).status_code,(302,403))
        self.admin()
        self.assertEqual(self.client.get(preview).status_code,200)
        self.assertIn('Public sample lesson',self.client.get(preview).text)

    def test_instructor_directory_association_and_public_profile(self):
        self.admin()
        r = self.client.post('/admin/premium/formadores', data={
            'csrf_token':'premium-csrf','name':'Formador de teste','affiliation':'Instituição de teste',
            'biography':'Biografia pública de teste','active':'on'})
        self.assertEqual(r.status_code,302,r.text)
        instructor = PremiumInstructor.query.one()
        r = self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=self.form(
            resource_type='course',instructor_id=str(instructor.id),assessment_pass_percent='75'))
        self.assertEqual(r.status_code,302,r.text)
        resource = db.session.get(PremiumResource,self.item.id)
        self.assertEqual(resource.instructor_id,instructor.id)
        self.assertEqual(resource.metadata_fields['assessment_pass_percent'],75)
        self.assertIn('Biografia pública de teste',self.client.get(f'/premium/catalogo/{self.item.id}').text)

    def test_member_workspace_lists_own_events_and_account_details(self):
        self.grant();self.login();self.csrf()
        self.make_resource('event')
        self.item.kind='event';self.item.title='Evento inscrito de teste'
        db.session.add(PremiumEvent(content_id=self.item.id,starts_at=utcnow()+timedelta(days=1),
            ends_at=utcnow()+timedelta(days=2),meeting_url='https://example.test/reuniao-reservada'))
        db.session.add(PremiumRegistration(content_id=self.item.id,owner_id=self.account.id))
        db.session.commit()
        dashboard=self.client.get('/premium/painel')
        self.assertEqual(dashboard.status_code,200)
        self.assertIn('Evento inscrito de teste',dashboard.text)
        self.assertNotIn('reuniao-reservada',dashboard.text)
        self.assertIn(self.account.email,self.client.get('/premium/conta').text)

    def test_admin_resource_editor_and_all_management_sections_render(self):
        self.admin()
        for path in ['/admin/premium/conteudos/novo','/admin/premium/relatorios']+[
            '/admin/premium/gestao/'+name for name in ['catalogo','cursos','videos','eventos','coleccoes','planos','beneficios','membros','notificacoes','configuracoes']]:
            response=self.client.get(path)
            self.assertEqual(response.status_code,200,path)
        self.assertIn('Adicionar recurso',self.client.get('/admin/premium').text)

    def test_resource_metadata_private_upload_and_server_plan_permissions(self):
        self.admin()
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=self.form(
            attachment=(io.BytesIO(pdf_bytes()),'manual.pdf'),allowed_plan=str(self.plan.id)))
        self.assertEqual(response.status_code,302,response.text)
        file=PremiumFile.query.one()
        self.assertEqual(file.mime,'application/pdf')
        self.assertEqual(self.client.get(f'/premium/ficheiros/{file.id}').status_code,403)
        self.grant();self.login();self.csrf()
        response=self.client.get(f'/premium/ficheiros/{file.id}')
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.data.startswith(b'%PDF-'))
        self.assertIn('no-store',response.headers['Cache-Control'])
        self.assertEqual(self.client.get(f'/premium/ficheiros/{file.id}?download=1').status_code,403)
        other=PremiumPlan(name='Anual diferente',interval='annual',price_minor=10000,currency='MZN',active=True)
        db.session.add(other);db.session.flush();PremiumResource.query.one().plan_ids=[other.id];db.session.commit()
        self.assertEqual(self.client.get(f'/premium/ficheiros/{file.id}').status_code,403)

    def test_bad_upload_and_missing_rights_roll_back_catalogue_changes(self):
        self.admin();old=self.item.title
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=self.form(
            title='Não deve persistir',attachment=(io.BytesIO(b'<html>fake</html>'),'falso.pdf')))
        self.assertEqual(response.status_code,400)
        db.session.refresh(self.item);self.assertEqual(self.item.title,old)
        self.assertEqual(PremiumFile.query.count(),0)
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=self.form(rights_confirmed=''))
        self.assertEqual(response.status_code,400)

    def test_scheduled_publication_is_durable_and_not_done_by_page_requests(self):
        self.admin();future=utcnow()+timedelta(days=1)
        from premium_resources import local_input
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=self.form(
            resource_state='scheduled',publish_at=local_input(future)))
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.get(f'/premium/conteudos/{self.item.id}').status_code,404)
        resource=PremiumResource.query.one()
        self.assertEqual(resource.state,'scheduled')
        resource.publish_at=utcnow()-timedelta(minutes=1);db.session.commit()
        self.assertEqual(process_publications(),1)
        self.assertEqual(process_publications(),0)
        self.assertTrue(self.item.published)

    def test_archive_restore_and_delete_confirmation(self):
        self.make_resource();self.admin()
        path=f'/admin/premium/conteudos/{self.item.id}/estado'
        self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','version':self.item.version,'action':'archive'}).status_code,302)
        self.assertEqual(self.client.get(f'/premium/conteudos/{self.item.id}').status_code,404)
        self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','version':self.item.version,'action':'restore'}).status_code,302)
        self.assertEqual(PremiumResource.query.one().state,'draft')
        self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','version':self.item.version,'action':'delete'}).status_code,400)
        self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','version':self.item.version,'action':'delete','confirm':'on'}).status_code,302)
        self.assertIsNone(db.session.get(PremiumContent,self.item.id))

    def test_used_resources_are_archived_instead_of_destroying_learning_history(self):
        self.make_resource();self.grant();self.login()
        self.assertEqual(self.client.get(f'/premium/conteudos/{self.item.id}').status_code,200)
        self.admin()
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}/estado',data={
            'csrf_token':'premium-csrf','version':self.item.version,'action':'delete','confirm':'on'})
        self.assertEqual(response.status_code,409)
        self.assertEqual(PremiumProgress.query.count(),1)

    def test_epub_uses_spine_order_and_removes_active_or_remote_content(self):
        chapters=epub_chapters(epub_bytes(active=True))
        self.assertIn('primeiro no livro',chapters[0])
        self.assertIn('Último capítulo',chapters[1])
        for value in ('script','alert(1)','onclick','evil.test'):self.assertNotIn(value,chapters[0])

    def test_epub_traversal_is_rejected(self):
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w') as archive:archive.writestr('../fora.xhtml','<p>fora</p>')
        with self.assertRaises(ValueError):epub_chapters(output.getvalue())

    def test_reader_keeps_position_and_bookmark_with_access_checks(self):
        self.make_resource();save_file(self.item,FileStorage(stream=io.BytesIO(epub_bytes()),filename='livro.epub'),'attachment');db.session.commit()
        self.grant();self.login();self.csrf()
        path=f'/premium/conteudos/{self.item.id}/leitor'
        self.assertEqual(self.client.get(path+'?chapter=2').status_code,200)
        progress=PremiumProgress.query.one()
        response=self.client.post(path,data={'csrf_token':'premium-csrf','version':progress.version,'position':'2','bookmark':'Rever esta passagem'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(PremiumProgress.query.one().bookmark,'Rever esta passagem')
        self.assertIn('Último capítulo',self.client.get(path).text)
        self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','version':progress.version,'position':'99'}).status_code,400)

    def test_pdf_reader_csp_exception_is_confined_to_reader(self):
        self.make_resource();save_file(self.item,FileStorage(stream=io.BytesIO(pdf_bytes()),filename='livro.pdf'),'attachment');db.session.commit()
        self.grant();self.login()
        response=self.client.get(f'/premium/conteudos/{self.item.id}/leitor')
        self.assertEqual(response.status_code,200)
        self.assertIn("frame-src 'self'",response.headers['Content-Security-Policy'])
        self.assertNotIn("frame-src 'self'",self.client.get('/').headers['Content-Security-Policy'])

    def test_expired_subscription_cannot_read_files_or_lessons(self):
        self.make_resource('course');sub=self.grant();self.login()
        file=save_file(self.item,FileStorage(stream=io.BytesIO(pdf_bytes()),filename='manual.pdf'),'attachment')
        lesson=PremiumLesson(content_id=self.item.id,title='Aula',body='Privado',published=True,questions=[])
        db.session.add(lesson);sub.ends_at=utcnow()-timedelta(seconds=1);db.session.commit()
        self.assertEqual(self.client.get(f'/premium/ficheiros/{file.id}').status_code,403)
        self.assertEqual(self.client.get(f'/premium/aulas/{lesson.id}').status_code,403)

    def test_assessment_is_graded_on_server_and_certificate_requires_all_lessons(self):
        self.make_resource('course',certificate_enabled=True);self.grant();self.login();self.csrf()
        lesson=PremiumLesson(content_id=self.item.id,title='Aula',body='Conteúdo protegido',questions=[{'prompt':'Qual é a resposta?','options':['Errada','Certa'],'answer':1}],published=True)
        db.session.add(lesson);db.session.commit()
        path=f'/premium/aulas/{lesson.id}'
        self.assertEqual(self.client.get(path).status_code,200)
        self.assertEqual(self.client.post(f'/premium/conteudos/{self.item.id}/certificado',data={'csrf_token':'premium-csrf'}).status_code,403)
        progress=PremiumProgress.query.one()
        form={'csrf_token':'premium-csrf','lesson_version':lesson.version,'progress_version':progress.version,'answer_0':'0','score':'100','passed':'true'}
        self.assertEqual(self.client.post(path,data=form).status_code,200)
        self.assertEqual(completion(self.item,self.account)[1],[])
        form.update(progress_version=progress.version,answer_0='1')
        self.assertEqual(self.client.post(path,data=form).status_code,200)
        self.assertEqual(completion(self.item,self.account)[1],[lesson.id])
        self.assertEqual(db.session.get(PremiumEnrollment,(self.account.id,self.item.id)).state,'completed')
        response=self.client.post(f'/premium/conteudos/{self.item.id}/certificado',data={'csrf_token':'premium-csrf'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.get(response.location).mimetype,'application/pdf')
        self.client.post(f'/premium/conteudos/{self.item.id}/certificado',data={'csrf_token':'premium-csrf'})
        self.assertEqual(PremiumCertificate.query.count(),1)
        lesson.body='Versão nova';db.session.commit()
        self.assertEqual(completion(self.item,self.account)[1],[])

    def test_certificate_invalidation_requires_staff_and_preserves_record(self):
        self.make_resource('course')
        cert = PremiumCertificate(id=secrets.token_hex(16), owner_id=self.account.id, content_id=self.item.id,
            content_version=self.item.version, snapshot={'name':self.account.name,'title':self.item.title,'lessons':1})
        db.session.add(cert);db.session.commit()
        public = f'/premium/certificados/{cert.id}/verificar'
        # Resolve the public URL using the route itself, rather than assuming a locale.
        from flask import url_for
        with app.test_request_context():
            public = url_for('premium.verify_certificate', token=cert.id)
        revoke = f'/admin/premium/certificados/{cert.id}/invalidar'
        self.assertEqual(self.client.get(public).status_code,200)
        self.assertNotIn(self.account.name,self.client.get(public).text)
        self.login(); self.csrf()
        self.assertIn(self.client.post(revoke,data={'csrf_token':'premium-csrf','reason':'Correcção editorial documentada'}).status_code,(302,403))
        self.assertFalse(cert.snapshot.get('revoked_at'))
        self.admin()
        self.assertEqual(self.client.get('/admin/premium/certificados').status_code,200)
        response=self.client.post(revoke,data={'csrf_token':'premium-csrf','reason':'Correcção editorial documentada'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.get(public).status_code,410)
        self.assertEqual(PremiumCertificate.query.count(),1)

    def test_lesson_editor_accepts_normal_fields_and_no_code_is_required(self):
        self.make_resource('course');self.admin()
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}/aulas',data={
            'csrf_token':'premium-csrf','version':self.item.version,'title':'Aula criada','module':'Módulo 1','body':'Conteúdo',
            'position':'1','published':'on','question_0':'Qual?','options_0':'Primeira\nSegunda','answer_0':'2'})
        self.assertEqual(response.status_code,302,response.text)
        lesson=PremiumLesson.query.one()
        self.assertEqual(lesson.questions[0]['answer'],1)
        self.assertEqual(self.client.get(f'/admin/premium/conteudos/{self.item.id}/aulas').status_code,200)

    def test_event_capacity_registration_idempotence_and_private_meeting_link(self):
        self.make_resource('event');self.grant();self.login();self.csrf()
        event=PremiumEvent(content_id=self.item.id,starts_at=utcnow()+timedelta(days=1),ends_at=utcnow()+timedelta(days=1,hours=2),capacity=1,mode='virtual',meeting_url='https://example.test/sessao-privada')
        db.session.add(event);db.session.commit()
        page=self.client.get(f'/premium/conteudos/{self.item.id}')
        self.assertNotIn('sessao-privada',page.text)
        path=f'/premium/eventos/{self.item.id}/inscricao'
        for _ in range(2):self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','action':'register'}).status_code,302)
        self.assertEqual(PremiumRegistration.query.count(),1)
        self.assertIn('sessao-privada',self.client.get(f'/premium/conteudos/{self.item.id}').text)
        self.client.post(path,data={'csrf_token':'premium-csrf','action':'cancel'})
        self.assertNotIn('sessao-privada',self.client.get(f'/premium/conteudos/{self.item.id}').text)

    def test_collection_links_do_not_bypass_child_plan_permission(self):
        self.make_resource('collection');self.grant();self.login()
        child=PremiumContent(title='Recurso de outro plano',kind='course',summary='Público',body='SEGREDO-OUTRO',published=True)
        db.session.add(child);db.session.flush()
        db.session.add(PremiumResource(content_id=child.id,resource_type='document',state='published',metadata_fields={},plan_ids=[2147483647]))
        db.session.add(PremiumCollectionItem(collection_id=self.item.id,content_id=child.id,position=1));db.session.commit()
        self.assertIn(child.title,self.client.get(f'/premium/conteudos/{self.item.id}').text)
        self.assertEqual(self.client.get(f'/premium/conteudos/{child.id}').status_code,403)

    def test_favourites_and_history_are_owned_and_usage_is_not_inflated_by_reload(self):
        self.make_resource();self.grant();self.login();self.csrf()
        for _ in range(3):self.client.get(f'/premium/conteudos/{self.item.id}')
        self.assertEqual(PremiumUsage.query.filter_by(action='content_view').count(),1)
        self.client.post(f'/premium/conteudos/{self.item.id}/favorito',data={'csrf_token':'premium-csrf'})
        self.assertIn(self.item.title,self.client.get('/premium/minha-aprendizagem?favourites=1').text)
        self.assertEqual(PremiumProgress.query.one().owner_id,self.account.id)

    def test_metadata_only_edits_invalidate_stale_editor_versions(self):
        self.make_resource();self.admin();version=self.item.version
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=self.form(author='Novo autor'))
        self.assertEqual(response.status_code,302)
        self.assertGreater(self.item.version,version)
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=self.form(version=version,author='Alteração concorrente'))
        self.assertEqual(response.status_code,409)

    def test_settings_versions_and_provider_configuration_cannot_be_fabricated(self):
        self.admin()
        for _ in range(2):
            row=PremiumSetting.query.first();version=str(row.version) if row else '1'
            response=self.client.post('/admin/premium/gestao/configuracoes',data={'csrf_token':'premium-csrf','version':version,'methods':'mpesa','currencies':'MZN'})
            self.assertEqual(response.status_code,302)
        from billing_providers import available_methods
        with patch.dict('os.environ',{'PREMIUM_PAYMENTS_ENABLED':'false'}):self.assertEqual(available_methods('MZN'),{})
        response=self.client.get('/admin/premium/gestao/configuracoes')
        self.assertIn('value="'+str(PremiumSetting.query.one().version)+'"',response.text)

    def test_notice_configuration_does_not_change_other_portal_notifications(self):
        db.session.add(PremiumSetting(id=1,values={'notifications':{'learning':False}}));db.session.commit()
        before=StaffNotice.query.filter_by(researcher_id=self.account.id).count()
        notify(self.account.id,'learning','Privado','Mensagem','test:'+secrets.token_hex(6));db.session.commit()
        self.assertEqual(StaffNotice.query.filter_by(researcher_id=self.account.id).count(),before)
        from internal_notices import emit
        emit(None,'Notificação geral','Preservada',researcher_id=self.account.id,key=secrets.token_hex(6));db.session.commit()
        self.assertEqual(StaffNotice.query.filter_by(researcher_id=self.account.id).count(),before+1)

    def test_publication_notices_are_bounded_and_deduplicated(self):
        self.make_resource(notification_done=False);self.grant()
        before=StaffNotice.query.filter_by(researcher_id=self.account.id).count()
        process_publications(10);process_publications(10)
        self.assertEqual(StaffNotice.query.filter_by(researcher_id=self.account.id).count(),before+1)

    def test_categories_are_managed_and_in_use_categories_are_not_deleted(self):
        self.admin()
        response=self.client.post('/admin/premium/categorias',data={'csrf_token':'premium-csrf','name':'Biologia','description':'Recursos'})
        self.assertEqual(response.status_code,302)
        row=PremiumCategory.query.one();self.item.category=row.name;db.session.commit()
        self.client.post('/admin/premium/categorias',data={'csrf_token':'premium-csrf','id':row.id,'name':'Ciência','description':'Recursos'})
        db.session.refresh(self.item);self.assertEqual(self.item.category,'Ciência')
        self.client.post('/admin/premium/categorias',data={'csrf_token':'premium-csrf','id':row.id,'action':'delete','confirm':'on'})
        self.assertEqual(PremiumCategory.query.count(),1)

    def test_bibliographic_search_and_format_filter_do_not_search_private_bodies(self):
        self.make_resource();save_file(self.item,FileStorage(stream=io.BytesIO(pdf_bytes()),filename='manual.pdf'),'attachment');db.session.commit()
        self.assertIn(self.item.title,self.client.get('/premium/biblioteca?q=Autoria&formato=pdf&recurso=ebook').text)
        self.assertNotIn(self.item.title,self.client.get('/premium/biblioteca?q=SEGREDO-PREMIUM').text)

    def test_new_mutations_require_csrf(self):
        self.make_resource();self.grant();self.login()
        for path in [f'/premium/conteudos/{self.item.id}/favorito',f'/premium/eventos/{self.item.id}/inscricao',f'/premium/conteudos/{self.item.id}/certificado']:
            self.assertEqual(self.client.post(path).status_code,400,path)

    def test_conditions_page_uses_configured_terms(self):
        db.session.add(PremiumPlanTerms(plan_id=self.plan.id,renewal='Renovação contratual definida.',refund='Condições de reembolso.'));db.session.commit()
        response=self.client.get(f'/premium/planos/{self.plan.id}/condicoes')
        self.assertEqual(response.status_code,200)
        self.assertIn('Renovação contratual definida.',response.text)

    def test_library_delegate_cannot_change_plans_finances_or_global_permissions(self):
        self.admin(primary=False)
        with self.client.session_transaction() as session:ident=session['admin_id']
        grant=PremiumStaff(admin_id=ident,permissions=['content']);db.session.add(grant);db.session.commit()
        self.assertEqual(self.client.get('/admin/premium/gestao/catalogo').status_code,200)
        self.assertEqual(self.client.get('/admin/premium/conteudos/novo').status_code,200)
        for path in ['/admin/premium/planos/novo','/admin/premium/financeiro','/admin/premium/gestao/configuracoes','/admin/premium/gestao/membros']:
            self.assertEqual(self.client.get(path).status_code,403,path)
        self.assertEqual(self.client.post('/admin/premium/permissoes',data={'csrf_token':'premium-csrf','admin_id':ident,'permissions':'finance'}).status_code,403)
        grant.permissions=[];db.session.commit()
        self.assertEqual(self.client.get('/admin/premium/conteudos/novo').status_code,403)

    def test_a_second_subscriber_cannot_exceed_event_capacity(self):
        from submission_models import Researcher
        self.make_resource('event');self.grant();self.login();self.csrf()
        db.session.add(PremiumEvent(content_id=self.item.id,starts_at=utcnow()+timedelta(days=1),ends_at=utcnow()+timedelta(days=2),capacity=1,mode='virtual'))
        db.session.commit()
        path=f'/premium/eventos/{self.item.id}/inscricao'
        self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','action':'register'}).status_code,302)
        other=Researcher(name='Outro participante',email=secrets.token_hex(6)+'@example.test',password_hash='unused',token_nonce='nonce',active=True,verified=True)
        db.session.add(other);db.session.commit();self.grant(owner_id=other.id);self.login(other);self.csrf()
        self.assertEqual(self.client.post(path,data={'csrf_token':'premium-csrf','action':'register'}).status_code,409)
        self.assertEqual(PremiumRegistration.query.filter_by(state='registered').count(),1)

    def test_multiple_videos_do_not_replace_material_of_previous_lessons(self):
        self.make_resource('course')
        first=save_file(self.item,FileStorage(stream=io.BytesIO(b'\0\0\0\x18ftypisom'+b'0'*20),filename='aula1.mp4'),'video')
        second=save_file(self.item,FileStorage(stream=io.BytesIO(b'\0\0\0\x18ftypisom'+b'1'*20),filename='aula2.mp4'),'video')
        db.session.commit()
        self.assertNotEqual(first.id,second.id)
        self.assertEqual(PremiumFile.query.count(),2)
        self.grant();self.login();self.csrf()
        self.assertEqual(PremiumUsage.query.filter_by(action='video_start').count(),0)
        for _ in range(2):self.assertEqual(self.client.post(f'/premium/ficheiros/{first.id}/reproducao',data={'csrf_token':'premium-csrf'}).status_code,204)
        self.assertEqual(PremiumUsage.query.filter_by(action='video_start').count(),1)

    def test_private_range_request_and_enabled_download(self):
        self.make_resource(download_allowed=True);self.grant();self.login()
        # A names dictionary with ordinary destinations is not executable JavaScript.
        file=save_file(self.item,FileStorage(stream=io.BytesIO(pdf_bytes(named=True)),filename='manual.pdf'),'attachment');db.session.commit()
        response=self.client.get(f'/premium/ficheiros/{file.id}',headers={'Range':'bytes=0-9'})
        self.assertEqual(response.status_code,206)
        self.assertEqual(len(response.data),10)
        response=self.client.get(f'/premium/ficheiros/{file.id}?download=1')
        self.assertEqual(response.status_code,200)
        self.assertIn('attachment',response.headers['Content-Disposition'])

    def test_open_access_epub_can_be_read_without_a_paid_or_registered_account(self):
        self.make_resource();self.item.open_access_required=True
        save_file(self.item,FileStorage(stream=io.BytesIO(epub_bytes()),filename='livro.epub'),'attachment');db.session.commit()
        response=self.client.get(f'/premium/conteudos/{self.item.id}/leitor')
        self.assertEqual(response.status_code,200)
        self.assertIn('primeiro no livro',response.text)
        self.assertEqual(PremiumProgress.query.count(),0)

    def test_collection_editor_stores_selected_resources_in_defined_order(self):
        self.admin()
        first=PremiumContent(title='Primeiro recurso',kind='course',summary='Resumo',body='Texto',published=True)
        second=PremiumContent(title='Segundo recurso',kind='course',summary='Resumo',body='Texto',published=True)
        db.session.add_all([first,second]);db.session.commit()
        values=self.form(resource_type='collection',collection_picker='on',collection_member=[str(first.id),str(second.id)])
        values['collection_order_'+str(first.id)]='2';values['collection_order_'+str(second.id)]='1'
        response=self.client.post(f'/admin/premium/conteudos/{self.item.id}',data=values)
        self.assertEqual(response.status_code,302,response.text)
        self.assertEqual([r.content_id for r in PremiumCollectionItem.query.order_by(PremiumCollectionItem.position)],[second.id,first.id])
        response=self.client.get('/admin/premium/coleccoes/recursos?q=Primeiro')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json['items'],[{'id':first.id,'title':first.title}])


class PremiumLearningMigrationTests(unittest.TestCase):
    def test_learning_schema_is_additive_and_repeatable(self):
        engine=create_engine('sqlite://')
        with engine.begin() as connection:
            connection.execute(text('CREATE TABLE premium_content (id INTEGER PRIMARY KEY, body TEXT)'))
            connection.execute(text("INSERT INTO premium_content VALUES (7,'Texto preservado')"))
            upgrade_learning_schema(connection);upgrade_learning_schema(connection)
            self.assertEqual(connection.execute(text('SELECT body FROM premium_content')).scalar(),'Texto preservado')
            self.assertTrue({'premium_resource','premium_file','premium_lesson','premium_event','premium_staff','premium_instructor'}.issubset(inspect(connection).get_table_names()))
            self.assertIn('instructor_id', {column['name'] for column in inspect(connection).get_columns('premium_resource')})

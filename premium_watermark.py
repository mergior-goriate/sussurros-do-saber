"""Personalize copies, not the original. Visible PDF marks are a deterrent, not DRM."""
import io
import unicodedata
from pypdf import PdfReader,PdfWriter
from reportlab.pdfgen import canvas

def watermark_label(account):
    # No e-mail, telephone or other private contact information in exported copies.
    name=' '.join(unicodedata.normalize('NFKC',account.name or '').split())[:80]
    name=name.encode('cp1252','replace').decode('cp1252')
    return f'Sussurros Premium | {name} | Conta #{account.id}'

def watermark_pdf(payload,account):
    reader=PdfReader(io.BytesIO(payload))
    writer=PdfWriter(clone_from=reader)
    if len(writer.pages)>1000:
        raise ValueError('Documento demasiado extenso para personalização.')
    label=watermark_label(account)
    for page in writer.pages:
        width,height=float(page.cropbox.width),float(page.cropbox.height)
        if not 0<width<=20000 or not 0<height<=20000:
            raise ValueError('Dimensões não suportadas.')
        data=io.BytesIO()
        overlay=canvas.Canvas(data,pagesize=(width,height),invariant=1)
        font_size=max(7,min(18,width/(max(1,len(label))*.62)))
        overlay.setFont('Helvetica',font_size)
        overlay.setFillColorRGB(.5,.5,.5)
        overlay.setFillAlpha(.27)
        overlay.saveState()
        overlay.translate(width/2,height/2)
        overlay.rotate(32)
        overlay.drawCentredString(0,0,label)
        overlay.restoreState()
        overlay.setFillAlpha(.6)
        overlay.drawCentredString(width/2,max(10,min(22,height*.07)),label)
        overlay.save();data.seek(0)
        page.merge_translated_page(PdfReader(data).pages[0],float(page.cropbox.left),float(page.cropbox.bottom),over=True)
    output=io.BytesIO();writer.write(output);return output.getvalue()


def watermark_package(payload,account,mime):
    """Visible ownership text in EPUB chapters, Word content and each PowerPoint slide.

    Retains ZIP entry metadata and existing XML prefixes. It is not copy protection.
    """
    import zipfile
    from xml.dom import minidom
    from xml.sax.saxutils import escape
    from premium_resources import archive
    label=watermark_label(account)
    label_xml=escape(label)
    word='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    presentation='http://schemas.openxmlformats.org/presentationml/2006/main'
    drawing='http://schemas.openxmlformats.org/drawingml/2006/main'
    output=io.BytesIO()
    marked=0
    def parse(data):
        if b'<!DOCTYPE' in data.upper():raise ValueError('XML com definição externa não suportada.')
        return minidom.parseString(data)
    def fragment(doc,xml):
        return doc.importNode(minidom.parseString(xml.encode()).documentElement,True)
    with archive(payload) as source, zipfile.ZipFile(output,'w') as target:
        width,height=9144000,6858000
        if 'ppt/presentation.xml' in source.namelist():
            sizes=parse(source.read('ppt/presentation.xml')).getElementsByTagNameNS(presentation,'sldSz')
            if sizes:
                width,height=int(sizes[0].getAttribute('cx')),int(sizes[0].getAttribute('cy'))
            if not 100000<=width<=100000000 or not 100000<=height<=100000000:raise ValueError('Dimensões inválidas.')
        for info in source.infolist():
            data=source.read(info)
            if mime=='application/epub+zip' and info.filename.lower().endswith(('.xhtml','.html','.htm')):
                doc=parse(data)
                bodies=doc.getElementsByTagNameNS('*','body')
                if bodies:
                    body=bodies[0]; tag=(body.prefix+':' if body.prefix else '')+'p'
                    node=doc.createElementNS(body.namespaceURI,tag)
                    node.appendChild(doc.createTextNode(label))
                    node.setAttribute('class','premium-copy-owner')
                    body.insertBefore(node,body.firstChild);data=doc.toxml(encoding='utf-8');marked+=1
            elif mime.endswith('wordprocessingml.document') and info.filename=='word/document.xml':
                doc=parse(data); bodies=doc.getElementsByTagNameNS(word,'body')
                if not bodies:raise ValueError('Documento sem corpo.')
                body=bodies[0]
                stamp=f'<w:p xmlns:w="{word}"><w:r><w:rPr><w:i/><w:color w:val="777777"/></w:rPr><w:t>{label_xml}</w:t></w:r></w:p>'
                body.insertBefore(fragment(doc,stamp),body.firstChild)
                end=next((n for n in body.childNodes if getattr(n,'localName',None)=='sectPr'),None)
                body.insertBefore(fragment(doc,stamp),end);data=doc.toxml(encoding='utf-8');marked+=1
            elif mime.endswith('presentationml.presentation'):
                import re
                if re.fullmatch(r'ppt/slides/slide[0-9]+\.xml',info.filename):
                    doc=parse(data); trees=doc.getElementsByTagNameNS(presentation,'spTree')
                    if not trees:raise ValueError('Diapositivo inválido.')
                    tree=trees[0]
                    ids=[int(n.getAttribute('id')) for n in doc.getElementsByTagNameNS(presentation,'cNvPr') if n.getAttribute('id').isdigit()]
                    ident=max(ids or [0])+1
                    h=min(240000,height//8)
                    shape=f'''<p:sp xmlns:p="{presentation}" xmlns:a="{drawing}"><p:nvSpPr><p:cNvPr id="{ident}" name="Sussurros Premium"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="0" y="{height-h}"/><a:ext cx="{width}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr lIns="1000" rIns="1000" tIns="0" bIns="0"/><a:lstStyle/><a:p><a:pPr algn="ctr"/><a:r><a:rPr sz="900"><a:solidFill><a:srgbClr val="777777"/></a:solidFill></a:rPr><a:t>{label_xml}</a:t></a:r></a:p></p:txBody></p:sp>'''
                    end=next((n for n in tree.childNodes if getattr(n,'localName',None)=='extLst'),None)
                    tree.insertBefore(fragment(doc,shape),end)
                    data=doc.toxml(encoding='utf-8');marked+=1
            target.writestr(info,data)
    if not marked:raise ValueError('Não foi possível personalizar o documento.')
    return output.getvalue()

def personalize(payload,account,mime):
    if mime=='application/pdf':return watermark_pdf(payload,account)
    if mime in ('application/epub+zip','application/vnd.openxmlformats-officedocument.wordprocessingml.document','application/vnd.openxmlformats-officedocument.presentationml.presentation'):
        return watermark_package(payload,account,mime)
    return payload

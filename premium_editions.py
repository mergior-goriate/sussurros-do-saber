"""Independent editions linked by explicit editorial approval, never machine publication."""
from flask import abort, redirect, render_template, request, url_for
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from admin import validate_csrf
from models import db, utcnow
from premium_access import required
from premium_models import PremiumContent, PremiumEditionLink, PremiumResource
from premium_resources import detail, integer

def pair_for(ident):
    return PremiumEditionLink.query.filter(or_(PremiumEditionLink.pt_id==ident,PremiumEditionLink.en_id==ident)).first()

def edition(item):
    return detail(item).metadata_fields.get('edition','shared')

def current_pair(pair):
    if not pair:
        return False
    pt,en=(db.session.get(PremiumContent,i) for i in (pair.pt_id,pair.en_id))
    return bool(pt and en and edition(pt)=='pt' and edition(en)=='en' and pt.version==pair.pt_version and en.version==pair.en_version)

def alternate_edition(ident, target):
    pair=pair_for(ident)
    if not current_pair(pair):
        return None
    target_id=pair.pt_id if target=='pt' else pair.en_id
    item=db.session.get(PremiumContent,target_id)
    if not item or not item.published or detail(item).state!='published':
        return None
    return item.id

def install_editions(admin):
    @admin.route('/conteudos/<int:ident>/edicoes',methods=['GET','POST'])
    @required('content')
    def editions(ident):
        from premium import audit, commit
        item=db.get_or_404(PremiumContent,ident)
        locale=edition(item)
        pair=pair_for(ident)
        error=None
        if request.method=='POST':
            validate_csrf()
            try:
                if request.form.get('item_version')!=str(item.version):
                    abort(409)
                if request.form.get('action')=='unlink':
                    if pair:
                        audit('edition.unlink',item,{'pt':pair.pt_id,'en':pair.en_id})
                        db.session.delete(pair);commit()
                    return redirect(url_for('premium_admin.editions',ident=ident))
                if locale not in ('pt','en'):
                    raise ValueError('Defina o idioma desta edição antes de associar outra.')
                other=db.get_or_404(PremiumContent,integer(request.form.get('other')))
                if other.id==ident or edition(other)!=('en' if locale=='pt' else 'pt') or detail(other).resource_type!=detail(item).resource_type:
                    raise ValueError('Seleccione uma edição do mesmo tipo no idioma oposto.')
                if request.form.get('other_version')!=str(other.version):
                    abort(409,description='A outra edição foi alterada. Reabra a página.')
                if request.form.get('reviewed')!='on':
                    raise ValueError('Confirme a revisão editorial das duas edições.')
                other_pair=pair_for(other.id)
                if other_pair and (not pair or other_pair.pt_id!=pair.pt_id):
                    raise ValueError('Esta edição já está associada a outro recurso.')
                pt,en=(item,other) if locale=='pt' else (other,item)
                if pair and (pair.pt_id!=pt.id or pair.en_id!=en.id):
                    raise ValueError('Desassocie primeiro o par anterior.')
                if not pair: pair=PremiumEditionLink(pt_id=pt.id,en_id=en.id)
                pair.pt_version,pair.en_version=pt.version,en.version
                pair.reviewed_at=utcnow()
                db.session.add(pair)
                audit('edition.review',item,{'pt':pt.id,'en':en.id,'pt_version':pt.version,'en_version':en.version})
                commit()
                return redirect(url_for('premium_admin.editions',ident=ident))
            except ValueError as exc:
                db.session.rollback(); error=str(exc)
            except (IntegrityError,StaleDataError):
                db.session.rollback();abort(409)
        opposite='en' if locale=='pt' else 'pt'
        candidates=PremiumContent.query.join(PremiumResource).filter(PremiumResource.metadata_fields['edition'].as_string()==opposite,PremiumContent.id!=ident).order_by(PremiumContent.title).all() if locale in ('pt','en') else []
        candidates=[c for c in candidates if detail(c).resource_type==detail(item).resource_type]
        return render_template('admin/premium_editions.html',item=item,pair=pair,current=current_pair(pair),candidates=candidates,error=error,locale=locale),400 if error else 200

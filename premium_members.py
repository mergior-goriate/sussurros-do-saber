"""Subscriber workspace, expiry enforcement and audited service requests."""
from datetime import timedelta
from functools import wraps
from flask import abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy import and_, or_
from sqlalchemy.orm import load_only
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from admin import validate_csrf
from extensions import limiter
from models import db, utcnow
from premium_models import (PremiumEnrollment, PremiumServiceRequest,
    PremiumSubscription, PremiumContent, PremiumProgress, PremiumCertificate, PremiumEvent, PremiumRegistration, PremiumFile,
    PremiumResource, PremiumPlan)
from premium_access import can, required
from premium_resources import detail, reader, visible_clause, parse_local
from premium_settings import notify
from submissions import researcher

REQUEST_KINDS = {'refund':'Reembolso','extension':'Prorrogação de curso',
                 'reactivation':'Reactivação de curso','assistance':'Assistência'}
REQUEST_STATES = {'pending':'Pendente','review':'Em análise','approved':'Aprovado',
                  'rejected':'Recusado','fulfilled':'Concluído'}
GRACE = timedelta(days=3)


def in_grace(sub, now=None):
    # Kept for compatibility with existing callers. Renewal reminders do not
    # extend the authorised subscription period.
    return False


def can_access(sub, item, resource, now=None, allow_grace=True):
    from premium import entitled
    if not item.published or resource.state != 'published': return False
    if item.open_access_required: return True
    return entitled(sub, now) and plan_includes_resource(sub, resource.plan_ids)


def plan_includes_resource(sub, plan_ids):
    if plan_ids:
        return sub.plan_id in plan_ids
    return sub.plan.tier not in {'pro', 'max'}


def enrollment_blocked(enrollment, now):
    return bool(enrollment and (
        enrollment.state == 'suspended' or (enrollment.deadline and enrollment.deadline <= now)
    ))


def member_courses(account, sub, now):
    from premium import entitled
    if not entitled(sub, now):
        return []
    # Only catalogue fields are needed. Join enrolments for this account alone.
    rows = db.session.query(
        PremiumContent.id, PremiumContent.title, PremiumContent.summary,
        PremiumResource.plan_ids, PremiumEnrollment,
    ).select_from(PremiumContent).outerjoin(
        PremiumResource, PremiumResource.content_id == PremiumContent.id,
    ).outerjoin(
        PremiumEnrollment, and_(PremiumEnrollment.content_id == PremiumContent.id,
                                PremiumEnrollment.owner_id == account.id),
    ).filter(
        PremiumContent.published.is_(True), PremiumContent.open_access_required.is_(False),
        or_(and_(PremiumResource.resource_type == 'course', PremiumResource.state == 'published'),
            and_(PremiumResource.content_id.is_(None), PremiumContent.kind == 'course')),
    ).order_by(
        PremiumEnrollment.enrolled_at.desc().nulls_last(),
        PremiumContent.updated_at.desc(), PremiumContent.id.desc(),
    ).yield_per(32)
    courses = []
    for course_id, title, summary, plan_ids, enrollment in rows:
        if plan_includes_resource(sub, plan_ids) and not enrollment_blocked(enrollment, now):
            courses.append(dict(id=course_id, title=title, summary=summary, enrolled=enrollment is not None))
            if len(courses) == 6:
                break
    return courses


def member_required(view):
    @wraps(view)
    def wrapped(*args,**kwargs):
        account = researcher()
        if not account: return redirect(url_for('premium.login'))
        if not account.active or not account.verified: abort(403,description='Confirme a sua conta para consultar esta área.')
        try:return view(*args,**kwargs)
        except (IntegrityError,StaleDataError):
            db.session.rollback()
            abort(409,description='Este pedido já foi registado ou alterado. Reabra a página.')
    return wrapped


def safe_commit():
    try: db.session.commit()
    except (IntegrityError,StaleDataError):
        db.session.rollback()
        abort(409,description='Este registo foi alterado. Reabra a página antes de repetir.')


def enrollment_for(account, item, resource, sub):
    """Serialize quota checks per account before creating a course enrolment."""
    from premium import entitled, audit
    from premium_features import progress_for
    from submission_models import Researcher
    if db.engine.dialect.name == 'sqlite':
        db.session.execute(db.update(Researcher).where(Researcher.id==account.id).values(name=Researcher.name))
    else:
        db.session.execute(db.select(Researcher.id).where(Researcher.id==account.id).with_for_update()).scalar_one()
    existing=db.session.get(PremiumEnrollment,(account.id,item.id))
    if existing:return existing
    now=utcnow()
    if not entitled(sub, now):abort(403,description='Uma nova inscrição exige uma subscrição válida.')
    from premium_quota import quota_window
    snapshot,period_start,period_end=sub.plan_snapshot,sub.starts_at,sub.ends_at
    if sub.source=='billing':
        from billing_models import BillingGrant, BillingOrder
        grants=db.session.execute(db.select(BillingGrant,BillingOrder).join(BillingOrder,BillingOrder.id==BillingGrant.order_id).where(
            BillingGrant.owner_id==account.id,BillingGrant.revoked.is_(False),
            BillingGrant.starts_at<=now,BillingGrant.ends_at>now,BillingOrder.live.is_(True),
            BillingOrder.state=='paid')).all()
        if len(grants)!=1:
            abort(409,description='O período de pagamento exige reconciliação administrativa.')
        grant,order=grants[0]
        snapshot,period_start,period_end=order.snapshot,grant.starts_at,grant.ends_at
    try:
        start,end=quota_window(snapshot,period_start,period_end,now)
    except ValueError:
        abort(409,description='As condições da quota exigem verificação administrativa.')
    limit=snapshot.get('course_limit')
    used=PremiumEnrollment.query.filter(PremiumEnrollment.owner_id==account.id,
        PremiumEnrollment.enrolled_at>=start,PremiumEnrollment.enrolled_at<end).count()
    if limit is not None and used>=limit:abort(403,description='Atingiu o limite de inscrições deste período.')
    days=resource.metadata_fields.get('completion_days')
    row=PremiumEnrollment(owner_id=account.id,content_id=item.id,enrolled_at=now,
        deadline=now+timedelta(days=days) if type(days) is int and 1<=days<=3650 else None)
    db.session.add(row);progress_for(account,item)
    audit('course.enroll',item,{'owner_id':account.id,'deadline':row.deadline.isoformat() if row.deadline else None})
    notify(account.id,'learning','Inscrição confirmada',item.title,f'enrollment:{account.id}:{item.id}')
    return row


def process_membership_notices(limit=100, now=None):
    """Bounded, restart-safe lifecycle notices. HTTP requests never run this job."""
    from governance_models import StaffNotice
    now=now or utcnow();count=0
    phases=[('reminder',PremiumSubscription.ends_at>now,PremiumSubscription.ends_at<=now+GRACE,
             'Renovação próxima','O período pago termina dentro de três dias. Consulte a subscrição para regularizar a renovação.'),
            ('expired',PremiumSubscription.ends_at<=now,PremiumSubscription.ends_at<=now,
             'Subscrição expirada','A subscrição venceu. Os conteúdos exclusivos estão restritos; o histórico e os certificados foram preservados.')]
    for phase,lower,upper,subject,body in phases:
        # Skip delivered records before applying the batch limit.
        candidates=PremiumSubscription.query.filter_by(source='billing',status='active').filter(lower,upper).order_by(PremiumSubscription.id)
        for sub in candidates.yield_per(100):
            key=f'lifecycle:{sub.id}:{sub.ends_at.isoformat()}:{phase}'
            source='premium:'+key+':researcher:'+str(sub.owner_id)
            if db.session.scalar(db.select(StaffNotice.id).where(StaffNotice.source_key==source)):continue
            notify(sub.owner_id,'payment',subject,body,key);count+=1
            if count>=limit:return count
    return count


def install_members(public, admin):
    @public.app_context_processor
    def member_context():
        from premium_commercial import TIERS, annual_saving
        return dict(premium_tiers=TIERS,premium_annual_saving=annual_saving,
                    premium_request_kinds=REQUEST_KINDS,premium_request_states=REQUEST_STATES)

    @public.get('/painel')
    @member_required
    def member_dashboard():
        from premium import subscription_for, subscription_label, entitled
        from billing_models import BillingAccount, BillingOrder
        account=reader();sub=subscription_for(account)
        historical=PremiumSubscription.query.filter_by(owner_id=account.id).first()
        # The workspace also shows onboarding and payment history before a plan starts.
        courses=PremiumContent.query.join(PremiumProgress,PremiumProgress.content_id==PremiumContent.id).filter(
            PremiumProgress.owner_id==account.id,PremiumContent.published.is_(True),visible_clause()).order_by(
            PremiumProgress.updated_at.desc()).options(load_only(
                PremiumContent.id, PremiumContent.title, PremiumContent.kind,
                PremiumContent.published, PremiumContent.open_access_required,
            )).limit(6).all()
        certificates=PremiumCertificate.query.filter_by(owner_id=account.id).order_by(PremiumCertificate.issued_at.desc()).limit(6).all()
        requests=PremiumServiceRequest.query.filter_by(owner_id=account.id).order_by(PremiumServiceRequest.created_at.desc()).limit(6).all()
        payments=BillingOrder.query.filter_by(owner_id=account.id).order_by(BillingOrder.created_at.desc()).limit(5).all()
        agreement=db.session.get(BillingAccount,(account.id,True)) if historical and historical.source=='billing' else None
        state='Acesso suspenso para verificação' if historical and not sub else subscription_label(sub)
        from premium_features import completion
        progress={item.id:completion(item,account) for item in courses}
        now = utcnow()
        events = db.session.query(PremiumContent.id, PremiumContent.title, PremiumEvent.starts_at,
                    PremiumRegistration.state).select_from(PremiumContent).join(PremiumEvent, PremiumEvent.content_id==PremiumContent.id
                    ).join(PremiumRegistration, PremiumRegistration.content_id==PremiumContent.id).filter(
                    PremiumRegistration.owner_id==account.id, PremiumRegistration.state!='cancelled',
                    PremiumContent.published.is_(True), visible_clause(), PremiumEvent.ends_at>now
                    ).order_by(PremiumEvent.starts_at).limit(8).all()
        available_materials = []
        resumable = set()
        for item in courses:
            if not can_access(sub, item, detail(item), now):
                continue
            enrollment = db.session.get(PremiumEnrollment,(account.id,item.id))
            if enrollment_blocked(enrollment, now):
                continue
            resumable.add(item.id)
            if db.session.query(PremiumFile.id).filter(PremiumFile.content_id==item.id,
                        PremiumFile.role.in_(['attachment','video'])).first():
                available_materials.append(dict(id=item.id,title=item.title))
        return render_template('premium/dashboard.html',subscription=historical,state=state,has_access=entitled(sub, now),
            included_courses=member_courses(account, sub, now), resumable=resumable,
            courses=courses,progress=progress,events=events,available_materials=available_materials,
            certificates=certificates,service_requests=requests,payments=payments,agreement=agreement)

    @public.get('/conta')
    @member_required
    def account_settings():
        return render_template('premium/account.html', account=reader())

    @public.get('/painel/planos')
    @member_required
    def member_plans():
        from premium import INTERVALS, entitled, subscription_for
        sub = subscription_for(reader())
        plans = PremiumPlan.query.filter_by(active=True).order_by(PremiumPlan.price_minor, PremiumPlan.id).all()
        intervals = {key: label for key, label in INTERVALS.items() if any(plan.interval == key for plan in plans)}
        selected = request.args.get('periodo')
        visible_plans = [plan for plan in plans if plan.interval == selected] if selected in intervals else plans
        return render_template('premium/member_plans.html', plans=visible_plans, intervals=intervals,
                               selected=selected if selected in intervals else None,
                               current_plan_id=sub.plan_id if entitled(sub) else None)

    @public.post('/cursos/<int:ident>/inscricao')
    @member_required
    @limiter.limit('20 per hour')
    def enroll_course(ident):
        validate_csrf()
        from premium import subscription_for, entitled
        from premium_resources import require_access
        account=reader();item=db.get_or_404(PremiumContent,ident)
        resource=require_access(item,allow_grace=False)
        if resource.resource_type!='course':abort(400)
        sub=subscription_for(account)
        if not entitled(sub):abort(403,description='Uma nova inscrição exige uma subscrição válida.')
        enrollment_for(account,item,resource,sub)
        safe_commit()
        return redirect(url_for('premium.content',ident=ident))

    @public.route('/pedidos',methods=['GET','POST'])
    @member_required
    @limiter.limit('20 per hour',methods=['POST'])
    def service_requests():
        from billing_models import BillingOrder, BillingJournal
        from premium import audit
        from premium_resources import integer
        from request_values import pagination_page
        account=reader();error=None
        if request.method=='POST':
            validate_csrf()
            try:
                kind=request.form.get('kind','');reason=request.form.get('reason','').strip()
                if kind not in REQUEST_KINDS or not 10<=len(reason)<=2000:
                    raise ValueError('Escolha o tipo de pedido e apresente um motivo entre 10 e 2000 caracteres.')
                content_id=None;order_id=None
                if kind=='refund':
                    order_id=request.form.get('order_id','')
                    order=BillingOrder.query.filter_by(id=order_id,owner_id=account.id).first_or_404()
                    receipt=BillingJournal.query.filter_by(order_id=order.id,kind='receipt').first()
                    if not receipt or order.refund_minor>=order.amount_minor:
                        raise ValueError('O pedido exige um pagamento confirmado com valor por reembolsar.')
                if kind in {'extension','reactivation'}:
                    content_id=integer(request.form.get('content_id'))
                    if not db.session.get(PremiumEnrollment,(account.id,content_id)):
                        raise ValueError('Escolha um curso em que esteja inscrito.')
                duplicate=PremiumServiceRequest.query.filter_by(owner_id=account.id,kind=kind,order_id=order_id,content_id=content_id).filter(
                    PremiumServiceRequest.state.in_(['pending','review','approved'])).first()
                if duplicate:raise ValueError('Já existe um pedido em acompanhamento para esta situação.')
                row=PremiumServiceRequest(owner_id=account.id,kind=kind,content_id=content_id,order_id=order_id,reason=reason)
                db.session.add(row);db.session.flush()
                audit('request.create',row,{'kind':kind,'owner_id':account.id,'order_id':order_id,'content_id':content_id})
                notify(account.id,'learning' if content_id else 'payment','Pedido recebido',REQUEST_KINDS[kind],f'request:{row.id}:created')
                safe_commit();flash('Pedido registado para análise. Não foi efectuada uma devolução ou alteração automática.','success')
                return redirect(url_for('premium.service_requests'))
            except ValueError as exc:db.session.rollback();error=str(exc)
        rows=PremiumServiceRequest.query.filter_by(owner_id=account.id).order_by(PremiumServiceRequest.created_at.desc()).paginate(
            page=pagination_page(),per_page=20,error_out=False)
        orders=BillingOrder.query.filter_by(owner_id=account.id).filter(BillingOrder.refund_minor<BillingOrder.amount_minor,
            BillingOrder.id.in_(db.select(BillingJournal.order_id).where(BillingJournal.kind=='receipt'))).order_by(BillingOrder.created_at.desc()).limit(100).all()
        enrollments=db.session.execute(db.select(PremiumEnrollment,PremiumContent).join(PremiumContent,PremiumContent.id==PremiumEnrollment.content_id).where(
            PremiumEnrollment.owner_id==account.id)).all()
        return render_template('premium/requests.html',rows=rows,orders=orders,enrollments=enrollments,error=error),400 if error else 200

    @admin.route('/pedidos',methods=['GET'])
    @required('any')
    def member_requests():
        from request_values import pagination_page
        kinds=[]
        if can('finance'):kinds.append('refund')
        if can('content'):kinds.extend(['extension','reactivation','assistance'])
        if not kinds:abort(403)
        state=request.args.get('estado','')
        query=PremiumServiceRequest.query.filter(PremiumServiceRequest.kind.in_(kinds))
        if state:
            if state not in REQUEST_STATES:abort(400)
            query=query.filter_by(state=state)
        rows=query.order_by(PremiumServiceRequest.created_at.desc()).paginate(page=pagination_page(),per_page=20,error_out=False)
        return render_template('admin/premium_requests.html',rows=rows,state=state)

    @admin.post('/pedidos/<int:ident>')
    @required('any')
    @limiter.limit('60 per hour')
    def decide_request(ident):
        validate_csrf()
        from premium import audit,check_version
        from billing_models import BillingOrder, BillingJournal
        row=db.get_or_404(PremiumServiceRequest,ident)
        if not can('finance' if row.kind=='refund' else 'content'):abort(403)
        check_version(row)
        decision=request.form.get('decision','').strip();state=request.form.get('state','')
        transitions={'pending':{'review','approved','rejected'},'review':{'approved','rejected'},'approved':{'fulfilled'}}
        if state not in transitions.get(row.state,set()) or not 10<=len(decision)<=2000:
            abort(400,description='Indique uma decisão fundamentada e uma transição válida.')
        try:
            if state=='approved' and row.kind=='refund':
                from decimal import Decimal, InvalidOperation
                try:
                    raw_amount=request.form.get('amount','')
                    if len(raw_amount)>32:raise ValueError()
                    amount=Decimal(raw_amount)
                    if not amount.is_finite() or amount<=0 or amount!=amount.quantize(Decimal('.01')):raise ValueError()
                    amount_minor=int(amount*100)
                except (InvalidOperation,ValueError,OverflowError):raise ValueError('Indique um montante válido com até duas casas decimais.')
                order=db.get_or_404(BillingOrder,row.order_id)
                if amount_minor>order.amount_minor-order.refund_minor:raise ValueError('O montante excede o valor por reembolsar.')
                row.amount_minor=amount_minor
            if state=='fulfilled' and row.kind=='refund':
                # A decision does not fabricate provider confirmation or financial entries.
                refunded=db.session.scalar(db.select(db.func.sum(BillingJournal.amount_minor)).where(
                    BillingJournal.order_id==row.order_id,BillingJournal.kind=='refund',BillingJournal.created_at>=row.created_at)) or 0
                if not row.amount_minor or refunded<row.amount_minor:
                    raise ValueError('Aguarde a confirmação financeira do fornecedor antes de concluir o pedido.')
            if state=='approved' and row.kind in {'extension','reactivation'}:
                until=parse_local(request.form.get('extension_until',''))
                enrollment=db.session.get(PremiumEnrollment,(row.owner_id,row.content_id))
                if not enrollment or until<=utcnow() or enrollment.deadline and until<=enrollment.deadline:
                    raise ValueError('Indique um novo prazo futuro, posterior ao prazo actual.')
                row.extension_until=until;enrollment.deadline=until;enrollment.state='active'
            before=row.state
            row.state=state;row.decision=decision;row.decided_by=str(session.get('admin_id') or 'primary-environment');row.decided_at=utcnow()
            audit('request.decide',row,{'before':before,'after':state,'decision':decision,'amount_minor':row.amount_minor,
                'extension_until':row.extension_until.isoformat() if row.extension_until else None})
            notify(row.owner_id,'learning' if row.content_id else 'payment','Decisão do pedido',REQUEST_KINDS[row.kind]+': '+REQUEST_STATES[state]+'. '+decision,
                f'request:{row.id}:{row.version}:{state}')
            safe_commit();flash('Decisão registada. A aprovação de um reembolso não confirma a devolução.','success')
        except ValueError as exc:db.session.rollback();flash(str(exc),'error')
        return redirect(url_for('premium_admin.member_requests'))

    @public.get('/certificados/verificar/<token>')
    @limiter.limit('30 per minute')
    def verify_certificate(token):
        import re
        if not re.fullmatch('[a-f0-9]{32}',token):abort(404)
        certificate=db.get_or_404(PremiumCertificate,token)
        # Only course and issue date are public; learner names and PDFs remain private.
        revoked = bool(certificate.snapshot.get('revoked_at'))
        return render_template('premium/certificate_verify.html',certificate=certificate,revoked=revoked), 410 if revoked else 200

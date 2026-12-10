"""Server-calculated discounts; neither browser nor payment callbacks set prices."""
import re
from flask import abort, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from admin import validate_csrf
from models import db, utcnow
from premium_models import PremiumCoupon, PremiumPlan, PremiumCouponRedemption
from premium_access import required
from premium_resources import integer, parse_local

def normalized_code(raw):
    code = raw.strip().upper()
    if not re.fullmatch(r'[A-Z0-9_-]{3,32}', code):
        raise ValueError('Código de desconto inválido.')
    return code

def coupon_price(plan, code, *, lock=False, owner_id=None, live=None):
    if not code:
        return None, plan.price_minor
    query = PremiumCoupon.query.filter_by(code=normalized_code(code))
    coupon = (query.with_for_update() if lock else query).first()
    now = utcnow()
    if not coupon or not coupon.active or not coupon.starts_at <= now < coupon.ends_at or coupon.plan_id not in (None, plan.id):
        raise ValueError('Cupão indisponível para este plano.')
    # Integer minor units, round half up; never create a zero-price charge.
    if coupon.new_subscribers_only:
        from billing_models import BillingOrder
        if owner_id is None or live is None or BillingOrder.query.filter(
                BillingOrder.owner_id==owner_id, BillingOrder.live==live,
                BillingOrder.state.in_(('paid','refunded'))).first():
            raise ValueError('Cupão indisponível para este plano.')
    if coupon.fixed_minor is not None:
        if coupon.fixed_currency != plan.currency:
            raise ValueError('Cupão indisponível para este plano.')
        amount = plan.price_minor - coupon.fixed_minor
    else:
        amount = (plan.price_minor * (100 - coupon.percent) + 50) // 100
    if amount < 1:
        raise ValueError('Desconto incompatível com o preço.')
    return coupon, amount

def reserve_coupon(coupon, order):
    """Caller holds the coupon row lock, then persists order and reservation atomically."""
    if coupon is None:
        return
    # SQLite ignores FOR UPDATE: a write to the same row serializes capacity checks.
    # PostgreSQL uses the locked coupon row for all checkout reservations.
    if db.engine.dialect.name == 'sqlite':
        db.session.execute(db.update(PremiumCoupon).where(PremiumCoupon.id==coupon.id)
                           .values(code=PremiumCoupon.code))
    db.session.refresh(coupon, with_for_update=True)
    if not coupon.active or not coupon.starts_at <= utcnow() < coupon.ends_at:
        raise ValueError('Cupão indisponível para este plano.')
    active = PremiumCouponRedemption.query.filter(
        PremiumCouponRedemption.coupon_id==coupon.id,
        PremiumCouponRedemption.live==order.live,
        PremiumCouponRedemption.state.in_(('reserved','confirmed')))
    if coupon.max_uses is not None and active.count() >= coupon.max_uses:
        raise ValueError('Limite de utilizações do cupão atingido.')
    if coupon.max_uses_per_owner is not None and active.filter(
            PremiumCouponRedemption.owner_id==order.owner_id).count() >= coupon.max_uses_per_owner:
        raise ValueError('Limite de utilizações do cupão atingido.')
    db.session.flush()
    db.session.add(PremiumCouponRedemption(order_id=order.id,coupon_id=coupon.id,
        owner_id=order.owner_id,live=order.live,state='reserved'))


def confirm_coupon(order):
    """Stripe renewals share their original checkout reservation."""
    row=db.session.get(PremiumCouponRedemption,order.root_id or order.id)
    if row is None:
        return  # Orders accepted before the capacity migration.
    if row.owner_id!=order.owner_id or row.live!=order.live:
        raise ValueError('Coupon reservation ownership mismatch')
    # A late verified receipt must still be recorded, even after a release.
    row.state='confirmed'


def release_coupon(order):
    """Only an authoritative terminal failure releases an unconsumed checkout."""
    if order.root_id:
        return  # An unsuccessful Stripe invoice is not a closed agreement.
    row=db.session.get(PremiumCouponRedemption,order.id)
    if row and row.state=='reserved':
        row.state='released'


def install_coupons(admin):
    @admin.route('/cupoes', methods=['GET','POST'])
    @required('plans')
    def coupons():
        from premium import audit, commit, check_version
        error = None
        if request.method == 'POST':
            validate_csrf()
            try:
                ident = request.form.get('id')
                row = db.get_or_404(PremiumCoupon, integer(ident)) if ident else PremiumCoupon()
                if ident: check_version(row)
                row.code = normalized_code(request.form.get('code',''))
                fixed = request.form.get('fixed_minor','').strip()
                if fixed:
                    row.fixed_minor = integer(fixed,1,100000000)
                    row.fixed_currency = request.form.get('fixed_currency','').upper()
                    if row.fixed_currency not in ('MZN','USD','EUR','ZAR'):
                        raise ValueError('Moeda inválida.')
                    row.percent = 1  # Retain compatibility with the historical NOT NULL constraint.
                else:
                    row.percent = integer(request.form.get('percent'),1,90)
                    row.fixed_minor = None
                    row.fixed_currency = None
                row.new_subscribers_only = request.form.get('new_subscribers_only')=='on'
                row.manual_only = request.form.get('manual_only')=='on' or row.new_subscribers_only
                plan_id = request.form.get('plan_id','')
                row.plan_id = integer(plan_id) if plan_id else None
                if row.plan_id and not db.session.get(PremiumPlan,row.plan_id):
                    raise ValueError('Plano inexistente.')
                row.starts_at = parse_local(request.form.get('starts_at',''))
                row.ends_at = parse_local(request.form.get('ends_at',''))
                if row.ends_at <= row.starts_at:
                    raise ValueError('A data final deve ser posterior à inicial.')
                for field in ('max_uses','max_uses_per_owner'):
                    if field in request.form:
                        raw = request.form.get(field,'').strip()
                        setattr(row,field,integer(raw,1,1000000) if raw else None)
                if row.max_uses is not None and row.max_uses_per_owner is not None and row.max_uses_per_owner > row.max_uses:
                    raise ValueError('O limite individual não pode exceder o limite global.')
                row.active = request.form.get('active') == 'on'
                db.session.add(row)
                audit('coupon.save',row,{'code':row.code,'percent':row.percent,'active':row.active,'max_uses':row.max_uses,'max_uses_per_owner':row.max_uses_per_owner,'fixed_minor':row.fixed_minor,'fixed_currency':row.fixed_currency,'new_subscribers_only':row.new_subscribers_only,'manual_only':row.manual_only})
                commit()
                return redirect(url_for('premium_admin.coupons'))
            except ValueError as exc:
                db.session.rollback(); error = str(exc)
            except (IntegrityError, StaleDataError):
                db.session.rollback(); abort(409)
        from sqlalchemy import func
        stats = {}
        for coupon_id,live,state,count in db.session.query(PremiumCouponRedemption.coupon_id,
                PremiumCouponRedemption.live,PremiumCouponRedemption.state,func.count()).group_by(
                PremiumCouponRedemption.coupon_id,PremiumCouponRedemption.live,PremiumCouponRedemption.state).all():
            stats.setdefault(coupon_id,{}).setdefault(live,{})[state]=count
        return render_template('admin/premium_coupons.html', stats=stats, rows=PremiumCoupon.query.order_by(PremiumCoupon.id.desc()).all(),
            plans=PremiumPlan.query.order_by(PremiumPlan.name).all(),error=error),400 if error else 200

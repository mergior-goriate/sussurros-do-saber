"""Server-calculated discounts; neither browser nor payment callbacks set prices."""
import re
from flask import abort, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from admin import validate_csrf
from models import db, utcnow
from premium_models import PremiumCoupon, PremiumPlan
from premium_access import required
from premium_resources import integer, parse_local

def normalized_code(raw):
    code = raw.strip().upper()
    if not re.fullmatch(r'[A-Z0-9_-]{3,32}', code):
        raise ValueError('Código de desconto inválido.')
    return code

def coupon_price(plan, code, *, lock=False):
    if not code:
        return None, plan.price_minor
    query = PremiumCoupon.query.filter_by(code=normalized_code(code))
    coupon = (query.with_for_update() if lock else query).first()
    now = utcnow()
    if not coupon or not coupon.active or not coupon.starts_at <= now < coupon.ends_at or coupon.plan_id not in (None, plan.id):
        raise ValueError('Cupão indisponível para este plano.')
    # Integer minor units, round half up; never create a zero-price charge.
    amount = (plan.price_minor * (100 - coupon.percent) + 50) // 100
    if amount < 1:
        raise ValueError('Desconto incompatível com o preço.')
    return coupon, amount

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
                row.percent = integer(request.form.get('percent'),1,90)
                plan_id = request.form.get('plan_id','')
                row.plan_id = integer(plan_id) if plan_id else None
                if row.plan_id and not db.session.get(PremiumPlan,row.plan_id):
                    raise ValueError('Plano inexistente.')
                row.starts_at = parse_local(request.form.get('starts_at',''))
                row.ends_at = parse_local(request.form.get('ends_at',''))
                if row.ends_at <= row.starts_at:
                    raise ValueError('A data final deve ser posterior à inicial.')
                row.active = request.form.get('active') == 'on'
                db.session.add(row)
                audit('coupon.save',row,{'code':row.code,'percent':row.percent,'active':row.active})
                commit()
                return redirect(url_for('premium_admin.coupons'))
            except ValueError as exc:
                db.session.rollback(); error = str(exc)
            except (IntegrityError, StaleDataError):
                db.session.rollback(); abort(409)
        return render_template('admin/premium_coupons.html', rows=PremiumCoupon.query.order_by(PremiumCoupon.id.desc()).all(),
            plans=PremiumPlan.query.order_by(PremiumPlan.name).all(),error=error),400 if error else 200

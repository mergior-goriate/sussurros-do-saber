"""Additional learning products; Article and Journal deliberately have no paywall flag."""
from models import db, utcnow


class PremiumPlan(db.Model):
    __table_args__ = (
        db.CheckConstraint("interval IN ('monthly', 'annual')", name='premium_plan_interval'),
        db.CheckConstraint('price_minor >= 0', name='premium_plan_price'),
        db.CheckConstraint("course_quota_period IN ('contract', 'calendar_month')", name='premium_plan_quota_period'),
        db.CheckConstraint('trial_days BETWEEN 0 AND 30', name='premium_plan_trial_days'),
        db.CheckConstraint('NOT active OR price_minor > 0', name='premium_plan_published_price'),
    )
    id = db.Column(db.Integer, primary_key=True)
    tier = db.Column(db.String(8), nullable=False, default='legacy', server_default='legacy')
    course_limit = db.Column(db.Integer)
    course_quota_period = db.Column(db.String(16), nullable=False, default='contract', server_default='contract')
    trial_days = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    name = db.Column(db.String(100), nullable=False)
    interval = db.Column(db.String(10), nullable=False)
    price_minor = db.Column(db.Integer, nullable=False, default=0)
    currency = db.Column(db.String(3), nullable=False, default='MZN')
    description = db.Column(db.Text, nullable=False, default='')
    benefits = db.Column(db.JSON, nullable=False, default=list, server_default='[]')
    active = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}


class PremiumSubscription(db.Model):
    __table_args__ = (
        db.CheckConstraint("status IN ('active', 'suspended', 'cancelled')", name='premium_subscription_status'),
        db.CheckConstraint('ends_at > starts_at', name='premium_subscription_dates'),
    )
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), nullable=False, unique=True)
    plan_id = db.Column(db.Integer, db.ForeignKey('premium_plan.id'), nullable=False)
    status = db.Column(db.String(12), nullable=False, default='active')
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    # Phase one grants are complimentary and never imply a settled payment.
    source = db.Column(db.String(20), nullable=False, default='complimentary')
    reason = db.Column(db.String(500), nullable=False)
    plan_snapshot = db.Column(db.JSON, nullable=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    owner = db.relationship('Researcher')
    plan = db.relationship('PremiumPlan')
    __mapper_args__ = {'version_id_col': version}


class PremiumContent(db.Model):
    __table_args__ = (db.CheckConstraint("kind IN ('course', 'series', 'event', 'interview')", name='premium_content_kind'),)
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    kind = db.Column(db.String(15), nullable=False)
    summary = db.Column(db.String(1000), nullable=False)
    category = db.Column(db.String(80), nullable=False, default='', server_default='')
    body = db.Column(db.Text, nullable=False)
    published = db.Column(db.Boolean, nullable=False, default=False, index=True)
    open_access_required = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}


class PremiumAudit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor = db.Column(db.String(100), nullable=False)
    action = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    detail = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class PremiumInstructor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), nullable=False)
    affiliation = db.Column(db.String(180), nullable=False, default='')
    biography = db.Column(db.Text, nullable=False, default='')
    active = db.Column(db.Boolean, nullable=False, default=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}


class PremiumResource(db.Model):
    """Additional metadata for the existing catalogue, without duplicating content."""
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), primary_key=True)
    resource_type = db.Column(db.String(20), nullable=False, default='document')
    metadata_fields = db.Column(db.JSON, nullable=False, default=dict)
    instructor_id = db.Column(db.Integer, db.ForeignKey('premium_instructor.id'), index=True)
    instructor = db.relationship('PremiumInstructor')
    state = db.Column(db.String(16), nullable=False, default='draft', index=True)
    publish_at = db.Column(db.DateTime, index=True)
    plan_ids = db.Column(db.JSON, nullable=False, default=list)
    download_allowed = db.Column(db.Boolean, nullable=False, default=False)
    featured = db.Column(db.Boolean, nullable=False, default=False)
    certificate_enabled = db.Column(db.Boolean, nullable=False, default=False)
    notification_cursor = db.Column(db.Integer, nullable=False, default=0)
    notification_done = db.Column(db.Boolean, nullable=False, default=True)
    content = db.relationship('PremiumContent')


class PremiumFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), nullable=False, index=True)
    role = db.Column(db.String(12), nullable=False)
    name = db.Column(db.String(180), nullable=False)
    mime = db.Column(db.String(100), nullable=False)
    size = db.Column(db.Integer, nullable=False)
    digest = db.Column(db.String(64), nullable=False)
    payload = db.deferred(db.Column(db.LargeBinary, nullable=False))
    external_id = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class PremiumLesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), nullable=False, index=True)
    module = db.Column(db.String(120), nullable=False, default='')
    title = db.Column(db.String(180), nullable=False)
    body = db.Column(db.Text, nullable=False, default='')
    position = db.Column(db.Integer, nullable=False, default=1)
    video_file_id = db.Column(db.Integer, db.ForeignKey('premium_file.id'))
    document_file_id = db.Column(db.Integer, db.ForeignKey('premium_file.id'))
    questions = db.Column(db.JSON, nullable=False, default=list)
    published = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}


class PremiumProgress(db.Model):
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), primary_key=True)
    favourite = db.Column(db.Boolean, nullable=False, default=False)
    position = db.Column(db.Integer, nullable=False, default=1)
    bookmark = db.Column(db.String(500), nullable=False, default='')
    results = db.Column(db.JSON, nullable=False, default=dict)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow, index=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}


class PremiumEvent(db.Model):
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), primary_key=True)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    mode = db.Column(db.String(12), nullable=False, default='virtual')
    capacity = db.Column(db.Integer, nullable=False, default=100)
    speakers = db.Column(db.String(1000), nullable=False, default='')
    venue = db.Column(db.String(500), nullable=False, default='')
    meeting_url = db.Column(db.String(1000), nullable=False, default='')
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}
    __table_args__ = (db.CheckConstraint('ends_at > starts_at AND capacity > 0', name='premium_event_valid'),)


class PremiumRegistration(db.Model):
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), primary_key=True)
    state = db.Column(db.String(16), nullable=False, default='registered')
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    owner = db.relationship('Researcher')


class PremiumCollectionItem(db.Model):
    collection_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), primary_key=True)
    position = db.Column(db.Integer, nullable=False)


class PremiumCertificate(db.Model):
    id = db.Column(db.String(32), primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), nullable=False)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), nullable=False)
    content_version = db.Column(db.Integer, nullable=False)
    snapshot = db.Column(db.JSON, nullable=False)
    issued_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    __table_args__ = (db.UniqueConstraint('owner_id','content_id','content_version', name='premium_certificate_once'),)


class PremiumSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    values = db.Column(db.JSON, nullable=False, default=dict)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}


class PremiumStaff(db.Model):
    admin_id = db.Column(db.Integer, db.ForeignKey('admin_user.id'), primary_key=True)
    permissions = db.Column(db.JSON, nullable=False, default=list)


class PremiumPlanTerms(db.Model):
    plan_id = db.Column(db.Integer, db.ForeignKey('premium_plan.id'), primary_key=True)
    renewal = db.Column(db.String(2000), nullable=False, default='')
    cancellation = db.Column(db.String(2000), nullable=False, default='')
    refund = db.Column(db.String(2000), nullable=False, default='')
    limitations = db.Column(db.String(2000), nullable=False, default='')


class PremiumCategory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    description = db.Column(db.String(500), nullable=False, default='')


class PremiumUsage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event_key = db.Column(db.String(180), nullable=False, unique=True)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), nullable=False, index=True)
    action = db.Column(db.String(30), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)



class PremiumAccessHistory(db.Model):
    """First authorised access, retained independently of later progress updates."""
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id'), primary_key=True)
    first_access_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class PremiumEnrollment(db.Model):
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id'), primary_key=True)
    enrolled_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    deadline = db.Column(db.DateTime)
    state = db.Column(db.String(16), nullable=False, default='active')
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}
    __table_args__ = (db.CheckConstraint("state IN ('active','completed','suspended')", name='premium_enrollment_state'),)


class PremiumServiceRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), nullable=False, index=True)
    kind = db.Column(db.String(16), nullable=False)
    content_id = db.Column(db.Integer, db.ForeignKey('premium_content.id'))
    order_id = db.Column(db.String(32), db.ForeignKey('billing_order.id'))
    reason = db.Column(db.String(2000), nullable=False)
    state = db.Column(db.String(16), nullable=False, default='pending')
    decision = db.Column(db.String(2000), nullable=False, default='')
    amount_minor = db.Column(db.Integer)
    extension_until = db.Column(db.DateTime)
    decided_by = db.Column(db.String(100))
    decided_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    version = db.Column(db.Integer, nullable=False, default=1)
    owner = db.relationship('Researcher')
    order = db.relationship('BillingOrder')
    __mapper_args__ = {'version_id_col': version}
    __table_args__ = (
        db.CheckConstraint("kind IN ('refund','extension','reactivation','assistance')", name='premium_request_kind'),
        db.CheckConstraint("state IN ('pending','review','approved','rejected','fulfilled')", name='premium_request_state'),
        db.CheckConstraint('amount_minor IS NULL OR amount_minor > 0', name='premium_request_amount'),
    )


class PremiumCoupon(db.Model):
    """Reusable percentage code; prices are frozen at the accepted checkout."""
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), nullable=False, unique=True)
    percent = db.Column(db.Integer, nullable=False)
    fixed_minor = db.Column(db.Integer)
    fixed_currency = db.Column(db.String(3))
    new_subscribers_only = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    manual_only = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    max_uses = db.Column(db.Integer)
    max_uses_per_owner = db.Column(db.Integer)
    plan_id = db.Column(db.Integer, db.ForeignKey('premium_plan.id'))
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}
    __table_args__ = (
        db.CheckConstraint("(fixed_minor IS NULL AND fixed_currency IS NULL) OR (fixed_minor > 0 AND fixed_currency IN ('MZN','USD','EUR','ZAR'))", name='premium_coupon_fixed'),
        db.CheckConstraint('max_uses IS NULL OR max_uses > 0', name='premium_coupon_max_uses'),
        db.CheckConstraint('max_uses_per_owner IS NULL OR max_uses_per_owner > 0', name='premium_coupon_max_owner'),
        db.CheckConstraint('percent BETWEEN 1 AND 90', name='premium_coupon_percent'),
        db.CheckConstraint('ends_at > starts_at', name='premium_coupon_dates'),
    )


class PremiumCouponRedemption(db.Model):
    """One reservation per accepted checkout, including a Stripe agreement."""
    order_id = db.Column(db.String(32), db.ForeignKey('billing_order.id'), primary_key=True)
    coupon_id = db.Column(db.Integer, db.ForeignKey('premium_coupon.id'), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('researcher.id'), nullable=False)
    live = db.Column(db.Boolean, nullable=False)
    state = db.Column(db.String(12), nullable=False, default='reserved')
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        db.CheckConstraint("state IN ('reserved','confirmed','released')", name='premium_coupon_redemption_state'),
        db.Index('ix_coupon_redemption_capacity', 'coupon_id', 'live', 'state', 'owner_id'),
    )


class PremiumEditionLink(db.Model):
    """One editorially reviewed pairing, with independent publication states."""
    pt_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), primary_key=True)
    en_id = db.Column(db.Integer, db.ForeignKey('premium_content.id', ondelete='CASCADE'), nullable=False, unique=True)
    pt_version = db.Column(db.Integer, nullable=False)
    en_version = db.Column(db.Integer, nullable=False)
    reviewed_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    __table_args__ = (db.CheckConstraint('pt_id <> en_id', name='premium_edition_distinct'),)

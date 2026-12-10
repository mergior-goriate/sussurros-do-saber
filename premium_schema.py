"""Additive Premium schema installation; never touches articles or journals."""
from sqlalchemy import select, func, inspect
from models import db
from premium_models import PremiumPlan, PremiumSubscription, PremiumContent, PremiumAudit


def upgrade_premium_schema(connection):
    tables = [model.__table__ for model in (PremiumPlan, PremiumSubscription, PremiumContent, PremiumAudit)]
    db.metadata.create_all(connection, tables=tables, checkfirst=True)
    from premium_catalogue_schema import upgrade_catalogue_schema
    upgrade_catalogue_schema(connection)
    upgrade_learning_schema(connection)
    upgrade_trial_schema(connection)
    upgrade_quota_schema(connection)
    upgrade_advanced_schema(connection)
    upgrade_coupon_limits_schema(connection)
    if not connection.scalar(select(func.count()).select_from(PremiumPlan.__table__)):
        connection.execute(PremiumPlan.__table__.insert(), [
            dict(name='Premium Mensal', interval='monthly', price_minor=0, currency='MZN',
                 description='Acesso à biblioteca Premium durante o período atribuído.', active=False, version=1),
            dict(name='Premium Anual', interval='annual', price_minor=0, currency='MZN',
                 description='Acesso à biblioteca Premium durante o período atribuído.', active=False, version=1),
        ])


def upgrade_learning_schema(connection):
    import premium_models
    names = ('premium_instructor','premium_resource','premium_file','premium_lesson','premium_progress','premium_event',
             'premium_registration','premium_collection_item','premium_certificate','premium_setting',
             'premium_staff','premium_plan_terms','premium_category','premium_usage')
    db.metadata.create_all(connection, tables=[db.metadata.tables[name] for name in names], checkfirst=True)
    upgrade_instructor_schema(connection)


def upgrade_instructor_schema(connection):
    from premium_models import PremiumInstructor
    PremiumInstructor.__table__.create(connection, checkfirst=True)
    if inspect(connection).has_table('premium_resource'):
        columns = {column['name'] for column in inspect(connection).get_columns('premium_resource')}
        if 'instructor_id' not in columns:
            connection.exec_driver_sql('ALTER TABLE premium_resource ADD COLUMN instructor_id INTEGER REFERENCES premium_instructor(id)')
        connection.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_premium_resource_instructor_id ON premium_resource (instructor_id)')



def upgrade_trial_schema(connection):
    if inspect(connection).has_table('premium_plan'):
        columns = {column['name'] for column in inspect(connection).get_columns('premium_plan')}
        if 'trial_days' not in columns:
            connection.exec_driver_sql('ALTER TABLE premium_plan ADD COLUMN trial_days INTEGER NOT NULL DEFAULT 0 CHECK (trial_days BETWEEN 0 AND 30)')

def upgrade_advanced_schema(connection):
    from premium_models import PremiumCoupon, PremiumEditionLink
    for model in (PremiumCoupon, PremiumEditionLink):
        model.__table__.create(connection, checkfirst=True)
    if inspect(connection).has_table('premium_file'):
        if 'external_id' not in {c['name'] for c in inspect(connection).get_columns('premium_file')}:
            connection.exec_driver_sql('ALTER TABLE premium_file ADD COLUMN external_id VARCHAR(200)')


def upgrade_quota_schema(connection):
    if inspect(connection).has_table('premium_plan'):
        columns = {c['name'] for c in inspect(connection).get_columns('premium_plan')}
        if 'course_quota_period' not in columns:
            connection.exec_driver_sql("ALTER TABLE premium_plan ADD COLUMN course_quota_period VARCHAR(16) NOT NULL DEFAULT 'contract' CHECK (course_quota_period IN ('contract', 'calendar_month'))")


def upgrade_coupon_limits_schema(connection):
    """Add campaign limits without altering accepted financial snapshots."""
    from premium_models import PremiumCouponRedemption
    inspector = inspect(connection)
    if inspector.has_table('premium_coupon'):
        columns = {c['name'] for c in inspector.get_columns('premium_coupon')}
        for name in ('max_uses', 'max_uses_per_owner'):
            if name not in columns:
                connection.exec_driver_sql(f'ALTER TABLE premium_coupon ADD COLUMN {name} INTEGER CHECK ({name} IS NULL OR {name} > 0)')
        additions = {
            'fixed_minor': 'INTEGER CHECK (fixed_minor IS NULL OR fixed_minor > 0)',
            'fixed_currency': "VARCHAR(3) CHECK (fixed_currency IS NULL OR fixed_currency IN ('MZN','USD','EUR','ZAR'))",
            'new_subscribers_only': 'BOOLEAN NOT NULL DEFAULT FALSE',
            'manual_only': 'BOOLEAN NOT NULL DEFAULT FALSE',
        }
        for name, definition in additions.items():
            if name not in columns:
                connection.exec_driver_sql(f'ALTER TABLE premium_coupon ADD COLUMN {name} {definition}')
        if inspector.has_table('billing_order'):
            PremiumCouponRedemption.__table__.create(connection, checkfirst=True)

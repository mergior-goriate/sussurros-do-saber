"""Contractual course quota windows; timestamps are naive UTC as in models.utcnow."""
from datetime import timedelta

MAPUTO_OFFSET = timedelta(hours=2)


def quota_window(snapshot, starts_at, ends_at, now):
    """Preserve legacy period quotas; monthly quotas reset at Maputo midnight."""
    if not starts_at <= now < ends_at:
        raise ValueError('Outside contracted access period')
    mode = snapshot.get('course_quota_period', 'contract')
    if mode == 'contract':
        return starts_at, ends_at
    if mode != 'calendar_month':
        raise ValueError('Invalid contracted quota period')
    local = now + MAPUTO_OFFSET
    first = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if first.month == 12:
        following = first.replace(year=first.year+1, month=1)
    else:
        following = first.replace(month=first.month+1)
    return max(starts_at, first-MAPUTO_OFFSET), min(ends_at, following-MAPUTO_OFFSET)

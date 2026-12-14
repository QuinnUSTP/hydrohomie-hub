from django import template

from monitor import alert_approval

register = template.Library()


@register.simple_tag
def pending_alert_count():
    """How many flood alerts are waiting for staff. Never breaks a page."""
    try:
        return alert_approval.pending_count()
    except Exception:
        return 0

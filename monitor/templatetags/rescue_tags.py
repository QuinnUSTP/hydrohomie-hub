from django import template

from monitor import rescue

register = template.Library()


@register.simple_tag
def new_help_count():
    """How many help requests have not been acknowledged. Never breaks a page."""
    try:
        return rescue.new_count()
    except Exception:
        return 0

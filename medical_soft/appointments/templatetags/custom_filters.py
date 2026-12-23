# appointments/templatetags/custom_filters.py
from django import template

register = template.Library()

@register.filter
def get_item(dictionary, key):
    return dictionary.get(key)


@register.filter
def status_color(status):
    colors = {
        'scheduled': '#3498db',  # blue
        'completed': '#2ecc71',  # green
        'missed': '#e74c3c',     # red
        'cancelled': '#95a5a6'   # gray
    }
    return colors.get(status, '#3498db')  # default to blue if status not found
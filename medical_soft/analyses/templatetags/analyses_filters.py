# analyses/templatetags/analyses_filters.py
from django import template

register = template.Library()

@register.filter
def get_item(dictionary, key):
    if dictionary is not None:
        return dictionary.get(str(key))
    return None

@register.filter
def is_number(value):
    return str(value).isdigit()
# medical_records/templatetags/custom_filters.py
from django import template

register = template.Library()

@register.filter(name='remove_field')
def remove_field(bound_field, field_name):
    """
    Removes a field from a crispy form rendering.
    """
    if hasattr(bound_field, 'form'):
        form = bound_field.form
        if hasattr(form, 'fields') and field_name in form.fields:
            new_form = form.__class__(form.data, instance=form.instance)
            del new_form.fields[field_name]
            return new_form
    return bound_field
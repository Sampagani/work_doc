from django import template

register = template.Library()


@register.filter
def initials(person):
    """Deux lettres pour un patient ou un compte sans photo : prénom puis nom."""
    names = [(getattr(person, field, '') or '').strip() for field in ('first_name', 'last_name')]
    letters = ''.join(name[0] for name in names if name)
    return (letters or (getattr(person, 'username', '') or '?')[:1]).upper()

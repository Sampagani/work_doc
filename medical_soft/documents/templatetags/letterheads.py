from django import template

from documents import letterhead as heads

register = template.Library()


@register.simple_tag(takes_context=True)
def billing_letterhead(context):
    """En-tête d'une facture, d'un reçu ou d'un relevé, au nom du médecin de la facture ou du relevé."""
    clinic, invoice = context['clinic'], context.get('invoice')
    doctor = invoice.consultation.doctor if invoice else context.get('doctor')
    return heads.letterhead(clinic, doctor, footer=clinic.print_footer, billing=True)

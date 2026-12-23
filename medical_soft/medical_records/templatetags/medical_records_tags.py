# medical_records/templatetags/medical_records_tags.py
from django import template
from medical_records.models import Consultation

register = template.Library()

@register.simple_tag
def get_latest_consultation(patient):
    """
    Fetches the latest consultation for a given patient.
    Returns None if no consultations exist.
    """
    if not patient:
        return None
    return Consultation.objects.filter(patient=patient).order_by('-started_at').first()
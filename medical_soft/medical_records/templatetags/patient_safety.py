from django import template

from accounts.permissions import can_prescribe, is_care_staff
from medical_records.allergies import NO_ALLERGY_TEXTS, free_text_allergies, normalize
from medical_records.forms import AllergyForm
from medical_records.models import Patient

register = template.Library()


@register.inclusion_tag('medical_records/_patient_banner.html', takes_context=True)
def patient_banner(context):
    """Bandeau de sécurité affiché en haut de chaque page qui concerne un patient."""
    user = context.get('user')
    consultation = context.get('consultation')
    patient = context.get('patient') or getattr(consultation, 'patient', None)
    if not isinstance(patient, Patient) or not patient.pk or user is None or not is_care_staff(user):
        return {'patient': None}

    history = getattr(patient, 'medical_history', None)
    allergies = list(patient.allergy_list.all())
    free_text = free_text_allergies(patient)
    declared_none = patient.no_known_allergies or (
        history is not None and normalize(history.allergies) in NO_ALLERGY_TEXTS)
    return {
        'patient': patient,
        'allergies': allergies,
        'free_text': free_text,
        'has_allergies': bool(allergies or free_text),
        'no_known_allergies': declared_none,
        'serious_conditions': ((history and history.serious_conditions) or '').strip(),
        'past_illnesses': ((history and history.past_illnesses) or '').strip(),
        'can_restore': context.get('can_archive_patient'),
        'csrf_token': context.get('csrf_token'),
    }


@register.inclusion_tag('medical_records/_allergy_editor.html', takes_context=True)
def allergy_editor(context, patient):
    """Liste des allergies du patient, avec ajout et retrait."""
    user = context['user']
    return {
        'patient': patient,
        'allergies': patient.allergy_list.all(),
        'free_text': free_text_allergies(patient),
        'form': AllergyForm(auto_id='allergy_%s'),
        'can_edit': can_prescribe(user) or user.user_type == 'nurse',
        'next': context['request'].get_full_path(),
        'csrf_token': context.get('csrf_token'),
    }

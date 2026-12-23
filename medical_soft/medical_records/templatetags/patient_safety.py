from django import template
from django.utils import timezone

from accounts.permissions import can_prescribe, is_care_staff
from dashboard.navigation import record_head
from medical_records.allergies import NO_ALLERGY_TEXTS, free_text_allergies, normalize
from medical_records.dossier import due_vaccinations
from medical_records.forms import AllergyForm, ProblemForm, VaccinationForm
from medical_records.models import Consultation, Patient
from prescriptions.services import current_treatment, treatment_alert

register = template.Library()


@register.inclusion_tag('medical_records/_patient_banner.html', takes_context=True)
def patient_banner(context):
    """Bandeau de sécurité affiché en haut de chaque page qui concerne un patient.

    Une page du dossier donne « record_tab » : le nom du patient, les actions et les onglets entourent le bandeau.
    """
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
    tab = context.get('record_tab')
    visit = consultation if isinstance(consultation, Consultation) else None
    return {
        'head': record_head(user, patient, tab, visit) if tab else None,
        'kidney': context.get('kidney') if tab else None,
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


def _card_context(context, patient, can_edit):
    return {'patient': patient, 'can_edit': can_edit, 'next': context['request'].get_full_path(),
            'csrf_token': context.get('csrf_token')}


@register.inclusion_tag('medical_records/_problems.html', takes_context=True)
def problem_editor(context, patient):
    """Maladies suivies : actives d'abord, guéries repliées."""
    problems = list(patient.problems.all())
    return {
        **_card_context(context, patient, can_prescribe(context['user'])),
        'problems': [problem for problem in problems if problem.status != 'resolved'],
        'resolved': [problem for problem in problems if problem.status == 'resolved'],
        'form': ProblemForm(auto_id='problem_%s'),
    }


@register.inclusion_tag('medical_records/_vaccinations.html', takes_context=True)
def vaccination_editor(context, patient):
    user = context['user']
    return {
        **_card_context(context, patient, can_prescribe(user) or user.user_type == 'nurse'),
        'vaccinations': patient.vaccination_list.all(),
        'due': due_vaccinations(patient),
        'today': timezone.localdate(),
        'form': VaccinationForm(auto_id='vaccination_%s'),
    }


@register.inclusion_tag('medical_records/_current_treatment.html', takes_context=True)
def current_treatment_card(context, patient):
    alert = treatment_alert(patient)
    return {
        **_card_context(context, patient, can_prescribe(context['user'])),
        'treatment': current_treatment(patient),
        'alert': alert,
        'ended': bool(alert and alert.treatment_until < timezone.localdate()),
        'open_consultation': patient.patient_consultations.filter(status='in_progress').first(),
    }

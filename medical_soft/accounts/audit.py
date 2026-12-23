"""Journal d'accès : retrouve le patient concerné par une page et note l'accès."""
import logging

from django.apps import apps
from django.contrib import admin
from django.core.exceptions import ObjectDoesNotExist, ValidationError

logger = logging.getLogger(__name__)

# À quoi correspond « pk » dans les adresses de chaque application.
PK_MODELS = {
    'medical_records': 'medical_records.Patient',
    'appointments': 'appointments.Appointment',
    'prescriptions': 'prescriptions.Prescription',
    'analyses': 'analyses.AnalysesTest',
    'billing': 'billing.Invoice',
    'reminders': 'appointments.Appointment',
}
VIEW_PK_MODELS = {
    'medical_records:consultation_delete': 'medical_records.Consultation',
    'medical_records:allergy_delete': 'medical_records.Allergy',
    'medical_records:problem_edit': 'medical_records.Problem',
    'medical_records:problem_delete': 'medical_records.Problem',
    'medical_records:vaccination_edit': 'medical_records.Vaccination',
    'medical_records:vaccination_delete': 'medical_records.Vaccination',
}
# Enregistrement automatique, toutes les quelques secondes : il noierait le journal.
# L'enregistrement réel de l'examen, lui, est noté.
QUIET_VIEWS = {'medical_records:consultation_draft'}
# Champs à suivre pour remonter d'un enregistrement à son patient.
PATHS_TO_PATIENT = ('patient', 'consultation', 'prescription', 'analyses_test', 'invoice', 'document', 'order')


def patient_of(record):
    """Patient auquel appartient un enregistrement, ou None."""
    for _ in range(4):
        if record is None or record._meta.label == 'medical_records.Patient':
            return record
        fields = {field.name for field in record._meta.fields}
        path = next((name for name in PATHS_TO_PATIENT if name in fields), None)
        record = getattr(record, path) if path else None
    return None


def _find(model, pk):
    try:
        return patient_of(apps.get_model(model)._default_manager.get(pk=pk))
    except (ObjectDoesNotExist, ValueError, TypeError, ValidationError):
        return None


def _find_by_file(name):
    for model, field in (('medical_records.ConsultationFile', 'file'),
                         ('medical_records.ECG', 'ecg_pdf'),
                         ('analyses.LabDocument', 'file'),
                         ('orientations.OrientationLetter', 'reply_file'),
                         ('documents.Consent', 'signed_file'),
                         ('lab_import.LabMessage', 'file'),
                         ('medical_records.Patient', 'profile_image')):
        record = apps.get_model(model)._default_manager.filter(**{field: name}).first()
        if record:
            return patient_of(record)
    return None


def _admin_model(url_name):
    for model in admin.site._registry:
        if (url_name or '').startswith(f'{model._meta.app_label}_{model._meta.model_name}_'):
            return model._meta.label
    return None


def find_patient(request, kwargs):
    match = request.resolver_match
    if match.app_name == 'admin':
        model = _admin_model(match.url_name)
        return _find(model, kwargs['object_id']) if model and 'object_id' in kwargs else None
    if match.view_name == 'media':
        # Les photos des listes ne sont pas des ouvertures de dossier.
        path = kwargs.get('path', '')
        return None if path.startswith(('patient_images/', 'profile_images/')) else _find_by_file(path)

    for name in ('patient_id', 'patient_pk'):
        if name in kwargs:
            return _find('medical_records.Patient', kwargs[name])
    consultation_id = kwargs.get('consultation_id') or request.GET.get('consultation_id')
    if consultation_id:
        return _find('medical_records.Consultation', consultation_id)
    if 'item_id' in kwargs:
        return _find('prescriptions.PrescriptionItem', kwargs['item_id'])
    if 'document_id' in kwargs:
        return _find('analyses.LabDocument', kwargs['document_id'])
    if 'assessment_id' in kwargs:
        return _find('riskcalculation.RiskAssessment', kwargs['assessment_id'])
    if 'payment_id' in kwargs:
        return _find('billing.Payment', kwargs['payment_id'])
    if 'consent_id' in kwargs:
        return _find('documents.Consent', kwargs['consent_id'])
    if 'print_id' in kwargs:
        return _find('documents.DocumentPrint', kwargs['print_id'])
    if 'message_id' in kwargs and match.app_name == 'lab_import':
        return _find('lab_import.LabMessage', kwargs['message_id'])
    if 'record_id' in kwargs:
        from documents.engine import MODELS
        model = MODELS.get(kwargs.get('kind'))
        return _find(model, kwargs['record_id']) if model else None
    if 'pk' in kwargs:
        model = VIEW_PK_MODELS.get(match.view_name) or PK_MODELS.get(match.app_name)
        if match.app_name == 'orientations':
            model = ('orientations.MedicalCertificate' if 'certificate' in match.url_name
                     else 'orientations.OrientationLetter')
        if model:
            return _find(model, kwargs['pk'])
    return None


def note_export(request, what):
    """Note la sortie d'une liste entière : elle ne concerne pas un seul patient (numéro 0)."""
    apps.get_model('accounts.AccessLog').objects.create(
        user=request.user, username=request.user.get_username(), action='export', patient_id=0,
        patient_name=f"Export : {what}"[:255], page=(request.resolver_match.view_name or '')[:100],
        ip_address=request.META.get('REMOTE_ADDR') or None)


def describe_request(request, kwargs):
    patient = find_patient(request, kwargs)
    if patient is None:
        return None
    # Copie : le nom doit rester lisible même si la vue modifie ou supprime le patient.
    return {'patient_id': patient.pk, 'patient_name': str(patient)}


def _action(request, response):
    name = request.resolver_match.url_name or ''
    if response.status_code == 403:
        return 'denied'
    if request.resolver_match.view_name == 'media':
        return 'file'
    if 'print' in name:
        return 'print'
    if request.method == 'POST':
        saved = 300 <= response.status_code < 400 or 'json' in response.headers.get('Content-Type', '')
        if saved:
            return 'delete' if 'delete' in name else 'change'
    return 'view'


def write_entry(request, response):
    """Une panne du journal ne doit jamais empêcher de soigner : elle est seulement signalée."""
    audit = getattr(request, 'audit', None)
    if not audit or (response.status_code >= 400 and response.status_code != 403):
        return
    if request.resolver_match.view_name in QUIET_VIEWS and response.status_code != 403:
        return
    try:
        apps.get_model('accounts.AccessLog').objects.create(
            user=request.user if request.user.is_authenticated else None,
            username=request.user.get_username(),
            action=_action(request, response),
            page=(request.resolver_match.view_name or '')[:100],
            detail=request.POST.get('action', '')[:50] if request.method == 'POST' else '',
            ip_address=request.META.get('REMOTE_ADDR') or None,
            **audit,
        )
    except Exception:
        logger.exception("Le journal d'accès n'a pas pu être écrit.")

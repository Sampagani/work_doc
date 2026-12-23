"""Diagnostics codés, brouillons d'examen et suppression définitive d'un dossier patient."""
from django.apps import apps
from django.db import transaction

from analyses.models import AnalysesTest, LabDocument, MedicalTestResult
from billing.models import Payment

from .models import Allergy, ConsultationDiagnosis, ConsultationFile, DiagnosisCode, ECG, MedicalHistory, Patient, Problem, Vaccination


EXAMINATION_FIELDS = ('chief_complaint', 'physical_examination', 'clinical_notes', 'diagnosis')


def set_diagnoses(consultation, codes):
    """Remplace les diagnostics codés. Renvoie les codes inconnus, qui sont ignorés."""
    codes = list(dict.fromkeys(code.strip().upper() for code in codes if code.strip()))
    # Un code déjà dans le dossier reste valable même s'il a quitté le catalogue.
    labels = dict(consultation.coded_diagnoses.values_list('code', 'label'))
    labels = {**dict(DiagnosisCode.objects.filter(code__in=codes).values_list('code', 'label')), **labels}
    with transaction.atomic():
        consultation.coded_diagnoses.all().delete()
        ConsultationDiagnosis.objects.bulk_create(
            ConsultationDiagnosis(consultation=consultation, code=code, label=labels[code], position=position)
            for position, code in enumerate(code for code in codes if code in labels))
    return [code for code in codes if code not in labels]


def _clean(text):
    return (text or '').replace('\r\n', '\n').strip()


def unsaved_drafts(consultation):
    """Brouillons qui diffèrent de l'examen enregistré."""
    saved = {name: _clean(getattr(consultation, name)) for name in EXAMINATION_FIELDS}
    codes = list(consultation.coded_diagnoses.values_list('code', flat=True))
    return [
        draft for draft in consultation.drafts.select_related('author')
        if any(_clean(draft.data.get(name)) != value for name, value in saved.items())
        or draft.data.get('codes', []) != codes
    ]


def patient_contents(patient):
    """Ce qui disparaîtrait avec le patient : [(libellé, nombre), …]"""
    consultations = patient.patient_consultations.all()
    counts = [
        ('consultations', consultations.count()),
        ('ordonnances', patient.prescriptions.count()),
        ("demandes d'analyses", patient.analyses_tests.count()),
        ("lettres d'orientation", patient.orientation_letters.count()),
        ('certificats', patient.medical_certificates.count()),
        ('consentements', patient.consents.count()),
        ('maladies suivies', patient.problems.count()),
        ('vaccinations', patient.vaccination_list.count()),
        ('factures', patient.invoices.count()),
        ('paiements', Payment.objects.filter(invoice__patient=patient).count()),
        ('tâches', patient.tasks.count()),
        ('rendez-vous', patient.appointments.count()),
        ('calculs de risque', patient.risk_assessments.count()),
        ('fichiers et ECG', LabDocument.objects.filter(analyses_test__patient=patient).count()
         + ConsultationFile.objects.filter(consultation__in=consultations).count()
         + ECG.objects.filter(consultation__in=consultations).exclude(ecg_pdf='').exclude(ecg_pdf=None).count()),
    ]
    return [(label, count) for label, count in counts if count]


def delete_patient_permanently(patient):
    """Efface le dossier, ses fichiers et l'historique de ses modifications."""
    consultations = patient.patient_consultations.all()
    files = [record.file for record in ConsultationFile.objects.filter(consultation__in=consultations)]
    files += [record.ecg_pdf for record in ECG.objects.filter(consultation__in=consultations)]
    files += [record.file for record in LabDocument.objects.filter(analyses_test__patient=patient)]
    files += [record.reply_file for record in patient.orientation_letters.all()]
    files += [record.signed_file for record in patient.consents.all()]
    lab_messages = apps.get_model('lab_import.LabMessage').objects.filter(order__patient=patient)
    files += [record.file for record in lab_messages]
    orders = list(AnalysesTest.history.filter(patient_id=patient.pk).values_list('id', flat=True))
    files = [(file.storage, file.name) for file in files + [patient.profile_image] if file]
    patient_id = patient.pk

    with transaction.atomic():
        lab_messages.delete()
        patient.delete()
        Patient.history.filter(id=patient_id).delete()
        MedicalHistory.history.filter(patient_id=patient_id).delete()
        Allergy.history.filter(patient_id=patient_id).delete()
        Problem.history.filter(patient_id=patient_id).delete()
        Vaccination.history.filter(patient_id=patient_id).delete()
        MedicalTestResult.history.filter(analyses_test_id__in=orders).delete()
        AnalysesTest.history.filter(patient_id=patient_id).delete()
        # Les fichiers ne partent que si la base a bien tout effacé.
        for storage, name in files:
            transaction.on_commit(lambda storage=storage, name=name: storage.delete(name))

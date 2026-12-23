"""Suppression définitive d'un dossier patient."""
from django.db import transaction

from .models import Allergy, ConsultationFile, ECG, MedicalHistory, Patient


def patient_contents(patient):
    """Ce qui disparaîtrait avec le patient : [(libellé, nombre), …]"""
    consultations = patient.patient_consultations.all()
    counts = [
        ('consultations', consultations.count()),
        ('ordonnances', patient.prescriptions.count()),
        ("demandes d'analyses", patient.analyses_tests.count()),
        ("lettres d'orientation", patient.orientation_letters.count()),
        ('certificats', patient.medical_certificates.count()),
        ('factures', patient.invoices.count()),
        ('rendez-vous', patient.appointments.count()),
        ('fichiers et ECG', ConsultationFile.objects.filter(consultation__in=consultations).count()
         + ECG.objects.filter(consultation__in=consultations).exclude(ecg_pdf='').exclude(ecg_pdf=None).count()),
    ]
    return [(label, count) for label, count in counts if count]


def delete_patient_permanently(patient):
    """Efface le dossier, ses fichiers et l'historique de ses modifications."""
    consultations = patient.patient_consultations.all()
    files = [record.file for record in ConsultationFile.objects.filter(consultation__in=consultations)]
    files += [record.ecg_pdf for record in ECG.objects.filter(consultation__in=consultations)]
    files = [(file.storage, file.name) for file in files + [patient.profile_image] if file]
    patient_id = patient.pk

    with transaction.atomic():
        patient.delete()
        Patient.history.filter(id=patient_id).delete()
        MedicalHistory.history.filter(patient_id=patient_id).delete()
        Allergy.history.filter(patient_id=patient_id).delete()
        # Les fichiers ne partent que si la base a bien tout effacé.
        for storage, name in files:
            transaction.on_commit(lambda storage=storage, name=name: storage.delete(name))

"""Vues d'ensemble du dossier : ligne de temps, rappels de vaccins, comparaison de deux visites."""
from datetime import datetime, time, timedelta

from django.db.models import Exists, OuterRef
from django.utils import timezone

from .allergies import normalize
from .models import ConsultationFile, ECG, Vaccination

VACCINE_WARNING_DAYS = 30

EVENT_TYPES = [
    ('visit', 'Consultations', 'fa-stethoscope'),
    ('prescription', 'Ordonnances', 'fa-prescription-bottle-alt'),
    ('analysis', 'Analyses', 'fa-vial'),
    ('document', 'Documents', 'fa-file-medical'),
    ('appointment', 'Rendez-vous', 'fa-calendar-days'),
    ('vaccine', 'Vaccins', 'fa-syringe'),
    ('risk', 'Scores', 'fa-calculator'),
]


def _aware(day, hour=time.min):
    return timezone.make_aware(datetime.combine(day, hour))


def timeline(patient, kind=None):
    """Tous les événements du dossier, du plus récent au plus ancien."""
    icons = {name: icon for name, _, icon in EVENT_TYPES}
    events = []

    def add(name, at, title, detail='', url_name=None, pk=None, url=None):
        events.append({'kind': name, 'icon': icons[name], 'at': at, 'title': title, 'detail': detail,
                       'url_name': url_name, 'pk': pk, 'url': url})

    if kind in (None, 'visit'):
        for visit in patient.patient_consultations.select_related('doctor').prefetch_related('coded_diagnoses'):
            codes = ', '.join(str(diagnosis) for diagnosis in visit.coded_diagnoses.all())
            detail = ' · '.join(filter(None, (visit.chief_complaint, codes or visit.diagnosis)))
            add('visit', visit.started_at, f"Consultation, Dr. {visit.doctor.last_name or visit.doctor.username}",
                detail, 'medical_records:consultation_page', visit.pk)
    if kind in (None, 'prescription'):
        for prescription in patient.prescriptions.prefetch_related('items__medicine'):
            title = 'Ordonnance spéciale' if prescription.type else 'Ordonnance'
            if prescription.cancelled_at:
                title += ' (annulée)'
            add('prescription', prescription.created_at, title,
                ', '.join(line.medicine.Nom or '-' for line in prescription.items.all()),
                'prescriptions:prescription_detail', prescription.pk)
    if kind in (None, 'analysis'):
        for order in patient.analyses_tests.prefetch_related('test_results__medical_test', 'documents'):
            title = f"{order.title} ({order.status_label.lower()})"
            add('analysis', order.created_at, title, ', '.join(
                f"{result.medical_test.name_fr} : {result.display or 'en attente'}"
                f"{f' ({result.get_flag_display().lower()})' if result.flag not in ('', 'normal') else ''}"
                for result in order.test_results.all()), 'analyses:analyses_test_detail', order.pk)
    if kind in (None, 'document'):
        for letter in patient.orientation_letters.all():
            add('document', letter.created_at, "Lettre d'orientation", letter.recipient,
                'orientations:orientation_letter_detail', letter.pk)
        for certificate in patient.medical_certificates.all():
            add('document', certificate.created_at, f"Certificat : {certificate.label}{' (annulé)' if certificate.cancelled_at else ''}", f"n° {certificate.number}",
                'orientations:medical_certificate_detail', certificate.pk)
        for record in ConsultationFile.objects.filter(consultation__patient=patient):
            add('document', record.uploaded_at, 'Fichier', record.description or record.file.name.split('/')[-1],
                url=record.file.url)
        for ecg in ECG.objects.filter(consultation__patient=patient).select_related('consultation__patient'):
            add('document', ecg.created_at, 'ECG', ' · '.join(filter(None, (ecg.summary, ecg.notes))), url=ecg.ecg_pdf.url if ecg.ecg_pdf else None)
    if kind in (None, 'appointment'):
        for appointment in patient.appointments.all():
            add('appointment', _aware(appointment.date, appointment.start_time),
                f"Rendez-vous ({appointment.get_status_display().lower()})", appointment.notes or '',
                'appointments:appointment_detail', appointment.pk)
    if kind in (None, 'vaccine'):
        for vaccination in patient.vaccination_list.all():
            add('vaccine', _aware(vaccination.given_on), f"Vaccin : {vaccination.vaccine}", vaccination.dose)
    if kind in (None, 'risk'):
        for item in patient.risk_assessments.all():
            add('risk', item.created_at, str(item), item.level)
    return sorted(events, key=lambda event: event['at'], reverse=True)


def due_vaccinations(patient=None):
    """Rappels en retard ou proches. Un rappel est fait dès que le même vaccin est noté à une date plus récente."""
    newer = Vaccination.objects.filter(
        patient=OuterRef('patient'), vaccine__iexact=OuterRef('vaccine'), given_on__gt=OuterRef('given_on'))
    due = Vaccination.objects.filter(
        next_due_on__lte=timezone.localdate() + timedelta(days=VACCINE_WARNING_DAYS),
        patient__archived_at__isnull=True,
    ).filter(~Exists(newer)).select_related('patient').order_by('next_due_on', 'pk')
    return due.filter(patient=patient) if patient is not None else due


COMPARED_FIELDS = [
    ('blood_pressure', 'Tension'), ('heart_rate', 'Fréquence cardiaque'), ('temperature', 'Température'),
    ('weight', 'Poids'), ('waist', 'Tour de taille'), ('spo2', 'SpO2'), ('respiratory_rate', 'Fréquence respiratoire'),
    ('glycemia', 'Glycémie'), ('pain', 'Douleur'), ('chief_complaint', 'Motif'),
    ('physical_examination', 'Examen physique'), ('clinical_notes', 'Notes cliniques'), ('diagnosis', 'Diagnostic'),
]


def compare_visits(first, second):
    """[(rubrique, valeur 1, valeur 2, différent), …], sans les rubriques vides des deux côtés."""
    def text(value):
        return '' if value is None else str(value).strip()

    rows = [(label, text(getattr(first, name)), text(getattr(second, name))) for name, label in COMPARED_FIELDS]

    def treatment(visit):
        return '\n'.join(
            f"{line.medicine.Nom} : {line.posology}"
            for prescription in visit.prescriptions.filter(cancelled_at__isnull=True).order_by('created_at')
            for line in prescription.items.select_related('medicine'))

    def codes(visit):
        return '\n'.join(str(diagnosis) for diagnosis in visit.coded_diagnoses.all())

    rows.append(('Codes CIM-10', codes(first), codes(second)))
    rows.append(('Ordonnances', treatment(first), treatment(second)))
    return [(label, a, b, a != b) for label, a, b in rows if a or b]


def visit_matches(visit, words):
    """La visite contient-elle tous ces mots ? Accents et majuscules ne comptent pas."""
    parts = [visit.chief_complaint, visit.diagnosis]
    parts += [str(diagnosis) for diagnosis in visit.coded_diagnoses.all()]
    for prescription in visit.prescriptions.all():
        for line in prescription.items.all():
            parts += [line.medicine.Nom, line.medicine.Dci]
    text = normalize(' '.join(filter(None, parts)))
    return all(word in text for word in words)

"""Fin de traitement, renouvellement, comparaison et modèles d'ordonnances."""
import calendar
from datetime import timedelta

from django.db import transaction
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone

from medical_records.allergies import find_conflicts
from medical_records.models import Patient

from .models import Prescription, PrescriptionItem, PrescriptionLine, PrescriptionTemplate, PrescriptionTemplateItem

WARNING_DAYS = 15   # alerte avant la fin d'un traitement au long cours
FORGOTTEN_DAYS = 90  # au-delà, le traitement n'est plus signalé sur l'accueil


def add_months(day, months):
    """31 janvier + 1 mois → 28 ou 29 février."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def line_end(line, start):
    """Date de fin d'une ligne, ou None si sa durée n'est pas un temps (« boîte »)."""
    return {
        '3mois': add_months(start, 3),
        '1mois': add_months(start, 1),
        '21jours': start + timedelta(days=21),
        '15jours': start + timedelta(days=15),
        '7jours': start + timedelta(days=7),
    }.get(line.quantity)


def first_end(lines, start):
    """Le premier médicament qui se termine : c'est lui qui impose de revoir le patient."""
    return min((end for end in (line_end(line, start) for line in lines) if end), default=None)


def prescription_day(prescription):
    return timezone.localtime(prescription.created_at).date()


def set_treatment_end(prescription, chosen=None):
    """Fin choisie par le médecin, sinon calculée. Ne concerne que le traitement au long cours."""
    prescription.treatment_until = None
    if prescription.type:
        prescription.treatment_until = chosen or first_end(prescription.items.all(), prescription_day(prescription))
    prescription.save(update_fields=['treatment_until', 'updated_at'])


def last_special_prescription(patient, before=None):
    prescriptions = Prescription.objects.filter(patient=patient, type=True, cancelled_at__isnull=True)
    if before is not None:
        prescriptions = prescriptions.filter(
            Q(created_at__lt=before.created_at) | Q(created_at=before.created_at, pk__lt=before.pk))
    return prescriptions.order_by('-created_at', '-pk').first()


def current_treatment(patient):
    """[{'line', 'prescription', 'ends_on'}, …] : long cours, puis ordonnances simples pas encore finies."""
    today = timezone.localdate()
    special = last_special_prescription(patient)
    prescriptions = [special] if special else []
    prescriptions += patient.prescriptions.filter(
        type=False, cancelled_at__isnull=True, created_at__date__gte=add_months(today, -3),
    ).order_by('-created_at')
    treatment, seen = [], set()
    for prescription in prescriptions:
        for line in prescription.items.select_related('medicine'):
            ends_on = line_end(line, prescription_day(prescription))
            # Une ligne sans durée connue n'est gardée que pour le traitement au long cours.
            if line.medicine_id in seen or (not prescription.type and (ends_on is None or ends_on < today)):
                continue
            seen.add(line.medicine_id)
            treatment.append({'line': line, 'prescription': prescription, 'ends_on': ends_on})
    return treatment


def treatment_alert(patient):
    """Le traitement au long cours s'il se termine bientôt ou s'il est terminé, sinon None."""
    special = last_special_prescription(patient)
    limit = timezone.localdate() + timedelta(days=WARNING_DAYS)
    return special if special and special.treatment_until and special.treatment_until <= limit else None


def ending_treatments():
    """Pour l'accueil : traitements au long cours à renouveler, un par patient."""
    today = timezone.localdate()
    latest = Prescription.objects.filter(
        patient=OuterRef('pk'), type=True, cancelled_at__isnull=True).order_by('-created_at', '-pk')
    return Patient.objects.filter(archived_at__isnull=True).annotate(
        treatment_until=Subquery(latest.values('treatment_until')[:1]),
    ).filter(
        treatment_until__gte=today - timedelta(days=FORGOTTEN_DAYS),
        treatment_until__lte=today + timedelta(days=WARNING_DAYS),
    ).order_by('treatment_until', 'pk')


def _comparable(line):
    return tuple(getattr(line, name) or None for name in PrescriptionLine.COPIED_FIELDS if name != 'medicine')


def compare_prescriptions(previous, current):
    """[(état, ligne actuelle, ligne précédente), …] ; état : added, changed, same ou removed."""
    before = {line.medicine_id: line for line in previous.items.select_related('medicine')} if previous else {}
    changes = []
    for line in current.items.select_related('medicine'):
        old = before.pop(line.medicine_id, None)
        state = 'added' if old is None else 'same' if _comparable(old) == _comparable(line) else 'changed'
        changes.append((state, line, old))
    return changes + [('removed', None, line) for line in before.values()]


def line_initial(line):
    """Valeurs de départ d'une ligne de formulaire, sans l'identifiant de la ligne copiée."""
    return {**line.copied_values(), 'medicine': line.medicine_id, 'medicine_search': line.medicine.Nom}


class PrescriptionConflict(Exception):
    """Allergie, interaction ou contre-indication à confirmer dans le formulaire."""


@transaction.atomic
def renew_prescription(prescription, consultation, doctor):
    """Nouvelle ordonnance identique. Lève PrescriptionConflict si une alerte doit être confirmée."""
    from .safety import find_alerts  # safety utilise current_treatment, plus haut
    lines = list(prescription.items.select_related('medicine'))
    medicines = [line.medicine for line in lines]
    if find_conflicts(consultation.patient, medicines) or any(
            alert['blocking'] for alert in find_alerts(consultation.patient, medicines, prescription.type)):
        raise PrescriptionConflict
    renewed = Prescription.objects.create(
        doctor=doctor, patient=consultation.patient, consultation=consultation, type=prescription.type)
    PrescriptionItem.objects.bulk_create(
        PrescriptionItem(prescription=renewed, **line.copied_values()) for line in lines)
    set_treatment_end(renewed)
    return renewed


@transaction.atomic
def template_from_prescription(prescription, name, condition, user):
    template = PrescriptionTemplate.objects.create(
        name=name, condition=condition, is_special=prescription.type, created_by=user)
    PrescriptionTemplateItem.objects.bulk_create(
        PrescriptionTemplateItem(template=template, **line.copied_values())
        for line in prescription.items.select_related('medicine'))
    return template


def templates_for(user):
    """Modèles, les favoris de ce médecin en premier."""
    favorites = set(user.favorite_prescription_templates.values_list('pk', flat=True))
    templates = list(PrescriptionTemplate.objects.select_related('created_by').prefetch_related('items__medicine'))
    for template in templates:
        template.is_favorite = template.pk in favorites
    return sorted(templates, key=lambda template: not template.is_favorite)

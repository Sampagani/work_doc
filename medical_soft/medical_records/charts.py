"""Données des courbes du patient."""
from django.core.exceptions import ValidationError
from django.utils import timezone

from .vitals import parse_blood_pressure, parse_number

CHARTED = ('temperature', 'heart_rate', 'weight', 'spo2', 'glycemia', 'respiratory_rate', 'waist', 'pain')


def vitals_series(patient):
    """Une visite compte dès qu'elle a une constante ; une valeur absente laisse un trou dans la courbe."""
    data = {name: [] for name in ('labels', 'blood_pressure', *CHARTED)}
    for visit in patient.patient_consultations.order_by('started_at'):
        if not visit.blood_pressure and all(getattr(visit, name) in (None, '') for name in CHARTED):
            continue
        data['labels'].append(timezone.localtime(visit.started_at).strftime('%d/%m/%y'))
        try:
            systolic, diastolic = map(int, parse_blood_pressure(visit.blood_pressure or ''))
        except ValidationError:
            systolic = diastolic = None
        data['blood_pressure'].append({'systolic': systolic, 'diastolic': diastolic})
        for name in CHARTED:
            try:
                data[name].append(float(parse_number(getattr(visit, name))))
            except ValidationError:
                data[name].append(None)
    return data

"""Valeurs du dossier reprises dans les calculs, avec leur origine toujours affichée."""
from django.core.exceptions import ValidationError
from django.utils import timezone

from analyses.services import age_on, kidney_function, latest_value
from medical_records.vitals import parse_blood_pressure

from .models import RiskAssessment

# Débuts de codes CIM-10 des maladies suivies.
PROBLEM_CODES = {
    'heart_failure': ('I50', 'I11.0'),
    'hypertension': ('I10', 'I11', 'I12', 'I13', 'I15'),
    'diabetes': ('E10', 'E11', 'E12', 'E13', 'E14'),
    'stroke': ('I63', 'I64', 'G45', 'I74'),
    'vascular': ('I21', 'I22', 'I25.2', 'I70', 'I73.9'),
}
# Maladies cardiovasculaires établies : SCORE2 ne s'applique plus.
ESTABLISHED = ('I20', 'I21', 'I22', 'I24', 'I25', 'I63', 'I64', 'G45', 'I70', 'I73.9', 'I74')


def _problems(patient, prefixes, include_resolved=False):
    problems = patient.problems.all() if include_resolved else patient.problems.exclude(status='resolved')
    return [problem for problem in problems if problem.code.startswith(tuple(prefixes))]


def last_systolic(patient):
    for visit in patient.patient_consultations.exclude(blood_pressure=None).exclude(
            blood_pressure='').order_by('-started_at')[:20]:
        try:
            return int(parse_blood_pressure(visit.blood_pressure)[0]), timezone.localtime(visit.started_at).date()
        except ValidationError:
            continue
    return None


def _note(label, day):
    return f"{label}, du {day:%d/%m/%Y}"


def prefill(kind, patient, user):
    """(valeurs de départ, d'où elles viennent, mises en garde)."""
    initial, notes, warnings = {}, [], []
    age = age_on(patient, timezone.localdate())
    if age is not None:
        initial['age'] = age
    if patient.gender in ('male', 'female'):
        initial['sex'] = patient.gender
    pressure = last_systolic(patient)

    if kind in ('score2', 'score2_diabetes'):
        if patient.smoking:
            initial['smoker'] = patient.smoking == 'current'
            notes.append(f"Tabac : {patient.get_smoking_display().lower()}")
        else:
            warnings.append("Tabac non renseigné dans le profil : cochez « Fumeur » si c'est le cas.")
        if pressure:
            initial['sbp'] = pressure[0]
            notes.append(_note(f"Tension systolique {pressure[0]} mmHg", pressure[1]))
        for name, places in (('total_cholesterol', 2), ('hdl', 2), *((('hba1c', 0),) if kind == 'score2_diabetes' else ())):
            found = latest_value(patient, name)
            if found:
                initial[name] = round(found['value'], places or None)
                notes.append(_note(f"{found['name']} {found['text']}", found['day']))
        last = RiskAssessment.objects.filter(author=user, kind__in=('score2', 'score2_diabetes')).first()
        if last:
            initial['region'] = last.inputs.get('region', '')
        if _problems(patient, ESTABLISHED, include_resolved=True):
            warnings.append("Une maladie cardiovasculaire est notée dans le dossier : le risque est déjà très élevé, "
                            "ce score n'est pas prévu pour ce patient.")
        kidney = kidney_function(patient)
        if kind == 'score2_diabetes':
            if kidney:
                initial['egfr'] = min(kidney['value'], 120)
                notes.append(_note(f"DFG {kidney['value']}, {kidney['source']}", kidney['day']))
            diabetes = [p for p in _problems(patient, PROBLEM_CODES['diabetes']) if p.started_on]
            if diabetes:
                started = min(problem.started_on for problem in diabetes)
                initial['diabetes_age'] = max(age_on(patient, started) or 0, 0)
                notes.append(f"Diabète depuis {started:%Y}")
            if _problems(patient, ('E10',)):
                warnings.append("Diabète de type 1 noté dans le dossier : SCORE2-Diabetes concerne le type 2.")
        elif _problems(patient, PROBLEM_CODES['diabetes']):
            warnings.append("Un diabète est noté dans le dossier : utilisez SCORE2-Diabetes.")
        if kidney and kidney['value'] < 45:
            warnings.append(f"DFG à {kidney['value']} : l'insuffisance rénale augmente le risque, "
                            "le score peut le sous-estimer.")

    if kind == 'cha2ds2_vasc':
        for name, prefixes in PROBLEM_CODES.items():
            # Un AVC ou un infarctus ancien compte toujours, même noté « guéri ».
            found = _problems(patient, prefixes, include_resolved=name in ('stroke', 'vascular'))
            if found:
                initial[name] = True
                notes.append(str(found[0]))
        warnings.append("Score prévu pour la fibrillation atriale non valvulaire. "
                        "Seules les maladies suivies avec un code CIM-10 sont cochées seules : vérifiez chaque case.")
    if kind == 'has_bled':
        if age is not None:
            initial['elderly'] = age > 65
        if pressure and pressure[0] > 160:
            initial['uncontrolled_bp'] = True
            notes.append(_note(f"Tension systolique {pressure[0]} mmHg", pressure[1]))
        creatinine = latest_value(patient, 'creatinine')
        if creatinine and creatinine['value'] * 88.42 > 200:
            initial['kidney'] = True
            notes.append(_note(f"Créatinine {creatinine['text']}", creatinine['day']))
        stroke = _problems(patient, ('I60', 'I61', 'I62', 'I63', 'I64'), include_resolved=True)
        if stroke:
            initial['stroke'] = True
            notes.append(str(stroke[0]))
        warnings.append("Le dossier ne permet pas de tout cocher seul : vérifiez chaque case.")
    if kind == 'egfr':
        creatinine = latest_value(patient, 'creatinine')
        if creatinine:
            initial.update(creatinine=round(creatinine['value'] * 10, 2), unit='mg/L')
            notes.append(_note(f"Créatinine {creatinine['text']}", creatinine['day']))
    return initial, notes, warnings

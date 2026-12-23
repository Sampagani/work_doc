"""Lecture d'un résultat, signalement, statut d'une demande et valeurs utiles aux calculs."""
import re
from decimal import Decimal

from django.db import transaction
from django.db.models import Case, IntegerField, Q, Value, When
from django.utils import timezone

from .models import AnalysesTest, LabDocument, MedicalTestResult

NUMBER = re.compile(r'([+-]?(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d+)?)\s*(.*)', re.S)


def normalize_unit(unit):
    """« mL/min/1,73 m² » → « ml/min/1.73m2 »"""
    unit = (unit or '').lower().replace('μ', 'µ').replace('²', '2').replace('³', '3').replace(',', '.')
    return re.sub(r'\s', '', unit).replace('umol', 'µmol')


def read_number(text, unit):
    """(valeur ou None, unité étrangère ou ''). Un texte (« négatif », « < 0,5 ») n'a pas de valeur."""
    match = NUMBER.fullmatch((text or '').strip())
    if not match:
        return None, ''
    written = match[2].strip()
    if written and normalize_unit(written) != normalize_unit(unit):
        return None, written
    value = Decimal(re.sub(r'\s', '', match[1]).replace(',', '.'))
    # La base garde 10 chiffres avant la virgule et 4 après.
    return (value, '') if abs(value) < 10 ** 10 else (None, '')


def age_on(patient, day):
    born = patient.date_of_birth
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day)) if born else None


def range_for(test, patient, day=None):
    """Bornes de ce patient : celles de son sexe d'abord, puis la tranche d'âge la plus étroite."""
    age = age_on(patient, day or timezone.localdate())
    matching = []
    for limits in test.ranges.all():
        if limits.sex and limits.sex != patient.gender:
            continue
        if limits.age_min is not None and (age is None or age < limits.age_min):
            continue
        if limits.age_max is not None and (age is None or age > limits.age_max):
            continue
        width = (limits.age_max if limits.age_max is not None else 200) - (limits.age_min or 0)
        matching.append((not limits.sex, width, limits.pk, limits))
    return min(matching)[3] if matching else None


def flag_for(value, limits):
    if value is None or limits is None:
        return ''
    if limits.critical_low is not None and value < limits.critical_low:
        return 'critical_low'
    if limits.critical_high is not None and value > limits.critical_high:
        return 'critical_high'
    if limits.low is not None and value < limits.low:
        return 'low'
    if limits.high is not None and value > limits.high:
        return 'high'
    return 'normal' if limits.low is not None or limits.high is not None else ''


def evaluate(result, patient):
    """Remplit valeur, unité, bornes et signalement d'après le texte. Renvoie un avertissement ou ''."""
    test = result.medical_test
    value, foreign_unit = read_number(result.test_result, test.unit)
    limits = range_for(test, patient)
    result.value = value
    result.unit = test.unit if value is not None else ''
    result.low = limits.low if limits and value is not None else None
    result.high = limits.high if limits and value is not None else None
    result.flag = flag_for(value, limits)
    if foreign_unit and test.unit:
        return (f"{test.name_fr} : « {result.test_result} » est gardé, mais sans signalement ni courbe. "
                f"Le catalogue attend l'unité {test.unit}.")
    return ''


@transaction.atomic
def save_results(order, texts, user=None, files=(), read=False):
    """Enregistre les résultats envoyés ({id: texte}) et les documents. Renvoie les avertissements.

    Un résultat nouveau ou modifié remet la demande « à lire », même si elle avait déjà été lue.
    """
    warnings, changed = [], False
    for result in order.test_results.select_related('medical_test').prefetch_related('medical_test__ranges'):
        if result.pk not in texts:
            continue
        text = (texts[result.pk] or '').strip()
        if text == (result.test_result or '').strip():
            continue
        result.test_result = text or None
        warning = evaluate(result, order.patient)
        if warning:
            warnings.append(warning)
        result.save()
        changed = True
    for file in files:
        LabDocument.objects.create(analyses_test=order, file=file, uploaded_by=user)
        changed = True
    if changed:
        refresh_reception(order)
    if read and order.received_at:
        mark_read(order, user)
    return warnings


def refresh_reception(order):
    """À appeler après tout changement : la demande est reçue s'il reste un résultat ou un document."""
    has_content = order.test_results.filter(test_result__gt='').exists() or LabDocument.objects.filter(analyses_test=order).exists()
    order.received_at = timezone.now() if has_content else None
    order.read_at = order.read_by = None
    order.save()


def mark_read(order, user):
    order.read_at, order.read_by = timezone.now(), user
    order.save()


def unread_orders():
    """Résultats que personne n'a marqués comme lus : les critiques d'abord, puis les plus anciens."""
    critical = MedicalTestResult.objects.filter(flag__startswith='critical').values('analyses_test_id')
    return AnalysesTest.objects.filter(
        received_at__isnull=False, read_at__isnull=True, patient__archived_at__isnull=True,
    ).annotate(rank=Case(
        When(pk__in=critical, then=Value(0)), When(Q(urgent=True), then=Value(1)),
        default=Value(2), output_field=IntegerField()),
    ).select_related('patient').prefetch_related('test_results', 'documents').order_by('rank', 'received_at')


# Conversion vers l'unité des formules. Une unité absente d'ici n'est jamais utilisée dans un calcul.
CONVERSIONS = {
    'creatinine': {'mg/dl': lambda v: v, 'mg/l': lambda v: v / 10, 'µmol/l': lambda v: v / 88.42},  # mg/dL
    'egfr': {'ml/min/1.73m2': lambda v: v},
    'total_cholesterol': {'mmol/l': lambda v: v, 'g/l': lambda v: v * 2.586, 'mg/dl': lambda v: v * 0.02586},
    'hdl': {'mmol/l': lambda v: v, 'g/l': lambda v: v * 2.586, 'mg/dl': lambda v: v * 0.02586},
    'hba1c': {'mmol/mol': lambda v: v, '%': lambda v: 10.929 * (v - 2.15)},  # NGSP → IFCC
}


def result_day(result):
    order = result.analyses_test
    return timezone.localtime(order.received_at or order.created_at).date()


def latest_value(patient, role):
    """{'value', 'day', 'text'} : dernier résultat utilisable, dans l'unité des formules, ou None."""
    results = MedicalTestResult.objects.filter(
        analyses_test__patient=patient, medical_test__role=role, value__isnull=False,
    ).select_related('medical_test', 'analyses_test')
    usable = [result for result in results if normalize_unit(result.unit) in CONVERSIONS[role]]
    if not usable:
        return None
    latest = max(usable, key=lambda result: (result.analyses_test.received_at or result.analyses_test.created_at, result.pk))
    return {'value': CONVERSIONS[role][normalize_unit(latest.unit)](float(latest.value)),
            'day': result_day(latest), 'text': latest.display, 'name': latest.medical_test.name_fr}


def ckd_epi_2021(creatinine_mg_dl, age, sex):
    """DFG estimé (mL/min/1,73 m²), équation CKD-EPI 2021 sans origine ethnique, adulte seulement."""
    kappa, alpha = (0.7, -0.241) if sex == 'female' else (0.9, -0.302)
    ratio = creatinine_mg_dl / kappa
    result = 142 * min(ratio, 1) ** alpha * max(ratio, 1) ** -1.2 * 0.9938 ** age
    return result * 1.012 if sex == 'female' else result


def egfr_stage(value):
    for limit, stage in ((90, 'G1'), (60, 'G2'), (45, 'G3a'), (30, 'G3b'), (15, 'G4')):
        if value >= limit:
            return stage
    return 'G5'


def kidney_function(patient):
    """Dernier DFG connu : rendu par le laboratoire, ou calculé d'après la créatinine. None s'il est inconnu."""
    found = []
    direct = latest_value(patient, 'egfr')
    if direct:
        found.append((direct['day'], 1, direct['value'], 'rendu par le laboratoire'))
    creatinine = latest_value(patient, 'creatinine')
    if creatinine and creatinine['value'] > 0 and patient.gender in ('male', 'female'):
        age = age_on(patient, creatinine['day'])
        if age is not None and age >= 18:
            found.append((creatinine['day'], 0, ckd_epi_2021(creatinine['value'], age, patient.gender),
                          f"CKD-EPI 2021, créatinine {creatinine['text']}"))
    saved = patient.risk_assessments.filter(kind='egfr').first()
    if saved:
        found.append((timezone.localtime(saved.created_at).date(), -1, float(saved.result), 'calculé dans la page DFG'))
    if not found:
        return None
    day, _, value, source = max(found)
    value = round(value)
    return {'value': value, 'stage': egfr_stage(value), 'day': day, 'source': source, 'reduced': value < 60,
            'old': (timezone.localdate() - day).days > 365}


def result_series(patient):
    """Courbes des analyses : une par analyse et par unité, pour ne jamais mélanger deux unités."""
    series = {}
    results = MedicalTestResult.objects.filter(
        analyses_test__patient=patient, value__isnull=False,
    ).select_related('medical_test', 'analyses_test')
    for result in sorted(results, key=lambda r: (r.analyses_test.received_at or r.analyses_test.created_at, r.pk)):
        line = series.setdefault((result.medical_test.name_fr, result.unit), {
            'name': result.medical_test.name_fr, 'unit': result.unit or 'unité non précisée',
            'labels': [], 'values': [], 'low': None, 'high': None})
        line['labels'].append(f"{result_day(result):%d/%m/%y}")
        line['values'].append(float(result.value))
        line['low'] = float(result.low) if result.low is not None else None
        line['high'] = float(result.high) if result.high is not None else None
    return [series[key] for key in sorted(series)]

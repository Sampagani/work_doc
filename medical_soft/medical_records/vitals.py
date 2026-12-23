"""Constantes : refus des valeurs impossibles et signalement des valeurs anormales."""
import re
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError

ADULT_AGE = 18


def thresholds():
    from .models import VitalThreshold
    return {threshold.vital: threshold for threshold in VitalThreshold.objects.all()}


def parse_number(text, unit=''):
    """« 37,5 °C » → Decimal('37.5')"""
    text = str(text).strip().lower().replace(',', '.')
    if unit:
        text = re.sub(rf'\s*{unit}$', '', text)
    if not re.fullmatch(r'\d+(\.\d+)?', text):
        raise ValidationError("Écrivez un nombre.")
    return Decimal(text)


def parse_blood_pressure(text):
    """« 120/80 » → (120, 80)"""
    match = re.fullmatch(r'(\d+)\s*/\s*(\d+)(\s*mmhg)?', str(text).strip().lower())
    if not match:
        raise ValidationError("Écrivez la tension en mmHg, par exemple 120/80.")
    return Decimal(match[1]), Decimal(match[2])


def check_possible(vital, value, limits=None):
    threshold = (limits or thresholds()).get(vital)
    if threshold and not threshold.minimum <= value <= threshold.maximum:
        raise ValidationError(
            f"{threshold.get_vital_display()} : {value:f} est impossible "
            f"(attendu entre {threshold.minimum.normalize():f} et {threshold.maximum.normalize():f}).")


def _flag(threshold, value):
    if threshold is None:
        return None
    if threshold.low is not None and value < threshold.low:
        return 'low'
    if threshold.high is not None and value >= threshold.high:
        return 'high'
    return None


def abnormal_vitals(consultation, limits=None):
    """{'temperature': 'high', …} pour les constantes hors des seuils de l'adulte."""
    age = consultation.patient.age
    if age is None or age < ADULT_AGE:
        return {}
    limits = limits if limits is not None else thresholds()
    flags = {}
    if consultation.blood_pressure:
        try:
            systolic, diastolic = parse_blood_pressure(consultation.blood_pressure)
        except ValidationError:
            pass
        else:
            found = (_flag(limits.get('systolic'), systolic), _flag(limits.get('diastolic'), diastolic))
            flags['blood_pressure'] = 'high' if 'high' in found else 'low' if 'low' in found else None
    for vital in ('temperature', 'heart_rate', 'weight', 'spo2', 'glycemia', 'respiratory_rate', 'waist', 'pain'):
        value = getattr(consultation, vital)
        if value in (None, ''):
            continue
        try:
            flags[vital] = _flag(limits.get(vital), parse_number(value))
        except (ValidationError, InvalidOperation):
            continue
    return {vital: flag for vital, flag in flags.items() if flag}


# (champ, nom, unité), dans l'ordre de la page de consultation
VITAL_FIELDS = [
    ('blood_pressure', 'Tension', 'mmHg'), ('heart_rate', 'Pouls', '/min'), ('temperature', 'Température', '°C'),
    ('weight', 'Poids', 'kg'), ('glycemia', 'Glycémie', 'g/L'), ('spo2', 'Saturation (SpO2)', '%'),
    ('respiratory_rate', 'Fréquence respiratoire', '/min'), ('waist', 'Tour de taille', 'cm'), ('pain', 'Douleur', 'sur 10'),
]


def vitals_rows(form, earlier, flags):
    """Un champ par constante, avec la dernière valeur connue avant cette visite."""
    visits = list(earlier.values('started_at', *(name for name, _, _ in VITAL_FIELDS)))
    rows = []
    for name, label, unit in VITAL_FIELDS:
        if name not in form.fields:  # champ absent de l'envoi : le formulaire l'a retiré
            continue
        last = next((visit for visit in visits if visit[name] not in (None, '')), None)
        field = form[name]
        rows.append({
            'name': name, 'label': label, 'unit': unit, 'field': field, 'flag': flags.get(name),
            # La tension s'écrit avec « / », absent du clavier à chiffres du téléphone.
            'input': field.as_widget(attrs={'aria-describedby': f'{field.id_for_label}_hint', 'autocomplete': 'off',
                                            **({} if name == 'blood_pressure' else {'inputmode': 'decimal'})}),
            'last': last and last[name], 'last_at': last and last['started_at']})
    return rows


def body_mass_index(consultation):
    """{'value', 'category'} ou None. Les catégories sont celles de l'adulte."""
    try:
        height, weight = float(consultation.patient.height) / 100, float(parse_number(consultation.weight, 'kg'))
        value = round(weight / height ** 2, 1)
    except (TypeError, ValueError, ZeroDivisionError, ValidationError):
        return None
    age = consultation.patient.age
    category = ''
    if age is not None and age >= ADULT_AGE:
        category = ('insuffisance pondérale' if value < 18.5 else 'poids normal' if value < 25
                    else 'surpoids' if value < 30 else 'obésité')
    return {'value': value, 'category': category}

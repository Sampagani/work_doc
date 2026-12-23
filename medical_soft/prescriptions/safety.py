"""Interactions et contre-indications, d'après la base chargée au cabinet.

Sans base, rien n'est vérifié et la page le dit. Avec une base, une absence d'alerte ne veut pas dire
absence de risque : seuls les médicaments qui ont une DCI connue de la base sont comparés.
"""
import re

from django.db import transaction

from medical_records.allergies import normalize
from medical_records.tables import TableError, read_table

from .models import SafetyRule
from .services import current_treatment

BLOCKING = {'contraindicated', 'avoid'}
RANK = {level: rank for rank, (level, _) in enumerate(SafetyRule.LEVEL_CHOICES)}
KINDS = {'interaction': 'interaction', 'contre indication': 'contraindication'}
LEVELS = {'contre indique': 'contraindicated', 'contre indication': 'contraindicated',
          'deconseille': 'avoid', 'association deconseillee': 'avoid',
          'precaution': 'caution', 'precaution d emploi': 'caution', 'a prendre en compte': 'caution'}
COLUMNS = {'type': ('type',), 'dci': ('dci',), 'other': ('autre', 'autre dci ou code cim 10', 'autre dci ou code'),
           'level': ('niveau',), 'message': ('message',)}


def base_status():
    """La base chargée, ou None."""
    first = SafetyRule.objects.first()
    return {'source': first.source, 'imported_at': first.imported_at, 'count': SafetyRule.objects.count()} if first else None


def _contains(text, words):
    return bool(words) and f' {words} ' in f' {text} '


def find_alerts(patient, medicines, replaces_long_treatment=False):
    """[{'key', 'level', 'label', 'text', 'message', 'blocking'}, …], les plus graves d'abord.

    Les nouveaux médicaments sont comparés entre eux, au traitement en cours et aux maladies suivies.
    Une ordonnance spéciale remplace la précédente : ses anciens médicaments ne comptent plus.
    """
    rules = list(SafetyRule.objects.all())
    if not rules:
        return []
    new = {medicine.pk: medicine for medicine in medicines}
    others = {entry['line'].medicine_id: entry['line'].medicine for entry in current_treatment(patient)
              if not (replaces_long_treatment and entry['prescription'].type)}
    everything = {pk: (medicine, normalize(medicine.Dci)) for pk, medicine in {**others, **new}.items()}
    problems = [problem for problem in patient.problems.exclude(status='resolved') if problem.code]
    alerts = {}

    def add(rule, first, second_key, second_name):
        key = f"{first.pk}:{second_key}:{rule.level}"
        alerts.setdefault(key, {
            'key': key, 'level': rule.level, 'label': rule.get_level_display(), 'message': rule.message,
            'text': f"{first.Nom} et {second_name}", 'blocking': rule.level in BLOCKING})

    for rule in rules:
        dci, other = normalize(rule.dci), normalize(rule.other)
        first = [medicine for medicine, text in everything.values() if _contains(text, dci)]
        if not first:
            continue
        if rule.kind == 'contraindication':
            for medicine in first:
                for problem in problems:
                    if medicine.pk in new and problem.code.upper().startswith(rule.other.strip().upper()):
                        add(rule, medicine, problem.code, str(problem))
            continue
        second = [medicine for medicine, text in everything.values() if _contains(text, other)]
        for one in first:
            for two in second:
                if one.pk != two.pk and (one.pk in new or two.pk in new):
                    low, high = sorted((one, two), key=lambda medicine: medicine.pk)
                    add(rule, low, high.pk, high.Nom)
    return sorted(alerts.values(), key=lambda alert: RANK[alert['level']])


def without_dci(medicines):
    return [medicine for medicine in medicines if not normalize(medicine.Dci)]


@transaction.atomic
def import_rules(content, source):
    """Remplace la base chargée. Lève TableError, sans rien changer, à la première ligne illisible."""
    rules = []
    for number, row in read_table(content, COLUMNS, required=('type', 'dci', 'other', 'level', 'message')):
        kind, level = KINDS.get(normalize(row['type'])), LEVELS.get(normalize(row['level']))
        if not kind or not level:
            raise TableError(f"Ligne {number} : type ou niveau inconnu ({row['type']}, {row['level']}).")
        if not normalize(row['dci']) or not normalize(row['other']) or not row['message']:
            raise TableError(f"Ligne {number} : DCI, second élément ou message vide.")
        if kind == 'contraindication' and not re.fullmatch(r'[A-Z]\d{2}(\.?[0-9A-Z]{1,6})?', row['other'].upper()):
            raise TableError(f"Ligne {number} : « {row['other']} » n'est pas un code CIM-10.")
        if kind == 'contraindication' and len(row['other']) > 3 and '.' not in row['other']:
            row['other'] = f"{row['other'][:3]}.{row['other'][3:]}"
        rules.append(SafetyRule(kind=kind, dci=row['dci'][:255], other=row['other'][:255], level=level,
                                message=row['message'], source=source))
    if not rules:
        raise TableError("Le fichier ne contient aucune règle.")
    SafetyRule.objects.all().delete()
    SafetyRule.objects.bulk_create(rules, batch_size=500)
    return len(rules)

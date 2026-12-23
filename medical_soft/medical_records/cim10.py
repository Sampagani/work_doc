"""Lecture d'un fichier CIM-10 « code;libelle » et mise à jour du catalogue."""
import csv
import re
from pathlib import Path

from .allergies import normalize

COMMON_CODES = Path(__file__).parent / 'data' / 'cim10_courants.csv'
CODE_PATTERN = re.compile(r'[A-Z]\d{2}(\.[0-9A-Z+]{1,6})?')


def read_codes(path):
    """[(code, libellé), …]. Lève ValueError à la première ligne illisible."""
    rows = []
    with open(path, encoding='utf-8-sig', newline='') as source:
        for number, row in enumerate(csv.reader(source, delimiter=';'), start=1):
            if not row or not ''.join(row).strip() or (number == 1 and row[0].strip().lower() == 'code'):
                continue
            code = row[0].strip().upper()
            if len(code) > 3 and '.' not in code:
                code = f'{code[:3]}.{code[3:]}'
            label = row[1].strip() if len(row) > 1 else ''
            if not CODE_PATTERN.fullmatch(code) or not label:
                raise ValueError(f"Ligne {number} illisible : {';'.join(row)[:80]}")
            rows.append((code, label[:255]))
    return rows


def update_catalogue(model, rows):
    """Ajoute ou met à jour les codes. N'en retire aucun."""
    codes = [model(code=code, label=label, search_text=normalize(label)[:255]) for code, label in dict(rows).items()]
    model.objects.bulk_create(
        codes, batch_size=200, update_conflicts=True, unique_fields=['code'], update_fields=['label', 'search_text'])
    return len(codes)

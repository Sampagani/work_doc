"""Mise à jour du catalogue des médicaments depuis la nomenclature officielle, enregistrée en CSV.

Un médicament est reconnu par son numéro d'enregistrement, sinon par son nom, son dosage, sa forme et son
conditionnement. Une case vide du fichier n'efface rien, et aucun médicament n'est jamais supprimé.
"""
from collections import defaultdict

from django.db import transaction
from django.utils import timezone

from .allergies import normalize
from .models import Medicine
from .tables import TableError, read_table

COLUMNS = {
    'Nom': ('nom', 'nom de marque', 'nom commercial', 'marque', 'denomination'),
    'Dci': ('dci', 'denomination commune internationale'),
    'registration_number': ('n enregistrement', 'n d enregistrement', 'no enregistrement', 'no d enregistrement',
                            'nenregistrement', 'numero d enregistrement', 'numero enregistrement', 'enregistrement'),
    'Dosage': ('dosage',),
    'Fome_galenique': ('forme', 'forme galenique', 'fome galenique', 'forme pharmaceutique'),
    'Conditionnement': ('conditionnement', 'cond', 'presentation'),
    'Laboratoire': ('laboratoire', 'laboratoires detenteur de la decision d enregistrement',
                    'laboratoire detenteur de la decision d enregistrement', 'detenteur', 'fabricant'),
    'Classe_therapeutique': ('classe therapeutique',),
    'Classe_pharmacologique': ('classe pharmacologique',),
    'Prix': ('prix', 'prix da', 'ppa', 'prix public', 'prix public algerie'),
    'Type': ('type',),
    'Princeps': ('princeps',),
    'Remboursable': ('remboursable', 'remboursement'),
}
FIELDS = list(COLUMNS)
MODES = [
    ('update', "Ajouter et mettre à jour"),
    ('complete', "Liste officielle complète : ce qui n'y est plus est retiré du marché"),
    ('withdrawn', "Liste des médicaments retirés du marché"),
]


def _key(values):
    return tuple(normalize(values.get(name)) for name in ('Nom', 'Dosage', 'Fome_galenique', 'Conditionnement'))


def import_medicines(content, mode='update', dry_run=False):
    """{'added', 'updated', 'unchanged', 'withdrawn', 'restored', 'missing', 'unknown'} : nombres de médicaments.

    En mode « complete », seuls les médicaments qui ont un numéro d'enregistrement peuvent être retirés :
    ceux que le cabinet a ajoutés à la main sont comptés dans « missing », sans être touchés.
    """
    required = ('Nom',) if mode == 'withdrawn' else ('Nom', 'Dci')
    rows = [(number, row) for number, row in read_table(content, COLUMNS, required) if row['Nom']]
    if not rows:
        raise TableError("Le fichier ne contient aucun médicament.")
    if mode == 'complete' and 'registration_number' not in rows[0][1]:
        raise TableError("Une liste complète doit avoir la colonne du numéro d'enregistrement.")

    today = timezone.localdate()
    medicines = list(Medicine.objects.order_by('pk'))
    by_number = {normalize(m.registration_number): m for m in medicines if normalize(m.registration_number)}
    by_key = defaultdict(list)
    for medicine in medicines:
        by_key[_key({name: getattr(medicine, name) for name in FIELDS})].append(medicine)

    count = dict.fromkeys(('added', 'updated', 'unchanged', 'withdrawn', 'restored', 'missing', 'unknown'), 0)
    seen, seen_numbers, new, changed = set(), set(), [], {}
    for number, row in rows:
        row = {name: value[:100 if name == 'registration_number' else 255] for name, value in row.items() if value}
        official = normalize(row.get('registration_number'))
        medicine = by_number.get(official) if official else None
        if medicine is None:
            # Un homonyme qui a déjà un autre numéro est un autre produit.
            medicine = next((m for m in by_key.get(_key(row), []) if m.pk not in seen
                             and (not official or not normalize(m.registration_number))), None)
        if mode == 'withdrawn':
            if medicine is None:
                count['unknown'] += 1
            elif medicine.withdrawn_at is None:
                medicine.withdrawn_at = today
                changed[medicine.pk] = medicine
                count['withdrawn'] += 1
            else:
                count['unchanged'] += 1
            continue
        if medicine is None:
            identity = official or _key(row)
            if identity in seen_numbers:
                continue  # même ligne en double dans le fichier
            seen_numbers.add(identity)
            new.append(Medicine(**row))
            count['added'] += 1
            continue
        if medicine.pk in seen:
            continue
        seen.add(medicine.pk)
        different = [name for name, value in row.items() if (getattr(medicine, name) or '') != value]
        for name in different:
            setattr(medicine, name, row[name])
        if medicine.withdrawn_at:
            medicine.withdrawn_at = None
            count['restored'] += 1
        elif different:
            count['updated'] += 1
        else:
            count['unchanged'] += 1
            continue
        changed[medicine.pk] = medicine
    if mode == 'complete':
        for medicine in medicines:
            if medicine.pk in seen or medicine.withdrawn_at:
                continue
            if medicine.registration_number:
                medicine.withdrawn_at = today
                changed[medicine.pk] = medicine
                count['withdrawn'] += 1
            else:
                count['missing'] += 1
    if not dry_run:
        with transaction.atomic():
            Medicine.objects.bulk_create(new, batch_size=200)
            Medicine.objects.bulk_update(changed.values(), [*FIELDS, 'withdrawn_at'], batch_size=50)
    return count

"""Analyses, bilans et imagerie courants, proposés à l'installation.

Les bornes sont celles qu'on trouve couramment chez l'adulte. Chaque laboratoire a les siennes :
elles sont à vérifier par le médecin. Rien n'est jamais remplacé dans le catalogue existant.
"""
from django.db import transaction

from medical_records.allergies import normalize

from .models import MedicalTest, ReferenceRange, TestPanel

ADULT = 18


def _r(low=None, high=None, critical_low=None, critical_high=None, sex=''):
    return {'low': low, 'high': high, 'critical_low': critical_low, 'critical_high': critical_high, 'sex': sex}


# (nom, autres noms, catégorie, unité, rôle, bornes)
TESTS = [
    ('Hémoglobine', ['hb', 'taux d hemoglobine'], 'hematology', 'g/dL', '',
     [_r('13', '17', '7', '20', 'male'), _r('12', '16', '7', '20', 'female')]),
    ('Leucocytes', ['globules blancs', 'gb'], 'hematology', 'G/L', '', [_r('4', '10', '1', '50')]),
    ('Plaquettes', ['numeration plaquettaire'], 'hematology', 'G/L', '', [_r('150', '400', '20', '1000')]),
    ('FNS', ['nfs', 'hemogramme', 'numeration formule sanguine', 'formule numeration sanguine'], 'hematology', '', '', []),
    ('Groupage sanguin', ['groupe sanguin', 'groupage abo rhesus', 'groupe sanguin rhesus'], 'hematology', '', '', []),
    ('TP', ['taux de prothrombine'], 'coagulation', '%', '', [_r('70', '100')]),
    ('INR', [], 'coagulation', '', '', [_r(critical_high='5')]),
    ('TCA', ['temps de cephaline activee', 'tck'], 'coagulation', '', '', []),
    ('Glycémie à jeun', ['glycemie', 'glycemie a jeun'], 'biochemistry', 'g/L', '', [_r('0.70', '1.10', '0.50', '4.50')]),
    ('HbA1c', ['hemoglobine glyquee', 'hba1c hemoglobine glyquee'], 'biochemistry', '%', 'hba1c', [_r('4', '6')]),
    ('Urée', ['uree sanguine', 'azotemie'], 'biochemistry', 'g/L', '', [_r('0.15', '0.45', None, '2')]),
    ('Créatinine', ['creatininemie', 'creatinine sanguine', 'creatinine serique'], 'biochemistry', 'mg/L', 'creatinine',
     [_r('7', '13', None, '50', 'male'), _r('6', '11', None, '50', 'female')]),
    ('Acide urique', ['uricemie'], 'biochemistry', 'mg/L', '', [_r('35', '70', sex='male'), _r('25', '60', sex='female')]),
    ('Sodium', ['natremie', 'na'], 'biochemistry', 'mmol/L', '', [_r('136', '145', '120', '160')]),
    ('Potassium', ['kaliemie', 'k'], 'biochemistry', 'mmol/L', '', [_r('3.5', '5.1', '2.8', '6.2')]),
    ('CRP', ['proteine c reactive', 'c reactive proteine'], 'biochemistry', 'mg/L', '', [_r(None, '6')]),
    ('ASAT', ['got', 'sgot', 'asat got', 'tgo'], 'biochemistry', 'UI/L', '', [_r(None, '40')]),
    ('ALAT', ['gpt', 'sgpt', 'alat gpt', 'tgp'], 'biochemistry', 'UI/L', '', [_r(None, '40')]),
    ('Cholestérol total', ['cholesterol', 'ct'], 'lipids', 'g/L', 'total_cholesterol', [_r(None, '2')]),
    ('Cholestérol HDL', ['hdl', 'hdl cholesterol', 'hdl c'], 'lipids', 'g/L', 'hdl',
     [_r('0.40', sex='male'), _r('0.50', sex='female')]),
    # Pas de borne : l'objectif du LDL dépend du risque du patient.
    ('Cholestérol LDL', ['ldl', 'ldl cholesterol', 'ldl c'], 'lipids', 'g/L', '', []),
    ('Triglycérides', ['tg', 'triglyceride'], 'lipids', 'g/L', '', [_r(None, '1.5', None, '10')]),
    ('TSH', ['tsh us', 'tsh ultrasensible'], 'hormones', 'mUI/L', '', [_r('0.4', '4')]),
    # Pas de borne : elles dépendent trop de la technique du laboratoire.
    ('T4 libre', ['ft4', 't4l'], 'hormones', '', '', []),
    ('T3 libre', ['ft3', 't3l'], 'hormones', '', '', []),
    ('Troponine', ['troponine i', 'troponine t', 'troponine hs'], 'cardiac', '', '', []),
    ('NT-proBNP', ['nt pro bnp', 'pro bnp'], 'cardiac', '', '', []),
    ('Microalbuminurie', ['microalbuminurie des 24h', 'microalbuminurie des 24 h'], 'urine', '', '', []),
    ('ECBU', ['examen cytobacteriologique des urines'], 'urine', '', '', []),
    ('Échocardiographie', ['echocardiographie transthoracique', 'ett', 'echo cardiaque', 'echocoeur', 'echo coeur'], 'imaging', '', '', []),
    ('Écho-doppler des troncs supra-aortiques', ['doppler tsa', 'echo doppler tsa'], 'imaging', '', '', []),
    ('Écho-doppler des membres inférieurs', ['doppler des membres inferieurs', 'echo doppler mi'], 'imaging', '', '', []),
    ('Échographie abdominale', ['echo abdominale'], 'imaging', '', '', []),
    ('Échographie rénale', ['echo renale'], 'imaging', '', '', []),
    ('Radiographie du thorax', ['radio thorax', 'radio du thorax', 'telethorax', 'tlt', 'radiographie thorax'], 'imaging', '', '', []),
    ('Scanner thoracique', ['tdm thoracique', 'angioscanner thoracique'], 'imaging', '', '', []),
    ('Scanner abdominal', ['tdm abdominale', 'tdm abdomino pelvienne'], 'imaging', '', '', []),
    ('Scanner cérébral', ['tdm cerebrale'], 'imaging', '', '', []),
    ('Coroscanner', ['scanner coronaire', 'coro scanner'], 'imaging', '', '', []),
    ('IRM cérébrale', ['irm cerebral'], 'imaging', '', '', []),
    ('IRM cardiaque', [], 'imaging', '', '', []),
]

PANELS = {
    'Bilan lipidique': ['Cholestérol total', 'Cholestérol HDL', 'Cholestérol LDL', 'Triglycérides'],
    'Bilan rénal': ['Urée', 'Créatinine', 'Sodium', 'Potassium', 'Microalbuminurie'],
    'Bilan thyroïdien': ['TSH', 'T4 libre', 'T3 libre'],
    'Bilan préopératoire': ['FNS', 'Groupage sanguin', 'TP', 'TCA', 'Glycémie à jeun', 'Urée', 'Créatinine',
                            'Sodium', 'Potassium'],
    'Suivi du diabète': ['Glycémie à jeun', 'HbA1c', 'Créatinine', 'Microalbuminurie', 'Cholestérol total',
                         'Cholestérol HDL', 'Cholestérol LDL', 'Triglycérides'],
}


@transaction.atomic
def install_common_tests():
    """Ajoute ce qui manque et complète ce qui est vide. Renvoie (ajoutées, complétées, à vérifier)."""
    known = {}
    for test in MedicalTest.objects.order_by('pk').prefetch_related('ranges'):
        known.setdefault(normalize(test.name_fr), test)
    added, completed, skipped, installed = [], [], [], {}
    for name, aliases, category, unit, role, ranges in TESTS:
        test = next((known[key] for key in [normalize(name), *aliases] if key in known), None)
        installed[name] = test or MedicalTest(name_fr=name)
        if test is None:
            test = installed[name]
            added.append(name)
        elif test.unit or test.role or test.ranges.all():
            # Déjà réglée au cabinet : seule la catégorie vide est complétée.
            if not test.category:
                test.category = category
                test.save()
            continue
        elif test.normal_range and unit:
            # Des valeurs normales écrites à la main : leur unité est peut-être différente.
            skipped.append(test.name_fr)
            if not test.category:
                test.category = category
                test.save()
            continue
        elif test.category and not unit:
            continue
        else:
            completed.append(test.name_fr)
        test.category = test.category or category
        test.unit, test.role = unit, role
        test.save()
        for limits in ranges:
            ReferenceRange.objects.create(medical_test=test, age_min=ADULT, **limits)
    for name, tests in PANELS.items():
        panel, created = TestPanel.objects.get_or_create(name=name)
        if created:
            panel.tests.set(installed[test] for test in tests)
    return added, completed, skipped

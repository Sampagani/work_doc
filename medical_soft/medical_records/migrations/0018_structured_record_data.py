from django.db import migrations

from medical_records.cim10 import COMMON_CODES, read_codes, update_catalogue

# Repères courants chez l'adulte, à valider par le médecin dans /admin. Glycémie : repères à jeun.
THRESHOLDS = [
    # constante, refusé sous, signalé sous, signalé à partir de, refusé au-dessus de
    ('spo2', 40, 94, None, 100),
    ('glycemia', '0.1', '0.7', '1.26', 15),
    ('respiratory_rate', 4, 12, 21, 80),
    ('waist', 20, None, None, 250),
    ('pain', 0, None, None, 10),
]

# Trames : des rubriques à remplir, sans aucune conduite à tenir.
TEMPLATES = [
    ('Hypertension artérielle', "Suivi d'hypertension artérielle.",
     "TA bras droit : \nTA bras gauche : \nTA debout : \nAuscultation cardiaque : \nPouls périphériques : \nŒdèmes : ",
     "Automesures à la maison : \nSymptômes (céphalées, vertiges, dyspnée) : \nPrise du traitement : \n"
     "Effets indésirables : \nSel, activité physique, tabac : "),
    ('Diabète', "Suivi de diabète.",
     "Poids : \nTA : \nExamen des pieds : \nPouls pédieux : \nSensibilité au monofilament : \nPeau et sites d'injection : ",
     "Glycémies à la maison : \nHypoglycémies : \nDernière HbA1c (date, valeur) : \nDernier fond d'œil : \n"
     "Dernier bilan rénal : \nPrise du traitement : \nAlimentation et activité physique : "),
    ('Douleur thoracique', "Douleur thoracique.",
     "État général : \nTA aux deux bras : \nAuscultation cardiaque : \nAuscultation pulmonaire : \n"
     "Pouls périphériques : \nMollets : \nPalpation de la paroi : \nECG : ",
     "Début (date, heure) : \nSiège et irradiation : \nType et intensité : \nDurée : \nFacteur déclenchant : \n"
     "Ce qui calme : \nSignes associés : \nFacteurs de risque cardiovasculaire : "),
    ('Dyspnée', "Essoufflement.",
     "Fréquence respiratoire : \nSpO2 : \nSignes de lutte : \nAuscultation cardiaque : \nAuscultation pulmonaire : \n"
     "Œdèmes : \nTurgescence jugulaire : ",
     "Début : \nÀ l'effort ou au repos (stade NYHA) : \nOrthopnée : \nToux, expectoration : \nDouleur associée : \n"
     "Tabac : "),
    ('Renouvellement de traitement', "Renouvellement de traitement.",
     "TA : \nFréquence cardiaque : \nPoids : \nExamen : ",
     "État depuis la dernière visite : \nPrise du traitement : \nEffets indésirables : \nDernier bilan biologique : "),
]


def create_defaults(apps, schema_editor):
    update_catalogue(apps.get_model('medical_records', 'DiagnosisCode'), read_codes(COMMON_CODES))
    VitalThreshold = apps.get_model('medical_records', 'VitalThreshold')
    for vital, minimum, low, high, maximum in THRESHOLDS:
        VitalThreshold.objects.get_or_create(
            vital=vital, defaults={'minimum': minimum, 'low': low, 'high': high, 'maximum': maximum})
    ConsultationTemplate = apps.get_model('medical_records', 'ConsultationTemplate')
    for name, chief_complaint, physical_examination, clinical_notes in TEMPLATES:
        ConsultationTemplate.objects.get_or_create(name=name, defaults={
            'chief_complaint': chief_complaint, 'physical_examination': physical_examination,
            'clinical_notes': clinical_notes})


class Migration(migrations.Migration):
    dependencies = [('medical_records', '0017_structured_record')]
    operations = [migrations.RunPython(create_defaults, migrations.RunPython.noop)]

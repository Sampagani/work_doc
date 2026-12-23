from django.db import migrations

# Repères courants chez l'adulte, à valider par le médecin dans /admin.
DEFAULTS = [
    # constante, refusé sous, signalé sous, signalé à partir de, refusé au-dessus de
    ('systolic', 40, 90, 140, 300),
    ('diastolic', 20, 60, 90, 200),
    ('temperature', 25, 35, 38, 45),
    ('heart_rate', 20, 50, 101, 300),
    ('weight', '0.3', None, None, 400),
]


def create_defaults(apps, schema_editor):
    VitalThreshold = apps.get_model('medical_records', 'VitalThreshold')
    for vital, minimum, low, high, maximum in DEFAULTS:
        VitalThreshold.objects.get_or_create(
            vital=vital, defaults={'minimum': minimum, 'low': low, 'high': high, 'maximum': maximum})


class Migration(migrations.Migration):
    dependencies = [('medical_records', '0014_patient_safety')]
    operations = [migrations.RunPython(create_defaults, migrations.RunPython.noop)]

"""Modèles de certificat d'origine, et un numéro pour chaque certificat déjà écrit."""
from django.db import migrations

from orientations.certificate_text import DEFAULTS


def fill(apps, schema_editor):
    CertificateTemplate = apps.get_model('orientations', 'CertificateTemplate')
    MedicalCertificate = apps.get_model('orientations', 'MedicalCertificate')
    Counter = apps.get_model('billing', 'Counter')
    for position, (kind, (name, title, body, centered)) in enumerate(DEFAULTS.items(), start=1):
        CertificateTemplate.objects.get_or_create(name=name, defaults={
            'kind': kind, 'title': title, 'body': body, 'centered': centered, 'position': position})
    last = {}
    for certificate in MedicalCertificate.objects.filter(number=None).order_by('certificate_date', 'pk').iterator():
        year = certificate.certificate_date.year
        last[year] = last.get(year, 0) + 1
        # « update » : ni la date de modification ni le nombre de jours ne changent.
        MedicalCertificate.objects.filter(pk=certificate.pk).update(
            number=f"{year}-{last[year]:04d}", printed_before=True)
    for year, value in last.items():
        Counter.objects.update_or_create(name=f'certificat-{year}', defaults={'last': value})


class Migration(migrations.Migration):

    dependencies = [
        ('orientations', '0006_lot6_documents'),
        ('billing', '0004_lot5_management'),
    ]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]

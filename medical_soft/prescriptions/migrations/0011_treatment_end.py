import calendar
from datetime import timedelta

from django.db import migrations
from django.utils import timezone

DAYS = {'21jours': 21, '15jours': 15, '7jours': 7}
MONTHS = {'3mois': 3, '1mois': 1}


def add_months(day, months):
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def fill_treatment_end(apps, schema_editor):
    """Calcule la fin des traitements au long cours déjà prescrits, pour que l'alerte les couvre aussi."""
    Prescription = apps.get_model('prescriptions', 'Prescription')
    for prescription in Prescription.objects.filter(
            type=True, treatment_until__isnull=True).prefetch_related('items'):
        start = timezone.localtime(prescription.created_at).date()
        ends = [start + timedelta(days=DAYS[item.quantity]) if item.quantity in DAYS
                else add_months(start, MONTHS[item.quantity])
                for item in prescription.items.all() if item.quantity in DAYS or item.quantity in MONTHS]
        if ends:
            Prescription.objects.filter(pk=prescription.pk).update(treatment_until=min(ends))


class Migration(migrations.Migration):
    dependencies = [('prescriptions', '0010_intakes_and_templates')]
    operations = [migrations.RunPython(fill_treatment_end, migrations.RunPython.noop)]

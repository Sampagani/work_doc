"""Garde le prix actuel de chaque acte comme premier prix connu de l'historique."""
from django.db import migrations
from django.utils import timezone


def start_history(apps, schema_editor):
    act_model = apps.get_model('medical_records', 'MedicalAct')
    history = apps.get_model('medical_records', 'HistoricalMedicalAct')
    known = set(history.objects.values_list('id', flat=True))
    now = timezone.now()
    history.objects.bulk_create(
        history(id=act.pk, name=act.name, description=act.description, price=act.price, category=act.category,
                duration_minutes=act.duration_minutes, history_date=now, history_type='+',
                history_change_reason="Prix avant la mise à jour")
        for act in act_model.objects.exclude(pk__in=known))


class Migration(migrations.Migration):
    dependencies = [('medical_records', '0020_lot5_management')]
    operations = [migrations.RunPython(start_history, migrations.RunPython.noop)]

"""Résultats déjà saisis : nombres lus pour les courbes, et résultats récents mis « à lire »."""
import re
from datetime import timedelta
from decimal import Decimal

from django.db import migrations
from django.db.models import Max
from django.utils import timezone

NEW_DAYS = 7  # ce que l'accueil montrait jusqu'ici comme résultats à lire


def read_existing(apps, schema_editor):
    Result = apps.get_model('analyses', 'MedicalTestResult')
    Order = apps.get_model('analyses', 'AnalysesTest')
    for result in Result.objects.exclude(test_result=None).iterator():
        # Un nombre seul, sans unité : l'unité reste inconnue et aucun signalement n'est inventé.
        text = result.test_result.strip().replace(',', '.')
        if re.fullmatch(r'\d{1,9}(\.\d+)?', text):
            Result.objects.filter(pk=result.pk).update(value=round(Decimal(text), 4))
    recent = Order.objects.filter(test_results__test_result__gt='').annotate(
        last=Max('test_results__updated_at')).filter(last__gte=timezone.now() - timedelta(days=NEW_DAYS))
    for order in recent:
        Order.objects.filter(pk=order.pk).update(received_at=order.last)


class Migration(migrations.Migration):
    dependencies = [('analyses', '0007_results_and_ranges')]
    operations = [migrations.RunPython(read_existing, migrations.RunPython.noop)]

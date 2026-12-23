"""Numérote les factures existantes et transforme chaque montant payé en un paiement daté.

Une facture garde comme numéro celui qu'elle affichait déjà. Aucun total ne change.
"""
from django.db import migrations
from django.utils import timezone


def convert(apps, schema_editor):
    invoice_model = apps.get_model('billing', 'Invoice')
    payment_model = apps.get_model('billing', 'Payment')
    event_model = apps.get_model('billing', 'InvoiceEvent')
    counter = apps.get_model('billing', 'Counter')
    now, receipt, last = timezone.now(), 0, 0
    for invoice in invoice_model.objects.order_by('pk').iterator():
        invoice.number = last = invoice.pk
        cancelled = invoice.status == 'cancelled'
        if invoice.amount_paid:
            receipt += 1
            payment_model.objects.create(
                number=receipt, invoice=invoice, paid_on=invoice.invoice_date, amount=invoice.amount_paid,
                method='unknown', note="Total payé avant la mise à jour",
                # Une facture annulée ne comptait pas dans les revenus : elle n'y compte toujours pas.
                cancelled_at=now if cancelled else None,
                cancel_reason="Facture annulée avant la mise à jour" if cancelled else '')
            if cancelled:
                invoice.amount_paid = 0
        if invoice.discount_amount:
            event_model.objects.create(
                invoice=invoice, kind='discount', amount=invoice.discount_amount,
                reason="Remise saisie avant la mise à jour (auteur inconnu)")
        if cancelled:
            event_model.objects.create(
                invoice=invoice, kind='cancelled', reason="Facture annulée avant la mise à jour (auteur inconnu)")
        invoice.save(update_fields=['number', 'amount_paid'])
    counter.objects.update_or_create(name='invoice', defaults={'last': last})
    counter.objects.update_or_create(name='receipt', defaults={'last': receipt})


class Migration(migrations.Migration):
    dependencies = [('billing', '0004_lot5_management')]
    operations = [migrations.RunPython(convert, migrations.RunPython.noop)]

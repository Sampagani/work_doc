# billing/services.py
from django.db import transaction
from django.db.models import F, Max, Prefetch, Q, Sum
from django.utils import timezone

from medical_records.models import Consultation, Patient

from .models import Invoice, InvoiceItem


class UnpricedActError(Exception):
    """Un acte de la consultation n'a pas de prix : la facture serait fausse."""

    def __init__(self, act_names):
        self.act_names = act_names
        super().__init__(
            "Prix manquant pour : " + ", ".join(act_names) + ". "
            "Indiquez le prix dans Catalogues > Actes médicaux (0 si l'acte est gratuit), "
            "puis terminez la consultation."
        )


def unpaid_patients():
    """Patients qui ont une facture à payer, avec leur total dû."""
    unpaid = Q(invoices__status__in=['pending', 'partially_paid'])
    return Patient.objects.annotate(
        total_unpaid=Sum(
            F('invoices__total_amount') - F('invoices__amount_paid') - F('invoices__discount_amount'),
            filter=unpaid
        ),
        last_unpaid_date=Max('invoices__invoice_date', filter=unpaid),
    ).filter(last_unpaid_date__isnull=False).order_by('-last_unpaid_date', 'pk').prefetch_related(
        Prefetch(
            'invoices',
            queryset=Invoice.objects.filter(status__in=['pending', 'partially_paid']).order_by('-invoice_date', '-pk'),
            to_attr='unpaid_invoices',
        )
    )


@transaction.atomic
def close_consultation(consultation, invoice_if_empty=True):
    """Termine une consultation et crée sa facture, en une seule opération.

    Renvoie (facture, créée). Un second appel renvoie la facture existante.
    Si un acte n'a pas de prix, lève UnpricedActError sans rien modifier.
    """
    consultation = Consultation.objects.select_for_update().get(pk=consultation.pk)
    invoice = Invoice.objects.filter(consultation=consultation).first()
    created = False

    if invoice is None:
        lines, unpriced = [], []
        for act in consultation.consultationact_set.select_related('medical_act'):
            # Le prix copié lors de l'ajout prime ; sinon, celui du catalogue.
            price = act.price if act.price is not None else act.medical_act.price
            if price is None:
                unpriced.append(act.medical_act.name)
            lines.append((act.medical_act, price))
        if unpriced:
            raise UnpricedActError(unpriced)

        if lines or invoice_if_empty:
            invoice = Invoice.objects.create(
                consultation=consultation,
                patient=consultation.patient,
                total_amount=sum(price for _, price in lines),
            )
            InvoiceItem.objects.bulk_create(
                InvoiceItem(invoice=invoice, medical_act=medical_act, price=price)
                for medical_act, price in lines
            )
            created = True

    if consultation.status != 'completed':
        consultation.status = 'completed'
        consultation.ended_at = timezone.now()
        consultation.save()

    return invoice, created

# billing/services.py
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Count, F, Max, Min, Prefetch, Q, Sum
from django.utils import timezone

from accounts.permissions import has_free_discount
from appointments.services import follow_patient
from dashboard.models import ClinicSettings
from medical_records.models import Consultation, ConsultationAct, ConsultationDraft, Patient
from medical_records.services import EXAMINATION_FIELDS
from medical_records.vitals import VITAL_FIELDS

from .models import CashClosing, DebtReminder, Expense, Invoice, InvoiceEvent, InvoiceItem, Payment

UNPAID = ('pending', 'partially_paid')
ZERO = Decimal(0)


class BillingError(ValueError):
    """Opération refusée ; le message est lisible par l'utilisateur."""


class UnpricedActError(Exception):
    """Un acte de la consultation n'a pas de prix : la facture serait fausse."""

    def __init__(self, act_names):
        self.act_names = act_names
        super().__init__(
            "Prix manquant pour : " + ", ".join(act_names) + ". "
            "Indiquez le prix dans Catalogues > Actes médicaux (0 si l'acte est gratuit), "
            "puis terminez la consultation."
        )


# --- Impayés ---

def unpaid_patients():
    """Patients qui ont une facture à payer, avec leur total dû. La dette la plus ancienne d'abord."""
    unpaid = Q(invoices__status__in=UNPAID)
    return Patient.objects.annotate(
        total_unpaid=Sum(
            F('invoices__total_amount') - F('invoices__amount_paid') - F('invoices__discount_amount'),
            filter=unpaid
        ),
        first_unpaid_date=Min('invoices__invoice_date', filter=unpaid),
        last_unpaid_date=Max('invoices__invoice_date', filter=unpaid),
    ).filter(last_unpaid_date__isnull=False, total_unpaid__gt=0).order_by('first_unpaid_date', 'pk').prefetch_related(
        Prefetch(
            'invoices',
            queryset=Invoice.objects.filter(
                status__in=UNPAID, total_amount__gt=F('amount_paid') + F('discount_amount')).order_by('invoice_date', 'pk'),
            to_attr='unpaid_invoices',
        ),
        Prefetch('debt_reminders', queryset=DebtReminder.objects.select_related('author')),
    )


AGE_BANDS = [('Moins de 30 jours', 0, 29), ('30 à 59 jours', 30, 59), ('60 à 89 jours', 60, 89), ('90 jours et plus', 90, None)]


def debt_by_age():
    """[(tranche, nombre de factures, total dû), …]"""
    today, due = timezone.localdate(), F('total_amount') - F('amount_paid') - F('discount_amount')
    rows = []
    for label, youngest, oldest in AGE_BANDS:
        invoices = Invoice.objects.filter(
            status__in=UNPAID, invoice_date__lte=today - timedelta(days=youngest)).annotate(due=due).filter(due__gt=0)
        if oldest is not None:
            invoices = invoices.filter(invoice_date__gte=today - timedelta(days=oldest))
        totals = invoices.aggregate(count=Count('pk'), total=Sum('due'))
        rows.append((label, totals['count'], totals['total'] or ZERO))
    return rows


def patient_balance(patient):
    """Ce que le patient doit encore."""
    return patient.invoices.filter(status__in=UNPAID).aggregate(
        due=Sum(F('total_amount') - F('amount_paid') - F('discount_amount')))['due'] or ZERO


# --- Factures ---

def refresh_invoice(invoice):
    """Recalcule le montant payé et le statut à partir des actes et des paiements."""
    invoice.amount_paid = invoice.payments.filter(cancelled_at=None).aggregate(total=Sum('amount'))['total'] or ZERO
    if invoice.status != 'cancelled':
        if invoice.unpaid_amount == 0:
            invoice.status = 'paid'
        else:
            invoice.status = 'partially_paid' if invoice.amount_paid > 0 else 'pending'
    invoice.save()


def _lock(invoice):
    return Invoice.objects.select_for_update().get(pk=invoice.pk)


def _reason(text):
    text = (text or '').strip()
    if not text:
        raise BillingError("Indiquez le motif. Rien n'a été enregistré.")
    return text[:255]


def consultation_lines(consultation):
    """[(acte, prix), …] à facturer. Le prix copié lors de l'ajout prime ; sinon, catalogue ou assurance."""
    return [(act.medical_act,
             act.price if act.price is not None else act.medical_act.price_for(consultation.patient))
            for act in consultation.consultationact_set.select_related('medical_act')]


def consultation_total(consultation):
    """Montant de la future facture, ou None s'il manque un prix."""
    prices = [price for _, price in consultation_lines(consultation)]
    return None if None in prices else sum(prices, ZERO)


def is_blank(consultation):
    """Rien n'y a été fait : seuls les actes ajoutés d'office sont présents."""
    fields = (*(name for name, _, _ in VITAL_FIELDS), *EXAMINATION_FIELDS)
    if any(getattr(consultation, name) not in (None, '') for name in fields):
        return False
    if consultation.consultationact_set.filter(automatic=False).exists():
        return False
    return not any(
        link.related_model.objects.filter(**{link.field.name: consultation}).exists()
        for link in Consultation._meta.related_objects
        if link.related_model not in (ConsultationAct, ConsultationDraft))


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
        patient = consultation.patient
        if not invoice_if_empty and is_blank(consultation):
            consultation.consultationact_set.all().delete()
        lines = consultation_lines(consultation)
        unpriced = [medical_act.name for medical_act, price in lines if price is None]
        if unpriced:
            raise UnpricedActError(unpriced)

        if lines or invoice_if_empty:
            total = sum((price for _, price in lines), ZERO)
            invoice = Invoice.objects.create(
                consultation=consultation,
                patient=patient,
                total_amount=total,
                status='pending' if total else 'paid',
                insurer_name=patient.insurer.name if patient.insurer else '',
                insurance_number=patient.insurance_number,
                coverage_rate=patient.coverage_rate,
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
        follow_patient(consultation.patient, 'completed', timezone.localtime(consultation.started_at).date())

    return invoice, created


@transaction.atomic
def add_act(invoice, medical_act, author, reason):
    """Acte oublié, ajouté après la fin de la consultation. Il apparaît aussi dans la consultation."""
    invoice, reason = _lock(invoice), _reason(reason)
    if invoice.status == 'cancelled':
        raise BillingError("Cette facture est annulée : rétablissez-la d'abord.")
    price = medical_act.price_for(invoice.patient)
    if price is None:
        raise BillingError(f"L'acte « {medical_act.name} » n'a pas de prix. Indiquez-le dans Catalogues > Actes médicaux.")
    InvoiceItem.objects.create(invoice=invoice, medical_act=medical_act, price=price)
    ConsultationAct.objects.create(
        consultation=invoice.consultation, medical_act=medical_act, price=price,
        notes=f"Ajouté après la fin de la consultation par {author.get_full_name() or author.username} : {reason}")
    invoice.total_amount += price
    invoice.events.create(kind='act_added', amount=price, reason=f"{medical_act.name} : {reason}"[:255], author=author)
    refresh_invoice(invoice)


def percent_discount(invoice, percent, reason):
    """(remise en dinars, motif avec le pourcentage). Le pourcentage porte sur le total de la facture."""
    if percent > 100:
        raise BillingError("Une remise ne peut pas dépasser 100 %.")
    amount = (invoice.total_amount * percent / 100).quantize(Decimal('0.01'), ROUND_HALF_UP)
    return amount, f"{f'{percent.normalize():f}'.replace('.', ',')} % : {_reason(reason)}"


def discount_limit(invoice, user):
    """Remise la plus haute que cette personne peut accorder, en dinars. None : pas de limite pour elle.

    Une remise déjà accordée par le médecin peut être gardée ou baissée, pas augmentée.
    """
    if has_free_discount(user):
        return None
    percent = ClinicSettings.load().staff_discount_percent
    limit = (invoice.total_amount * percent / 100).quantize(Decimal('0.01'), ROUND_HALF_UP)
    return max(limit, invoice.discount_amount)


@transaction.atomic
def set_discount(invoice, amount, author, reason):
    invoice, reason = _lock(invoice), _reason(reason)
    if invoice.status == 'cancelled':
        raise BillingError("Cette facture est annulée : rétablissez-la d'abord.")
    if amount + invoice.amount_paid > invoice.total_amount:
        raise BillingError(
            f"Paiements ({invoice.amount_paid}) et remise ({amount}) dépassent le total de la facture "
            f"({invoice.total_amount}). Rien n'a été enregistré.")
    limit = discount_limit(invoice, author)
    if limit is not None and amount > limit:
        raise BillingError(
            f"Vous pouvez accorder {limit} DA de remise au maximum sur cette facture. "
            "Au-delà, demandez au médecin. Rien n'a été enregistré.")
    invoice.discount_amount = amount
    invoice.events.create(kind='discount', amount=amount, reason=reason, author=author)
    refresh_invoice(invoice)


@transaction.atomic
def cancel_invoice(invoice, author, reason):
    invoice, reason = _lock(invoice), _reason(reason)
    if invoice.status == 'cancelled':
        raise BillingError("Cette facture est déjà annulée.")
    if invoice.amount_paid:
        raise BillingError(
            f"{invoice.amount_paid} DA ont été encaissés : annulez ou remboursez d'abord les paiements.")
    invoice.status = 'cancelled'
    invoice.events.create(kind='cancelled', reason=reason, author=author)
    invoice.save()


@transaction.atomic
def restore_invoice(invoice, author, reason):
    invoice, reason = _lock(invoice), _reason(reason)
    if invoice.status != 'cancelled':
        raise BillingError("Cette facture n'est pas annulée.")
    invoice.status = 'pending'
    invoice.events.create(kind='restored', reason=reason, author=author)
    refresh_invoice(invoice)


# --- Paiements et caisse ---

def is_closed(day):
    return CashClosing.objects.filter(date=day, reopened_at=None).exists()


def _refuse_closed(day):
    if is_closed(day):
        raise BillingError(f"La caisse du {day:%d/%m/%Y} est clôturée. Un médecin peut la rouvrir.")


@transaction.atomic
def add_payment(invoice, amount, method, author, paid_on=None, note=''):
    invoice, paid_on = _lock(invoice), paid_on or timezone.localdate()
    if invoice.status == 'cancelled':
        raise BillingError("Cette facture est annulée : aucun paiement possible.")
    if amount <= 0:
        raise BillingError("Le montant doit être supérieur à 0.")
    if amount > invoice.unpaid_amount:
        raise BillingError(f"Le reste à payer est de {invoice.unpaid_amount} DA. Rien n'a été enregistré.")
    if paid_on > timezone.localdate():
        raise BillingError("Un paiement ne peut pas être daté dans le futur.")
    _refuse_closed(paid_on)
    payment = invoice.payments.create(
        amount=amount, method=method, paid_on=paid_on, received_by=author, note=note[:255])
    refresh_invoice(invoice)
    return payment


@transaction.atomic
def cancel_payment(payment, author, reason):
    """Annule un paiement. Si la caisse de ce jour est clôturée, inscrit un remboursement aujourd'hui."""
    reason, invoice = _reason(reason), _lock(payment.invoice)
    payment.refresh_from_db()
    if payment.cancelled_at or payment.refund_of_id or Payment.objects.filter(refund_of=payment).exists():
        raise BillingError("Ce paiement est déjà annulé ou remboursé.")
    if is_closed(payment.paid_on):
        today = timezone.localdate()
        _refuse_closed(today)
        invoice.payments.create(
            amount=-payment.amount, method=payment.method, paid_on=today, received_by=author,
            refund_of=payment, note=reason)
        kind = 'refund'
    else:
        payment.cancelled_at, payment.cancelled_by, payment.cancel_reason = timezone.now(), author, reason
        payment.save()
        kind = 'payment_cancelled'
    invoice.events.create(
        kind=kind, amount=payment.amount, reason=f"Reçu n° {payment.number} : {reason}"[:255], author=author)
    refresh_invoice(invoice)
    return kind


@transaction.atomic
def add_expense(expense, author):
    if expense.spent_on > timezone.localdate():
        raise BillingError("Une dépense ne peut pas être datée dans le futur.")
    _refuse_closed(expense.spent_on)
    expense.created_by = author
    expense.save()


@transaction.atomic
def cancel_expense(expense, author, reason):
    reason = _reason(reason)
    if expense.cancelled_at:
        raise BillingError("Cette dépense est déjà annulée.")
    _refuse_closed(expense.spent_on)
    expense.cancelled_at, expense.cancelled_by, expense.cancel_reason = timezone.now(), author, reason
    expense.save()


def _by_method(rows):
    labels = dict(Payment.METHOD_CHOICES)
    return [(labels[row['method']], row['total']) for row in rows]


def cash_day(day):
    """Tout ce qui est entré et sorti ce jour-là."""
    payments = Payment.objects.filter(paid_on=day).select_related('invoice__patient', 'received_by', 'cancelled_by')
    expenses = Expense.objects.filter(spent_on=day).select_related('created_by')
    received, spent = payments.filter(cancelled_at=None), expenses.filter(cancelled_at=None)

    def total(queryset):
        return queryset.aggregate(total=Sum('amount'))['total'] or ZERO

    return {
        'payments': payments, 'expenses': expenses,
        'by_method': _by_method(received.order_by('method').values('method').annotate(total=Sum('amount'))),
        'total_received': total(received), 'total_spent': total(spent),
        'expected_cash': total(received.filter(method='cash')) - total(spent.filter(method='cash')),
    }


@transaction.atomic
def close_cash(day, counted, author, note=''):
    if day > timezone.localdate():
        raise BillingError("Cette journée n'est pas encore arrivée.")
    _refuse_closed(day)
    figures = cash_day(day)
    if counted != figures['expected_cash'] and not note.strip():
        raise BillingError(
            f"Il y a un écart de {counted - figures['expected_cash']} DA avec les espèces attendues : "
            "expliquez-le dans la remarque.")
    return CashClosing.objects.create(
        date=day, counted_cash=counted, expected_cash=figures['expected_cash'],
        total_received=figures['total_received'], closed_by=author, note=note.strip()[:255])


@transaction.atomic
def reopen_cash(day, author, reason):
    reason = _reason(reason)
    closing = CashClosing.objects.filter(date=day, reopened_at=None).first()
    if closing is None:
        raise BillingError("Cette caisse n'est pas clôturée.")
    closing.reopened_at, closing.reopened_by, closing.reopen_reason = timezone.now(), author, reason
    closing.save()

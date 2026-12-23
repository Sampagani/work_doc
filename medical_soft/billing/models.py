# billing/models.py
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q
from django.utils import timezone

from medical_records.models import Consultation, ContactLog, MedicalAct, Patient


def today():
    return timezone.localdate()


class Counter(models.Model):
    """Dernier numéro donné. Un numéro n'est jamais repris, même après une suppression."""
    name = models.CharField(max_length=20, primary_key=True)
    last = models.PositiveIntegerField(default=0)

    @classmethod
    def next(cls, name):
        """À appeler dans la transaction qui enregistre la pièce : sans pièce enregistrée, pas de numéro perdu."""
        cls.objects.get_or_create(name=name)
        cls.objects.filter(name=name).update(last=F('last') + 1)
        return cls.objects.get(name=name).last


class Numbered(models.Model):
    """Pièce comptable numérotée sans trou, dans l'ordre d'enregistrement."""
    counter_name = None
    number = models.PositiveIntegerField("numéro", unique=True, null=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.number is None:
                self.number = Counter.next(self.counter_name)
            super().save(*args, **kwargs)


class Invoice(Numbered):
    counter_name = 'invoice'
    STATUS_CHOICES = [
        ('pending', 'En attente'),
        ('partially_paid', 'Payée en partie'),
        ('paid', 'Payée'),
        ('cancelled', 'Annulée'),
    ]
    consultation = models.OneToOneField(Consultation, on_delete=models.CASCADE, related_name='invoice')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='invoices')
    invoice_date = models.DateField(auto_now_add=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    # Somme des paiements non annulés : tenue à jour par billing.services, jamais saisie.
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Copie de l'assurance le jour de la facture : elle ne suit pas les changements du dossier.
    insurer_name = models.CharField(max_length=100, blank=True)
    insurance_number = models.CharField(max_length=50, blank=True)
    coverage_rate = models.PositiveSmallIntegerField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Facture n° {self.number}"

    @property
    def net_amount(self):
        """À payer après remise."""
        return max(Decimal(0), self.total_amount - (self.discount_amount or Decimal(0)))

    @property
    def unpaid_amount(self):
        return max(Decimal(0), self.net_amount - (self.amount_paid or Decimal(0)))

    @property
    def insurance_share(self):
        """Part que l'assurance rembourse, à titre indicatif."""
        return (self.net_amount * (self.coverage_rate or 0) / 100).quantize(Decimal('0.01'))

    @property
    def patient_share(self):
        return self.net_amount - self.insurance_share


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    medical_act = models.ForeignKey(MedicalAct, on_delete=models.PROTECT)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.medical_act.name} : {self.price}"


class InvoiceEvent(models.Model):
    """Remise, annulation ou ajout sur une facture : qui, quand et pourquoi. Jamais modifié."""
    KIND_CHOICES = [
        ('discount', 'Remise'),
        ('cancelled', 'Facture annulée'),
        ('restored', 'Facture rétablie'),
        ('act_added', 'Acte ajouté'),
        ('payment_cancelled', 'Paiement annulé'),
        ('refund', 'Remboursement'),
    ]
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='events')
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    amount = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    reason = models.CharField("motif", max_length=255)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name='+')
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-at', '-pk']


class MoneyMovement(Numbered):
    """Argent entré ou sorti. Rien ne s'efface : on annule, avec un auteur et un motif."""
    METHOD_CHOICES = [
        ('cash', 'Espèces'),
        ('card', 'Carte'),
        ('cheque', 'Chèque'),
        ('transfer', 'Virement'),
        ('insurance', 'Assurance'),
        ('unknown', 'Non précisé'),
    ]
    amount = models.DecimalField("montant", max_digits=10, decimal_places=2)
    method = models.CharField("mode de paiement", max_length=10, choices=METHOD_CHOICES, default='cash')
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(blank=True, null=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, blank=True, null=True, related_name='+')
    cancel_reason = models.CharField("motif", max_length=255, blank=True)

    class Meta:
        abstract = True


class Payment(MoneyMovement):
    """Un encaissement. Un montant négatif est un remboursement."""
    counter_name = 'receipt'
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='payments')
    paid_on = models.DateField("date", default=today, db_index=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name='+', verbose_name="encaissé par")
    note = models.CharField("remarque", max_length=255, blank=True)
    refund_of = models.OneToOneField(
        'self', on_delete=models.CASCADE, blank=True, null=True, related_name='refund')

    class Meta:
        ordering = ['paid_on', 'pk']

    def __str__(self):
        return f"Reçu n° {self.number}"


class Expense(MoneyMovement):
    counter_name = 'expense'
    CATEGORY_CHOICES = [
        ('rent', 'Loyer et charges'),
        ('salary', 'Salaires'),
        ('supplies', 'Consommables'),
        ('equipment', 'Matériel et entretien'),
        ('taxes', 'Impôts et cotisations'),
        ('other', 'Autre'),
    ]
    spent_on = models.DateField("date", default=today, db_index=True)
    label = models.CharField("dépense", max_length=200)
    category = models.CharField("catégorie", max_length=15, choices=CATEGORY_CHOICES, default='other')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name='+')

    class Meta:
        ordering = ['-spent_on', '-pk']

    def __str__(self):
        return self.label


class CashClosing(models.Model):
    """Caisse d'un jour, comptée et fermée. Les montants sont une copie : ils ne changent plus."""
    date = models.DateField(db_index=True)
    expected_cash = models.DecimalField("espèces attendues", max_digits=10, decimal_places=2)
    counted_cash = models.DecimalField(
        "espèces comptées", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    total_received = models.DecimalField(max_digits=10, decimal_places=2)
    note = models.CharField("remarque", max_length=255, blank=True)
    closed_at = models.DateTimeField(auto_now_add=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    reopened_at = models.DateTimeField(blank=True, null=True)
    reopened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, blank=True, null=True, related_name='+')
    reopen_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-date', '-pk']
        constraints = [models.UniqueConstraint(
            fields=['date'], condition=Q(reopened_at__isnull=True), name='one_closing_per_day')]

    def __str__(self):
        return f"Caisse du {self.date:%d/%m/%Y}"

    @property
    def difference(self):
        return self.counted_cash - self.expected_cash


class DebtReminder(ContactLog):
    """Relance d'un patient pour une facture impayée."""
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='debt_reminders')

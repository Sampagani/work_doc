# billing/models.py
from django.db import models
from medical_records.models import Consultation, Patient, MedicalAct
from decimal import Decimal

class Invoice(models.Model):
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
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Invoice for {self.patient} on {self.invoice_date}"
    
    @property
    def unpaid_amount(self):
        return max(0, self.total_amount - (self.amount_paid or Decimal(0)) - (self.discount_amount or Decimal(0)))


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    medical_act = models.ForeignKey(MedicalAct, on_delete=models.PROTECT)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"Item {self.medical_act.name} for {self.invoice}"
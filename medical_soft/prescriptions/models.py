# prescriptions/models.py
from django.db import models
from django.utils import timezone
from django.conf import settings
import uuid
from datetime import date, timedelta
from medical_records.models import Patient, Consultation, Medicine

class Prescription(models.Model):
    STATUS_CHOICES = [
        ('DRAFT', 'Brouillon'),
        ('ACTIVE', 'Active'),
        ('COMPLETED', 'Terminée'),
        ('CANCELLED', 'Annulée')
    ]
    
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='prescriptions_created')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='prescriptions')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='prescriptions')
    prescription_id = models.CharField(max_length=50, unique=True, default=uuid.uuid4)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    def default_valid_until():
        return date.today() + timedelta(days=30)
        
    valid_until = models.DateField(default=default_valid_until)
    type = models.BooleanField(default=False)
    cancelled_at = models.DateTimeField("annulée le", blank=True, null=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='prescriptions_cancelled', verbose_name="annulée par")
    cancel_reason = models.CharField("motif de l'annulation", max_length=255, blank=True)
    allergy_confirmation = models.TextField(
        "alerte allergie confirmée", blank=True,
        help_text="Alerte affichée au médecin, qui a confirmé la prescription.")
    
    def __str__(self):
        return f"Prescription {self.prescription_id} for {self.patient.first_name} {self.patient.last_name}"



class PrescriptionItem(models.Model):
    FREQUENCY_CHOICES = [
        ('jour', 'Jour'),
        ('semaine', 'Semaine'),
        ('15jr', '15 Jours'),
        ('21jr', '21 Jours'),
        ('mois', 'Mois'),
        ('boite', 'Boite'),
        ('---', '---'),

    ]

    DURATION_UNIT_CHOICES = [
        ('3mois', '3 mois'),
        ('1mois', '1 mois'),
        ('21jours', '21 jours'),
        ('15jours', '15 jours'),
        ('7jours', '7 jours'),
        ('boite', 'Boite'),
        ('---', '---'),
    ]

    MEDICINE_FORM_CHOICES = [
        ('comprime', 'Comp.'),
        ('solution_injectable', 'Inj.'),
        ('sirop', 'Sirop'),
        ('gelule', 'Gélule'),
        ('pommade', 'Pom.'),
        ('creme', 'Crème'),
        ('suppositoire', 'Supp.'),
        ('capsule', 'Caps.'),
        ('collyre', 'Collyre'),
        ('boite', 'Boite'),
        ('autre', 'Autre'),
    ]

    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, verbose_name="médicament")
    dosage = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        default=1.0,
        verbose_name="Dosage"  # Added verbose name for clarity
    )
    form = models.CharField(
        max_length=50,
        choices=MEDICINE_FORM_CHOICES,
        default='comprime',
        verbose_name="Forme"  # Added verbose name for clarity
    )
    frequency = models.CharField(max_length=10, choices=FREQUENCY_CHOICES, default='jour', verbose_name="fréquence")
    quantity = models.CharField(max_length=10, choices=DURATION_UNIT_CHOICES, default='3mois', verbose_name="durée")
    instructions = models.TextField(blank=True)

    def __str__(self):
        return f"{self.medicine.Nom} - {self.frequency}"
        
    
class PrintPosition(models.Model):
    field_name = models.CharField(max_length=100, unique=True)  # e.g., "patient_name"
    x_position = models.IntegerField(default=0)
    y_position = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.field_name} ({self.x_position}, {self.y_position})"
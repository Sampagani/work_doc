# prescriptions/models.py
from django.db import models
from django.utils import timezone
from django.conf import settings
import uuid
from datetime import date, timedelta
from decimal import Decimal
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
    treatment_until = models.DateField(
        "fin du traitement", blank=True, null=True, db_index=True,
        help_text="Laissez vide pour la calculer d'après les durées.")
    cancelled_at = models.DateTimeField("annulée le", blank=True, null=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='prescriptions_cancelled', verbose_name="annulée par")
    cancel_reason = models.CharField("motif de l'annulation", max_length=255, blank=True)
    allergy_confirmation = models.TextField(
        "alerte allergie confirmée", blank=True,
        help_text="Alerte affichée au médecin, qui a confirmé la prescription.")
    safety_confirmation = models.TextField(
        "interaction ou contre-indication confirmée", blank=True,
        help_text="Alerte affichée au médecin, qui a confirmé la prescription.")
    
    def __str__(self):
        return f"Prescription {self.prescription_id} for {self.patient.first_name} {self.patient.last_name}"



class PrescriptionLine(models.Model):
    """Un médicament et sa posologie, dans une ordonnance ou dans un modèle d'ordonnance."""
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

    MOMENTS = [('morning', 'matin'), ('noon', 'midi'), ('evening', 'soir'), ('bedtime', 'au coucher')]
    # Tout ce qui se copie d'une ligne à l'autre (renouvellement, modèle).
    COPIED_FIELDS = ('medicine', 'dosage', 'form', 'morning', 'noon', 'evening', 'bedtime',
                     'frequency', 'quantity', 'instructions')

    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, verbose_name="médicament")
    dosage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=1,
        verbose_name="Dosage",
        help_text="Total, calculé quand les prises sont détaillées."
    )
    form = models.CharField(
        max_length=50,
        choices=MEDICINE_FORM_CHOICES,
        default='comprime',
        verbose_name="Forme"
    )
    morning = models.DecimalField("matin", max_digits=4, decimal_places=2, blank=True, null=True)
    noon = models.DecimalField("midi", max_digits=4, decimal_places=2, blank=True, null=True)
    evening = models.DecimalField("soir", max_digits=4, decimal_places=2, blank=True, null=True)
    bedtime = models.DecimalField("coucher", max_digits=4, decimal_places=2, blank=True, null=True)
    frequency = models.CharField(max_length=10, choices=FREQUENCY_CHOICES, default='jour', verbose_name="fréquence")
    quantity = models.CharField(max_length=10, choices=DURATION_UNIT_CHOICES, default='3mois', verbose_name="durée")
    instructions = models.TextField(blank=True)

    class Meta:
        abstract = True

    @property
    def intakes(self):
        """« 1 matin, 0,5 soir », ou rien si les prises ne sont pas détaillées."""
        return ', '.join(f"{format_amount(getattr(self, name))} {label}"
                         for name, label in self.MOMENTS if getattr(self, name))

    @property
    def posology(self):
        """Posologie en clair : « Comp. : 1 matin, 1 soir », sinon « 1 Comp. / Jour »."""
        if self.intakes:
            text = f"{self.get_form_display()} : {self.intakes}"
            hidden = ('', '---', 'jour')  # « / Semaine » reste toujours écrit
        else:
            text = f"{format_amount(self.dosage)} {self.get_form_display()}"
            hidden = ('', '---')
        return text if self.frequency in hidden else f"{text} / {self.get_frequency_display()}"

    @property
    def duration(self):
        return '' if self.quantity == '---' else self.get_quantity_display()

    def copied_values(self):
        return {name: getattr(self, name) for name in self.COPIED_FIELDS}


def format_amount(value):
    """Decimal('1.0') → « 1 », Decimal('0.5') → « 0,5 »"""
    return f"{Decimal(str(value)).normalize():f}".replace('.', ',')


class PrescriptionItem(PrescriptionLine):
    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name='items')

    def __str__(self):
        return f"{self.medicine.Nom} - {self.frequency}"


class PrescriptionTemplate(models.Model):
    """Ordonnance type, commune aux médecins du cabinet. Chacun met en favori celles qu'il utilise."""
    name = models.CharField("nom du modèle", max_length=100)
    condition = models.CharField("maladie", max_length=100, blank=True)
    is_special = models.BooleanField("traitement au long cours", default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    favorite_of = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='favorite_prescription_templates')

    class Meta:
        ordering = ['condition', 'name']
        verbose_name = "modèle d'ordonnance"
        verbose_name_plural = "modèles d'ordonnance"

    def __str__(self):
        return f"{self.condition} : {self.name}" if self.condition else self.name


class PrescriptionTemplateItem(PrescriptionLine):
    template = models.ForeignKey(PrescriptionTemplate, on_delete=models.CASCADE, related_name='items')


class SafetyRule(models.Model):
    """Interaction ou contre-indication, chargée depuis une base officielle ou sous licence.

    L'application n'en fournit aucune : sans base, la page d'ordonnance dit que rien n'est vérifié.
    """
    KIND_CHOICES = [('interaction', 'Interaction'), ('contraindication', 'Contre-indication')]
    LEVEL_CHOICES = [
        ('contraindicated', 'Contre-indiqué'),
        ('avoid', 'Déconseillé'),
        ('caution', 'Précaution'),
    ]
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    dci = models.CharField("DCI", max_length=255)
    other = models.CharField(
        "autre DCI ou code CIM-10", max_length=255, help_text="Début du code pour une contre-indication, par exemple J45.")
    level = models.CharField("niveau", max_length=20, choices=LEVEL_CHOICES)
    message = models.TextField("message")
    source = models.CharField("source", max_length=255)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'règle de sécurité'
        verbose_name_plural = 'règles de sécurité'

    def __str__(self):
        return f"{self.get_level_display()} : {self.dci} et {self.other}"


class PrintPosition(models.Model):
    field_name = models.CharField(max_length=100, unique=True)  # e.g., "patient_name"
    x_position = models.IntegerField(default=0)
    y_position = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.field_name} ({self.x_position}, {self.y_position})"
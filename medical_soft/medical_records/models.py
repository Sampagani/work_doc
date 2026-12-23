from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.conf import settings
from simple_history.models import HistoricalRecords
import uuid
from datetime import date, timedelta

from .validators import validate_medical_file

class Patient(models.Model):
    GENDER_CHOICES = [
        ('male', 'Homme'),
        ('female', 'Femme'),
        ('other', 'Autre'),
    ]
    legacy_uuid = models.CharField(
        max_length=36, 
        blank=True, 
        null=True, 
        unique=True, 
        verbose_name="Identifiant de l'ancien logiciel",
        help_text="Référence dans l'ancien logiciel. Facultatif."
    )
    first_name = models.CharField(max_length=100, verbose_name="prénom")
    last_name = models.CharField(max_length=100, verbose_name="nom")
    date_of_birth = models.DateField(verbose_name="date de naissance")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, verbose_name="sexe")
    phone_number = models.CharField(max_length=20, blank=True, null=True, verbose_name="téléphone")
    address = models.CharField(max_length=255, blank=True, null=True, verbose_name="adresse")
    profile_image = models.ImageField(upload_to='patient_images/', blank=True, null=True, verbose_name="photo")
    no_known_allergies = models.BooleanField("aucune allergie connue", default=False)
    archived_at = models.DateTimeField("archivé le", blank=True, null=True, db_index=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='archived_patients', verbose_name="archivé par")
    height = models.CharField(max_length=10, blank=True, null=True, verbose_name="Taille (cm)") 
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    def clean(self):
        if self.date_of_birth is not None and self.date_of_birth >= timezone.now().date():
            raise ValidationError("La date de naissance doit être dans le passé.")
    
    
    @property
    def age(self):
        """Calculates the patient's age based on their date of birth."""
        if self.date_of_birth:
            today = date.today()
            return today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        return None  # Return None if date_of_birth is not set

class Allergy(models.Model):
    SEVERITY_CHOICES = [
        ('unknown', 'Gravité inconnue'),
        ('mild', 'Légère'),
        ('moderate', 'Modérée'),
        ('severe', 'Grave'),
    ]
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='allergy_list')
    substance = models.CharField('substance', max_length=200)
    reaction = models.CharField('réaction', max_length=200, blank=True)
    severity = models.CharField('gravité', max_length=10, choices=SEVERITY_CHOICES, default='unknown')
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    history = HistoricalRecords()

    class Meta:
        ordering = ['substance']
        verbose_name = 'allergie'

    def __str__(self):
        return self.substance


class WaitingList(models.Model):
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name='waiting_list_entry')
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.patient.first_name} {self.patient.last_name}"
    
    class Meta:
        ordering = ['added_at']

class MedicalHistory(models.Model):
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name='medical_history')
    serious_conditions = models.TextField(
        "Maladies graves à signaler", blank=True, null=True,
        help_text="Affichées dans le bandeau rouge sur toutes les pages du patient.")
    past_illnesses = models.TextField(blank=True, null=True, verbose_name="maladies passées")
    surgeries = models.TextField(blank=True, null=True, verbose_name="chirurgies")
    allergies = models.TextField(blank=True, null=True, verbose_name="allergies")
    vaccinations = models.TextField(blank=True, null=True, verbose_name="vaccinations")
    family_history = models.TextField(blank=True, null=True, verbose_name="antécédents familiaux")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"Medical History for {self.patient}"
    

class Consultation(models.Model):
    CONSULTATION_TYPE_CHOICES = [
        ('general', 'Générale'),
        ('specialist', 'Spécialiste'),
        ('follow_up', 'Suivi'),
    ]
    CONSULTATION_STATUS_CHOICES = [
        ('scheduled', 'Prévue'),
        ('in_progress','En cours'),
        ('completed', 'Terminée'),
        ('cancelled', 'Annulée'),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='patient_consultations')
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='doctor_consultations')
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(blank=True, null=True)
    type = models.CharField(max_length=20, choices=CONSULTATION_TYPE_CHOICES, default='general')
    status = models.CharField(max_length=20, choices=CONSULTATION_STATUS_CHOICES, default='scheduled')
    
    # Vitals
    blood_pressure = models.CharField(max_length=20, blank=True, null=True, verbose_name="tension")
    temperature = models.CharField(max_length=10, blank=True, null=True, verbose_name="température")
    heart_rate = models.IntegerField(blank=True, null=True, verbose_name="fréquence cardiaque")
    weight = models.CharField(max_length=10, blank=True, null=True, verbose_name="poids")
    
    # Examination
    chief_complaint = models.TextField(blank=True, null=True, verbose_name="motif de consultation")
    physical_examination = models.TextField(blank=True, null=True, verbose_name="examen physique")
    clinical_notes = models.TextField(blank=True, null=True, verbose_name="notes cliniques")
    diagnosis = models.TextField(blank=True, null=True, verbose_name="diagnostic")

    def __str__(self):
        return f"Consultation for {self.patient} on {self.started_at}"

class VitalThreshold(models.Model):
    """Limites d'une constante chez l'adulte, réglées par le médecin dans /admin."""
    VITAL_CHOICES = [
        ('systolic', 'Tension : systolique (mmHg)'),
        ('diastolic', 'Tension : diastolique (mmHg)'),
        ('temperature', 'Température (°C)'),
        ('heart_rate', 'Fréquence cardiaque (/min)'),
        ('weight', 'Poids (kg)'),
    ]
    vital = models.CharField('constante', max_length=20, choices=VITAL_CHOICES, unique=True)
    minimum = models.DecimalField(
        'refusé en dessous de', max_digits=5, decimal_places=1, help_text="Valeur impossible, erreur de saisie.")
    low = models.DecimalField(
        'signalé en dessous de', max_digits=5, decimal_places=1, blank=True, null=True)
    high = models.DecimalField(
        'signalé à partir de', max_digits=5, decimal_places=1, blank=True, null=True)
    maximum = models.DecimalField(
        'refusé au-dessus de', max_digits=5, decimal_places=1, help_text="Valeur impossible, erreur de saisie.")

    class Meta:
        verbose_name = 'seuil de constante'
        verbose_name_plural = 'seuils des constantes'

    def __str__(self):
        return self.get_vital_display()

    def clean(self):
        limits = [v for v in (self.minimum, self.low, self.high, self.maximum) if v is not None]
        if limits != sorted(limits):
            raise ValidationError("Les limites doivent aller de la plus basse à la plus haute.")


class MedicalAct(models.Model):
    name = models.CharField(max_length=200, verbose_name="nom")
    description = models.TextField(blank=True, null=True, verbose_name="description")
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name="prix")  # Adding price field

    def __str__(self):
        return self.name

class ConsultationAct(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE)
    medical_act = models.ForeignKey(MedicalAct, on_delete=models.CASCADE, verbose_name="acte médical")
    performed_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name="prix")

    def __str__(self):
        return f"{self.medical_act.name} during {self.consultation}"

class MedicalTest(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.name

class TestOrder(models.Model):
    TEST_STATUS_CHOICES = [
        ('ordered', 'Demandée'),
        ('in_progress', 'En cours'),
        ('completed', 'Terminée'),
        ('cancelled', 'Annulée'),
    ]
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE,related_name='test_orders')
    test = models.ForeignKey(MedicalTest, on_delete=models.CASCADE)
    ordered_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=TEST_STATUS_CHOICES, default='ordered')
    results = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.test.name} for {self.consultation}"

class Medicine(models.Model):
    Nom = models.CharField(max_length=255,  blank=True, null=True)
    Dci = models.CharField(max_length=255, blank=True, null=True, verbose_name="DCI")
    Classe_therapeutique = models.CharField(max_length=255, blank=True, null=True, verbose_name="classe thérapeutique")
    Classe_pharmacologique = models.CharField(max_length=255, blank=True, null=True, verbose_name="classe pharmacologique")
    Dosage = models.CharField(max_length=255, blank=True, null=True)
    Princeps = models.CharField(max_length=255, blank=True, null=True)
    Conditionnement = models.CharField(max_length=255, blank=True, null=True)
    # N_denregistrement = models.CharField(max_length=255, blank=True, null=True)
    Laboratoire = models.CharField(max_length=255, blank=True, null=True)
    Fome_galenique = models.CharField(max_length=255, blank=True, null=True, verbose_name="forme galénique")
    # Liste = models.CharField(max_length=255, blank=True, null=True)
    Prix = models.CharField(max_length=255, blank=True, null=True)
    # PDF_Link = models.URLField(blank=True, null=True)
    # Image_Link = models.URLField(blank=True, null=True)
    Type = models.CharField(max_length=255, blank=True, null=True)
    # Pays = models.CharField(max_length=255, blank=True, null=True)
    Remboursable = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return self.Nom
    
class ECG(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='ecgs', null=True, blank=True)
    ecg_pdf = models.FileField(upload_to='ecg_pdfs/', blank=True, null=True, validators=[validate_medical_file])
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"ECG for {self.consultation}" if self.consultation else "ECG (No Consultation)"


class ConsultationFile(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='files')
    file = models.FileField(upload_to='consultation_files/', validators=[validate_medical_file])
    description = models.TextField(blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"File for {self.consultation} - {self.file.name}"
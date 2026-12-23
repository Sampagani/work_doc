from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.conf import settings
from simple_history.models import HistoricalRecords
import uuid
from datetime import date, timedelta

class Patient(models.Model):
    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
    ]
    legacy_uuid = models.CharField(
        max_length=36, 
        blank=True, 
        null=True, 
        unique=True, 
        verbose_name="Legacy System ID",
        help_text="Reference UUID from the old system. Can be left blank."
    )
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, null=True)
    profile_image = models.ImageField(upload_to='patient_images/', blank=True, null=True)
    height = models.CharField(max_length=10, blank=True, null=True, verbose_name="Height (cm)") 
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    def clean(self):
        if self.date_of_birth is not None and self.date_of_birth >= timezone.now().date():
            raise ValidationError("Date of birth must be in the past.")
    
    
    @property
    def age(self):
        """Calculates the patient's age based on their date of birth."""
        if self.date_of_birth:
            today = date.today()
            return today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        return None  # Return None if date_of_birth is not set

class WaitingList(models.Model):
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name='waiting_list_entry')
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.patient.first_name} {self.patient.last_name}"
    
    class Meta:
        ordering = ['added_at']

class MedicalHistory(models.Model):
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name='medical_history')
    past_illnesses = models.TextField(blank=True, null=True)
    surgeries = models.TextField(blank=True, null=True)
    allergies = models.TextField(blank=True, null=True)
    vaccinations = models.TextField(blank=True, null=True)
    family_history = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"Medical History for {self.patient}"
    

class Consultation(models.Model):
    CONSULTATION_TYPE_CHOICES = [
        ('general', 'General'),
        ('specialist', 'Specialist'),
        ('follow_up', 'Follow-up'),
    ]
    CONSULTATION_STATUS_CHOICES = [
        ('scheduled', 'Scheduled'),
        ('in_progress','In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='patient_consultations')
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='doctor_consultations')
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(blank=True, null=True)
    type = models.CharField(max_length=20, choices=CONSULTATION_TYPE_CHOICES, default='general')
    status = models.CharField(max_length=20, choices=CONSULTATION_STATUS_CHOICES, default='scheduled')
    
    # Vitals
    blood_pressure = models.CharField(max_length=20, blank=True, null=True)
    temperature = models.CharField(max_length=10, blank=True, null=True)
    heart_rate = models.IntegerField(blank=True, null=True)
    weight = models.CharField(max_length=10, blank=True, null=True)
    
    # Examination
    chief_complaint = models.TextField(blank=True, null=True)
    physical_examination = models.TextField(blank=True, null=True)
    clinical_notes = models.TextField(blank=True, null=True)
    diagnosis = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Consultation for {self.patient} on {self.started_at}"

class MedicalAct(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)  # Adding price field

    def __str__(self):
        return self.name

class ConsultationAct(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE)
    medical_act = models.ForeignKey(MedicalAct, on_delete=models.CASCADE)
    performed_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)

    def __str__(self):
        return f"{self.medical_act.name} during {self.consultation}"

class MedicalTest(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.name

class TestOrder(models.Model):
    TEST_STATUS_CHOICES = [
        ('ordered', 'Ordered'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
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
    Dci = models.CharField(max_length=255, blank=True, null=True)
    Classe_therapeutique = models.CharField(max_length=255, blank=True, null=True)
    Classe_pharmacologique = models.CharField(max_length=255, blank=True, null=True)
    Dosage = models.CharField(max_length=255, blank=True, null=True)
    Princeps = models.CharField(max_length=255, blank=True, null=True)
    Conditionnement = models.CharField(max_length=255, blank=True, null=True)
    # N_denregistrement = models.CharField(max_length=255, blank=True, null=True)
    Laboratoire = models.CharField(max_length=255, blank=True, null=True)
    Fome_galenique = models.CharField(max_length=255, blank=True, null=True)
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
    ecg_pdf = models.FileField(upload_to='ecg_pdfs/', blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"ECG for {self.consultation}" if self.consultation else "ECG (No Consultation)"


class ConsultationFile(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='files')
    file = models.FileField(upload_to='consultation_files/')
    description = models.TextField(blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"File for {self.consultation} - {self.file.name}"
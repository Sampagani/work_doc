from django.db import models
from django.conf import settings
from medical_records.models import Patient, Consultation

class OrientationLetter(models.Model):
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orientation_letters')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='orientation_letters')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='orientation_letters')
    referral_date = models.DateField(auto_now_add=True)
    patient_age = models.IntegerField(blank=True, null=True, verbose_name="âge du patient")  # Add patient_age field
    atcds = models.TextField(blank=True, null=True, verbose_name="Antécédents")  # Add ATCDs field
    motif = models.TextField(blank=True, null=True, verbose_name="Motif", default="Motif d'orientation")  # Add ATCDs field
    object_of_orientation = models.TextField(verbose_name="Objet de l'orientation", default="À préciser") # Add object_of_orientation field
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Orientation Letter for {self.patient} on {self.referral_date}"

    class Meta:
        ordering = ['-referral_date']


class MedicalCertificate(models.Model):
    CERTIFICATE_TYPE_CHOICES = [
        ('general', 'Certificat médical général'),
        ('sick_leave', 'Arrêt de travail'),
        ('chronic_illness', 'Maladie chronique'),
        ('good_heart', 'Bonne santé cardiaque'),
        ('no_contraindication', 'Absence de contre-indication'),
        ('return_work', 'Reprise du travail'),
    ]

    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='medical_certificates')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='medical_certificates')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='medical_certificates')
    certificate_date = models.DateField(auto_now_add=True)
    certificate_type = models.CharField(max_length=20, choices=CERTIFICATE_TYPE_CHOICES, default='general', verbose_name="type de certificat")

    # Common Fields
    diagnosis = models.TextField(blank=True, null=True, verbose_name="diagnostic")
    notes = models.TextField(blank=True, null=True)

    # Sick Leave Specific Fields
    sick_leave_start_date = models.DateField(blank=True, null=True, verbose_name="Date de début ou de reprise")
    sick_leave_end_date = models.DateField(blank=True, null=True, verbose_name="Date de fin")
    sick_leave_reason = models.TextField(blank=True, null=True, verbose_name="Motif de l'arrêt")

    # Chronic Illness Specific Fields
    chronic_illness_pathology = models.TextField(blank=True, null=True, verbose_name="Maladie chronique")
    chronic_illness_treatments = models.TextField(blank=True, null=True, verbose_name="Traitements")
    # Chronic Illness Specific Fields
    number_of_day = models.IntegerField(blank=True, null=True, verbose_name="Nombre de jours")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
    # Calculate number_of_day if both dates are provided
        if self.sick_leave_start_date and self.sick_leave_end_date:
            delta = self.sick_leave_end_date - self.sick_leave_start_date
            self.number_of_day = delta.days + 1  # +1 to include both start and end dates
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_certificate_type_display()} for {self.patient} on {self.certificate_date}"

    class Meta:
        ordering = ['-certificate_date']

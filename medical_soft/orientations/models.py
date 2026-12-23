from django.db import models
from django.conf import settings
from medical_records.models import Patient, Consultation

class OrientationLetter(models.Model):
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orientation_letters')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='orientation_letters')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='orientation_letters')
    referral_date = models.DateField(auto_now_add=True)
    patient_age = models.IntegerField(blank=True, null=True)  # Add patient_age field
    atcds = models.TextField(blank=True, null=True, verbose_name="ATCDs")  # Add ATCDs field
    motif = models.TextField(blank=True, null=True, verbose_name="Motif", default="Motif d'orientation")  # Add ATCDs field
    object_of_orientation = models.TextField(verbose_name="Object of Orientation", default="To be determined") # Add object_of_orientation field
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Orientation Letter for {self.patient} on {self.referral_date}"

    class Meta:
        ordering = ['-referral_date']


class MedicalCertificate(models.Model):
    CERTIFICATE_TYPE_CHOICES = [
        ('general', 'General Medical Certificate'),
        ('sick_leave', 'Sick Leave Certificate'),
        ('chronic_illness', 'Chronic Illness Certificate'),
        ('good_heart', 'Certificate of good heart health'),
        ('no_contraindication', 'Certificate of no contraindication'),
        ('return_work', 'Return to work'),
    ]

    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='medical_certificates')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='medical_certificates')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='medical_certificates')
    certificate_date = models.DateField(auto_now_add=True)
    certificate_type = models.CharField(max_length=20, choices=CERTIFICATE_TYPE_CHOICES, default='general')

    # Common Fields
    diagnosis = models.TextField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    # Sick Leave Specific Fields
    sick_leave_start_date = models.DateField(blank=True, null=True, verbose_name="Sick Leave Start Date")
    sick_leave_end_date = models.DateField(blank=True, null=True, verbose_name="Sick Leave End Date")
    sick_leave_reason = models.TextField(blank=True, null=True, verbose_name="Sick Leave Reason")

    # Chronic Illness Specific Fields
    chronic_illness_pathology = models.TextField(blank=True, null=True, verbose_name="Chronic Illness Pathology")
    chronic_illness_treatments = models.TextField(blank=True, null=True, verbose_name="Chronic Illness Treatments")
    # Chronic Illness Specific Fields
    number_of_day = models.IntegerField(blank=True, null=True, verbose_name="Number of Days")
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

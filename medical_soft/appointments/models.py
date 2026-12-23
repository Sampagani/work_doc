# appointments/models.py
from django.db import models
from medical_records.models import Patient
from django.utils import timezone
from django.core.exceptions import ValidationError

class Appointment(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Prévu'),
        ('completed', 'Terminé'),
        ('missed', 'Manqué'),
        ('cancelled', 'Annulé'),
    ]
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='appointments')
    date = models.DateField()
    start_time = models.TimeField(verbose_name="heure de début")
    end_time = models.TimeField(verbose_name="heure de fin")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled', verbose_name="statut")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Appointment for {self.patient} on {self.date} at {self.start_time}"
    
    def clean(self):
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValidationError("L'heure de début doit être avant l'heure de fin.")
        # Un rendez-vous passé reste modifiable tant que sa date ne change pas.
        date_changed = not Appointment.objects.filter(pk=self.pk, date=self.date).exists()
        if self.date and date_changed and self.date < timezone.localdate():
            raise ValidationError("Choisissez une date à venir.")
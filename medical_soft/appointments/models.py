# appointments/models.py
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from medical_records.models import ContactLog, Patient

MINUTES = [MinValueValidator(5), MaxValueValidator(480)]


class Room(models.Model):
    name = models.CharField("nom", max_length=100, unique=True)
    active = models.BooleanField("utilisée", default=True)

    class Meta:
        ordering = ['name']
        verbose_name = "salle"

    def __str__(self):
        return self.name


class AppointmentType(models.Model):
    """Motif de rendez-vous, avec sa durée."""
    name = models.CharField("motif", max_length=100, unique=True)
    minutes = models.PositiveSmallIntegerField("durée (minutes)", default=20, validators=MINUTES)
    active = models.BooleanField("utilisé", default=True)

    class Meta:
        ordering = ['name']
        verbose_name = "type de rendez-vous"
        verbose_name_plural = "types de rendez-vous"

    def __str__(self):
        return f"{self.name} ({self.minutes} min)"


class DoctorSchedule(models.Model):
    """Horaires d'un médecin. Sans cette fiche, il suit les horaires du cabinet."""
    doctor = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='schedule')
    minutes = models.PositiveSmallIntegerField(
        "durée d'une consultation (minutes)", blank=True, null=True, validators=MINUTES,
        help_text="Vide : durée réglée pour le cabinet.")
    # {"0": [["09:00", "12:00"], ["14:00", "17:00"]], …} ; 0 = lundi. Un jour absent n'est pas travaillé.
    hours = models.JSONField(default=dict, blank=True)


class DoctorLeave(models.Model):
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='leaves')
    first_day = models.DateField("premier jour")
    last_day = models.DateField("dernier jour")
    reason = models.CharField("motif", max_length=100, blank=True)

    class Meta:
        ordering = ['first_day']

    def clean(self):
        if self.first_day and self.last_day and self.last_day < self.first_day:
            raise ValidationError({'last_day': "Le dernier jour doit suivre le premier."})


class Appointment(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Prévu'),
        ('confirmed', 'Confirmé'),
        ('arrived', 'Arrivé'),
        ('in_consultation', 'En consultation'),
        ('completed', 'Terminé'),
        ('missed', 'Manqué'),
        ('cancelled', 'Annulé'),
    ]
    EXPECTED = ('scheduled', 'confirmed')  # le patient n'est pas encore venu
    ACTIVE = EXPECTED + ('arrived', 'in_consultation')  # le créneau est occupé
    STATUS_COLORS = {
        'scheduled': 'bg-info text-dark', 'confirmed': 'bg-primary', 'arrived': 'bg-warning text-dark',
        'in_consultation': 'bg-dark', 'completed': 'bg-success', 'missed': 'bg-danger', 'cancelled': 'bg-secondary',
    }
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='appointments')
    doctor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='doctor_appointments', verbose_name="médecin")
    room = models.ForeignKey(
        Room, on_delete=models.SET_NULL, blank=True, null=True, related_name='appointments', verbose_name="salle")
    kind = models.ForeignKey(
        AppointmentType, on_delete=models.SET_NULL, blank=True, null=True, related_name='appointments',
        verbose_name="motif")
    date = models.DateField(db_index=True)
    start_time = models.TimeField(verbose_name="heure de début")
    end_time = models.TimeField(verbose_name="heure de fin")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled', verbose_name="statut")
    # Rendez-vous répétés : même numéro de série.
    series = models.UUIDField(blank=True, null=True, db_index=True, editable=False)
    rescheduled_from = models.ForeignKey(
        'self', on_delete=models.SET_NULL, blank=True, null=True, related_name='rescheduled_to', editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Rendez-vous de {self.patient} le {self.date:%d/%m/%Y} à {self.start_time:%H:%M}"

    @property
    def color(self):
        return self.STATUS_COLORS.get(self.status, 'bg-secondary')

    @property
    def can_move(self):
        return self.status in self.EXPECTED

    def clean(self):
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValidationError("L'heure de début doit être avant l'heure de fin.")
        # Un rendez-vous passé reste modifiable tant que sa date ne change pas.
        date_changed = not Appointment.objects.filter(pk=self.pk, date=self.date).exists()
        if self.date and date_changed and self.date < timezone.localdate():
            raise ValidationError("Choisissez une date à venir.")


class MissedReminder(ContactLog):
    """Relance d'un patient qui n'est pas venu."""
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='reminders')

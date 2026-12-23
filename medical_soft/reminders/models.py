import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from appointments.models import Appointment

DEFAULT_TEXT = "Rappel : vous avez rendez-vous le {date} à {heure}. {cabinet} {telephone}"
FIELDS = ('date', 'heure', 'cabinet', 'telephone')


def fill_text(text, values):
    for name in FIELDS:
        text = text.replace('{%s}' % name, values[name])
    return ' '.join(text.split())


def validate_text(text):
    if '{' in fill_text(text, dict.fromkeys(FIELDS, '')):
        raise ValidationError("Seuls {date}, {heure}, {cabinet} et {telephone} sont remplacés.")
    if '{date}' not in text or '{heure}' not in text:
        raise ValidationError("Le message doit contenir {date} et {heure}.")


class ReminderSettings(models.Model):
    """Une seule ligne, lue avec ReminderSettings.load()."""
    automatic = models.BooleanField(
        "envoyer les rappels automatiquement", default=False,
        help_text="Seulement aux patients qui ont accepté. Demande un fournisseur réglé dans le fichier .env.")
    channel = models.CharField(
        "envoyer par", max_length=10, choices=[('sms', 'SMS'), ('whatsapp', 'WhatsApp')], default='sms')
    days_before = models.PositiveSmallIntegerField(
        "jours avant le rendez-vous", default=1, validators=[MinValueValidator(1), MaxValueValidator(7)])
    hour = models.TimeField("à partir de", default=datetime.time(10, 0))
    country_code = models.CharField(
        "indicatif du pays", max_length=4, default='213', validators=[RegexValidator(r'^[1-9]\d{0,3}$', "Par exemple 213.")],
        help_text="Ajouté aux numéros qui commencent par 0.")
    text = models.CharField(
        "message", max_length=300, default=DEFAULT_TEXT, validators=[validate_text],
        help_text="{date}, {heure}, {cabinet} et {telephone} sont remplacés. N'écrivez rien sur la santé : "
                  "quelqu'un d'autre peut lire ce message.")

    class Meta:
        verbose_name = 'réglages des rappels'
        verbose_name_plural = 'réglages des rappels'

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


class Reminder(models.Model):
    """Rappel d'un rendez-vous. Un rendez-vous déplacé peut être rappelé de nouveau."""
    CHANNEL_CHOICES = [('sms', 'SMS'), ('whatsapp', 'WhatsApp'), ('phone', 'Téléphone')]
    STATUS_CHOICES = [
        ('sending', 'Envoi en cours'),
        ('sent', 'Remis au fournisseur'),
        ('manual', 'Fait par le cabinet'),
        ('failed', 'Échec'),
        ('unknown', 'À vérifier'),  # pas de réponse : peut-être parti, donc jamais renvoyé tout seul
    ]
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='patient_reminders')
    day = models.DateField()
    time = models.TimeField()
    channel = models.CharField('moyen', max_length=10, choices=CHANNEL_CHOICES)
    status = models.CharField('état', max_length=10, choices=STATUS_CHOICES)
    phone = models.CharField('numéro', max_length=20, blank=True)
    text = models.CharField('message', max_length=500, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=255, blank=True)
    provider_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [models.UniqueConstraint(fields=['appointment', 'day', 'time'], name='one_reminder_per_slot')]
        verbose_name = 'rappel'
        verbose_name_plural = 'rappels'

    @property
    def is_done(self):
        return self.status in ('sent', 'manual')

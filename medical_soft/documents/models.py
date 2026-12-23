"""Impressions des documents (codes, duplicatas) et consentements des patients."""
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

from medical_records.models import Patient
from medical_records.validators import validate_medical_file

# Sans I, L, O, U, 0 ni 1 : le code se dicte au téléphone sans erreur.
CODE_LETTERS = 'ABCDEFGHJKMNPQRSTVWXYZ23456789'


def new_code():
    """12 signes au hasard, par exemple « K7QF-2MXA-9RTD » : impossible à deviner."""
    return '-'.join(''.join(secrets.choice(CODE_LETTERS) for _ in range(4)) for _ in range(3))


class IssuedDocument(models.Model):
    """Document imprimé au moins une fois. Son code permet d'en vérifier l'origine."""
    KIND_CHOICES = [
        ('prescription', 'Ordonnance'),
        ('analysis', "Demande d'analyses ou d'imagerie"),
        ('letter', "Lettre d'orientation"),
        ('certificate', 'Certificat médical'),
        ('summary', 'Résumé de dossier'),
        ('consent', 'Consentement'),
    ]
    kind = models.CharField('type', max_length=15, choices=KIND_CHOICES)
    record_id = models.PositiveBigIntegerField()
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='issued_documents')
    code = models.CharField('code de vérification', max_length=14, unique=True, default=new_code, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['kind', 'record_id'], name='one_code_per_document')]

    def __str__(self):
        return f"{self.get_kind_display()} {self.code}"


class DocumentPrint(models.Model):
    """Une impression. La première est l'original, les suivantes sont des duplicatas."""
    document = models.ForeignKey(IssuedDocument, on_delete=models.CASCADE, related_name='prints')
    copy_number = models.PositiveIntegerField(default=1)
    printed_at = models.DateTimeField(auto_now_add=True)
    printed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    options = models.JSONField(default=dict)

    class Meta:
        ordering = ['copy_number']
        constraints = [models.UniqueConstraint(fields=['document', 'copy_number'], name='one_print_per_copy_number')]


class Consent(models.Model):
    """Consentement du patient. Une décision n'est jamais effacée : elle peut seulement être retirée."""
    SUBJECT_CHOICES = [
        ('data', 'Données de santé dans le dossier informatisé'),
        ('sharing', "Transmission d'informations à un confrère"),
        ('reminder', 'Rappels par téléphone, SMS ou WhatsApp'),
        ('procedure', 'Acte ou examen'),
        ('other', 'Autre'),
    ]
    DECISION_CHOICES = [('', 'En attente'), ('granted', 'Accepté'), ('refused', 'Refusé')]
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='consents')
    subject = models.CharField('sujet', max_length=10, choices=SUBJECT_CHOICES, default='data')
    text = models.TextField('texte présenté au patient', max_length=5000)
    decision = models.CharField('décision', max_length=10, choices=DECISION_CHOICES, blank=True, default='')
    decided_on = models.DateField('date de la décision', blank=True, null=True)
    signed_file = models.FileField(
        'document signé', upload_to='consents/', blank=True, validators=[validate_medical_file])
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
        verbose_name='enregistré par')
    withdrawn_on = models.DateField('retiré le', blank=True, null=True)
    withdrawn_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['-created_at', '-pk']
        verbose_name = 'consentement'
        verbose_name_plural = 'consentements'

    def __str__(self):
        return f"{self.get_subject_display()} : {self.state_label.lower()}"

    @property
    def state(self):
        return 'withdrawn' if self.withdrawn_on else self.decision or 'pending'

    @property
    def state_label(self):
        return 'Retiré' if self.withdrawn_on else self.get_decision_display()

    @property
    def is_valid(self):
        return self.state == 'granted'

    @property
    def day(self):
        return self.withdrawn_on or self.decided_on or timezone.localtime(self.created_at).date()

from django.conf import settings
from django.db import models

from analyses.models import AnalysesTest, MedicalTest


class LabCode(models.Model):
    """À quelle analyse du catalogue correspond un code du laboratoire. Rempli au premier rattachement."""
    laboratory = models.CharField('laboratoire', max_length=100, blank=True)
    code = models.CharField('code', max_length=200)
    label = models.CharField('nom donné par le laboratoire', max_length=255, blank=True)
    medical_test = models.ForeignKey(
        MedicalTest, on_delete=models.CASCADE, related_name='lab_codes', verbose_name='analyse du catalogue')

    class Meta:
        ordering = ['laboratory', 'label']
        constraints = [models.UniqueConstraint(fields=['laboratory', 'code'], name='one_test_per_lab_code')]
        verbose_name = 'code de laboratoire'
        verbose_name_plural = 'codes de laboratoire'


class LabMessage(models.Model):
    """Compte rendu reçu. Le fichier d'origine est gardé : il fait foi en cas de doute."""
    STATUS_CHOICES = [('pending', 'À rattacher'), ('attached', 'Rattaché'), ('rejected', 'Écarté')]
    received_at = models.DateTimeField('reçu le', auto_now_add=True, db_index=True)
    source = models.CharField('fichier', max_length=255, blank=True)
    laboratory = models.CharField('laboratoire', max_length=100, blank=True)
    kind = models.CharField(max_length=5, choices=[('hl7', 'HL7'), ('fhir', 'FHIR')])
    position = models.PositiveIntegerField(default=0)
    digest = models.CharField(max_length=64)
    file = models.FileField(upload_to='lab_messages/')
    patient_label = models.CharField('patient annoncé', max_length=255, blank=True)
    has_critical = models.BooleanField(default=False)
    status = models.CharField('état', max_length=10, choices=STATUS_CHOICES, default='pending', db_index=True)
    reason = models.CharField("pourquoi il n'est pas rattaché seul", max_length=255, blank=True)
    order = models.ForeignKey(
        AnalysesTest, on_delete=models.SET_NULL, null=True, blank=True, related_name='lab_messages', verbose_name='demande')
    automatic = models.BooleanField(default=False)
    comments = models.TextField('remarques du laboratoire', blank=True)
    handled_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['-has_critical', 'received_at', 'pk']
        constraints = [models.UniqueConstraint(fields=['digest', 'position'], name='lab_message_once')]
        verbose_name = 'compte rendu reçu'
        verbose_name_plural = 'comptes rendus reçus'

    def report(self):
        from .messages import read_one
        with self.file.open('rb') as file:
            return read_one(self.kind, file.read(), self.position)

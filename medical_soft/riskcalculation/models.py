from django.conf import settings
from django.db import models

from medical_records.models import Consultation, Patient


class RiskAssessment(models.Model):
    """Résultat d'un calcul, gardé dans le dossier avec les valeurs qui ont servi."""
    KIND_CHOICES = [
        ('score2', 'SCORE2'),
        ('score2_diabetes', 'SCORE2-Diabetes'),
        ('cha2ds2_vasc', 'CHA₂DS₂-VASc'),
        ('has_bled', 'HAS-BLED'),
        ('egfr', 'DFG estimé (CKD-EPI 2021)'),
    ]
    UNITS = {'score2': '%', 'score2_diabetes': '%', 'egfr': 'mL/min/1,73 m²'}

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='risk_assessments')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='risk_assessments')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    result = models.DecimalField(max_digits=7, decimal_places=2)
    level = models.CharField(max_length=60, blank=True)
    inputs = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        verbose_name = 'calcul de risque'
        verbose_name_plural = 'calculs de risque'

    def __str__(self):
        return f"{self.get_kind_display()} : {self.display}"

    @property
    def display(self):
        text = f"{self.result.normalize():f}".replace('.', ',')
        return f"{text} {self.UNITS.get(self.kind, '')}".strip()

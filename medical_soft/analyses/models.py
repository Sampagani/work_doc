# analyses/models.py
from django.db import models
from django.conf import settings
from medical_records.models import Patient, Consultation
from simple_history.models import HistoricalRecords
# from simple_history.models import HistoricalRecords # Removed import

class MedicalTest(models.Model):
    name_en = models.CharField(max_length=255, blank=True, null=True, verbose_name="Test Name (English)")
    name_fr = models.CharField(max_length=255, verbose_name="Test Name (French)")
    normal_range = models.CharField(max_length=255, blank=True, null=True, verbose_name="Normal Range")
    en_premier = models.BooleanField(default=False, verbose_name=" En premier")

    def __str__(self):
        return f"{self.name_en} / {self.name_fr}"

class AnalysesTest(models.Model):
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='analyses_tests')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='analyses_tests')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='analyses_tests')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"Analyses for {self.patient} on {self.created_at.date()}"

class MedicalTestResult(models.Model):
    analyses_test = models.ForeignKey(AnalysesTest, on_delete=models.CASCADE, related_name='test_results')
    medical_test = models.ForeignKey(MedicalTest, on_delete=models.PROTECT, related_name='test_results')
    test_result = models.CharField(max_length=255, blank=True, null=True, verbose_name="Test Result")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"Result for {self.medical_test} in {self.analyses_test}"
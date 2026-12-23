from django import forms
from .models import Prescription, PrescriptionItem
from medical_records.models import Medicine

class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = []  # We'll set the fields in the view
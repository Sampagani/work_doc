# prescriptions/forms.py
from django import forms
from .models import Prescription, PrescriptionItem

class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = []

class PrescriptionItemForm(forms.ModelForm):
    id = forms.IntegerField(widget=forms.HiddenInput(), required=False)
    medicine_search = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'medicine-search form-control',  # Added form-control
            'placeholder': 'Search medicine...',
            'data-url': '/prescriptions/api/medicines/search/'
        })
    )

    class Meta:
        model = PrescriptionItem
        fields = ['medicine', 'dosage', 'form', 'frequency', 'quantity', 'instructions']
        widgets = {
            'medicine': forms.HiddenInput(),
            'dosage': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1', 'min': '0'}),
            'form': forms.Select(attrs={'class': 'form-select'}),
            'frequency': forms.Select(attrs={'class': 'form-select'}),
            'quantity': forms.Select(attrs={'class': 'form-select'}),
            'instructions': forms.TextInput(attrs={'class': 'form-control'}),
        }
        labels = {
            'dosage': 'Dosage',
            'form': 'Form',
        }
        help_texts = { # Add help texts
            'dosage': 'Enter the dosage amount.',
            'form': 'Select the medicine form.',
        }

    field_order = ['medicine_search', 'medicine', 'dosage', 'form', 'frequency', 'quantity', 'instructions']

class DynamicPrescriptionItemForm(PrescriptionItemForm):
    """
    A dynamic version of the PrescriptionItemForm, useful when you need to
    dynamically add or remove fields.  Inherits all the fields and widgets
    from PrescriptionItemForm.
    """
    pass
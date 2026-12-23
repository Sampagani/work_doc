# prescriptions/forms.py
from django import forms
from django.utils import timezone

from .models import Prescription, PrescriptionItem, PrescriptionTemplate

class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ['treatment_until']
        widgets = {'treatment_until': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'})}

    def clean_treatment_until(self):
        until = self.cleaned_data['treatment_until']
        if until and until < timezone.localdate():
            raise forms.ValidationError("La fin du traitement ne peut pas être dans le passé.")
        return until


def _amount_input():
    # step="any" : un quart de comprimé (0,25) doit pouvoir s'écrire.
    return forms.NumberInput(attrs={'class': 'form-control amount', 'step': 'any', 'min': '0'})


class PrescriptionItemForm(forms.ModelForm):
    id = forms.IntegerField(widget=forms.HiddenInput(), required=False)
    # Affichage seulement : le médicament enregistré est celui du champ caché « medicine ».
    medicine_search = forms.CharField(required=False, widget=forms.HiddenInput())
    dosage = forms.DecimalField(
        label='Dosage', max_digits=5, decimal_places=2, min_value=0, required=False, widget=_amount_input())

    class Meta:
        model = PrescriptionItem
        fields = ['medicine', 'dosage', 'form', 'morning', 'noon', 'evening', 'bedtime',
                  'frequency', 'quantity', 'instructions']
        widgets = {
            'medicine': forms.HiddenInput(),
            'form': forms.Select(attrs={'class': 'form-select'}),
            **{name: _amount_input() for name, _ in PrescriptionItem.MOMENTS},
            'frequency': forms.Select(attrs={'class': 'form-select'}),
            'quantity': forms.Select(attrs={'class': 'form-select'}),
            'instructions': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def clean(self):
        data = super().clean()
        amounts = [data.get(name) for name, _ in PrescriptionItem.MOMENTS]
        if any(amount is not None and amount < 0 for amount in amounts):
            raise forms.ValidationError("Une prise ne peut pas être négative.")
        total = sum(amount for amount in amounts if amount)
        if total:
            data['dosage'] = total  # le total suit toujours les prises détaillées
        elif not data.get('dosage') and not self.errors.get('dosage'):
            self.add_error('dosage', "Indiquez un dosage ou les prises.")
        return data


class SaveTemplateForm(forms.ModelForm):
    class Meta:
        model = PrescriptionTemplate
        fields = ['name', 'condition']

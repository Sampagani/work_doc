# dashboard/forms.py
from django import forms
from medical_records.models import Medicine, MedicalAct  # Import MedicalAct
from analyses.models import MedicalTest

from .models import WEEKDAYS, ClinicSettings


class ClinicSettingsForm(forms.ModelForm):
    closed_weekdays = forms.TypedMultipleChoiceField(
        label='Jours fermés', choices=WEEKDAYS, coerce=int, required=False,
        widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = ClinicSettings
        fields = ['name', 'address', 'phone', 'logo', 'print_header', 'opening_time', 'closing_time',
                  'closed_weekdays', 'first_weekday', 'appointment_minutes', 'show_obstetrics']
        widgets = {
            'opening_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'closing_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }


class MedicineForm(forms.ModelForm):
    class Meta:
        model = Medicine
        fields = [
            'Nom', 'Dci', 'Classe_therapeutique', 'Classe_pharmacologique',
            'Dosage', 'Princeps', 'Conditionnement', 'Laboratoire',
            'Fome_galenique', 'Prix', 'Type', 'Remboursable'
        ]
        widgets = {
            'Nom': forms.TextInput(attrs={'class': 'form-control'}),
            'Dci': forms.TextInput(attrs={'class': 'form-control'}),
            'Classe_therapeutique': forms.TextInput(attrs={'class': 'form-control'}),
            'Classe_pharmacologique': forms.TextInput(attrs={'class': 'form-control'}),
            'Dosage': forms.TextInput(attrs={'class': 'form-control'}),
            'Princeps': forms.TextInput(attrs={'class': 'form-control'}),
            'Conditionnement': forms.TextInput(attrs={'class': 'form-control'}),
            'Laboratoire': forms.TextInput(attrs={'class': 'form-control'}),
            'Fome_galenique': forms.TextInput(attrs={'class': 'form-control'}),
            'Prix': forms.TextInput(attrs={'class': 'form-control'}),
            'Type': forms.TextInput(attrs={'class': 'form-control'}),
            'Remboursable': forms.TextInput(attrs={'class': 'form-control'}),
        }


class MedicalTestForm(forms.ModelForm):
    class Meta:
        model = MedicalTest
        fields = ['name_en', 'name_fr', 'normal_range', 'en_premier']
        widgets = {
            'name_en': forms.TextInput(attrs={'class': 'form-control'}),
            'name_fr': forms.TextInput(attrs={'class': 'form-control'}),
            'normal_range': forms.TextInput(attrs={'class': 'form-control'}),
            'en_premier': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'name_en': "Nom anglais",
            'name_fr': "Nom français",
            'normal_range': "Valeurs normales",
            'en_premier': "En premier",
        }
        help_texts = {
            'en_premier': "Cochez pour afficher cette analyse en premier dans les listes.",
        }

# New MedicalActForm
class MedicalActForm(forms.ModelForm):
    # Obligatoire : un acte sans prix empêche de facturer la consultation.
    price = forms.DecimalField(
        min_value=0, max_digits=10, decimal_places=2,
        help_text="Indiquez 0 si l'acte est gratuit.",
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
    )

    class Meta:
        model = MedicalAct
        fields = ['name', 'description', 'price']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
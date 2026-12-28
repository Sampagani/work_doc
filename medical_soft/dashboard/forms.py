# dashboard/forms.py
from django import forms
from medical_records.models import InsurerPrice, MedicalAct, Medicine
from medical_records.medicine_import import MODES
from analyses.models import MedicalTest, ReferenceRange

from documents.letterhead import WORDS, unknown_words

from .models import WEEKDAYS, ClinicSettings


class ClinicSettingsForm(forms.ModelForm):
    closed_weekdays = forms.TypedMultipleChoiceField(
        label='Jours fermés', choices=WEEKDAYS, coerce=int, required=False,
        widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = ClinicSettings
        fields = ['name', 'address', 'phone', 'paper_format', 'public_url',
                  'consent_text', 'legal_ids', 'opening_time', 'closing_time',
                  'closed_weekdays', 'first_weekday', 'appointment_minutes', 'auto_missed',
                  'show_obstetrics', 'require_two_factor']
        widgets = {
            'opening_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'closing_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }


class LetterheadForm(forms.ModelForm):
    """En-tête et pied de page de toutes les impressions."""
    MAX_LINES = {'header_left': 8, 'header_right': 8, 'footer_text': 4}

    class Meta:
        model = ClinicSettings
        fields = ['print_header', 'header_left', 'header_right', 'logo', 'logo_position', 'header_image',
                  'print_footer', 'footer_text', 'footer_image']
        widgets = {
            'header_left': forms.Textarea(attrs={'rows': 5, 'dir': 'auto'}),
            'header_right': forms.Textarea(attrs={'rows': 5, 'dir': 'auto'}),
            'footer_text': forms.Textarea(attrs={'rows': 3, 'dir': 'auto'}),
        }

    def _clean_text(self, name):
        text = self.cleaned_data[name].replace('\r\n', '\n').strip()
        unknown = unknown_words(text)
        if unknown:
            raise forms.ValidationError(
                f"Mot inconnu : {{{unknown[0]}}}. Les mots possibles sont : {', '.join(f'{{{word}}}' for word in WORDS)}.")
        if len(text.split('\n')) > self.MAX_LINES[name]:
            raise forms.ValidationError(f"{self.MAX_LINES[name]} lignes au maximum.")
        return text

    def clean_header_left(self):
        return self._clean_text('header_left')

    def clean_header_right(self):
        return self._clean_text('header_right')

    def clean_footer_text(self):
        return self._clean_text('footer_text')


class MedicineForm(forms.ModelForm):
    class Meta:
        model = Medicine
        fields = [
            'Nom', 'Dci', 'Classe_therapeutique', 'Classe_pharmacologique',
            'Dosage', 'Princeps', 'Conditionnement', 'Laboratoire',
            'Fome_galenique', 'Prix', 'Type', 'Remboursable', 'registration_number']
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
            'registration_number': forms.TextInput(attrs={'class': 'form-control'}),
        }


class MedicalTestForm(forms.ModelForm):
    class Meta:
        model = MedicalTest
        fields = ['name_fr', 'name_en', 'category', 'unit', 'normal_range', 'role', 'en_premier']
        help_texts = {
            'en_premier': "Cochez pour afficher cette analyse en premier dans les listes.",
        }


ReferenceRangeFormSet = forms.inlineformset_factory(
    MedicalTest, ReferenceRange, extra=2,
    fields=['sex', 'age_min', 'age_max', 'critical_low', 'low', 'high', 'critical_high'],
    widgets={
        'sex': forms.Select(attrs={'class': 'form-select'}),
        **{name: forms.NumberInput(attrs={'class': 'form-control', 'step': 'any'}) for name in (
            'age_min', 'age_max', 'critical_low', 'low', 'high', 'critical_high')},
    })


class MedicineImportForm(forms.Form):
    file = forms.FileField(label="Fichier CSV")
    mode = forms.ChoiceField(label="Contenu du fichier", choices=MODES)
    dry_run = forms.BooleanField(
        label="Essai : compter sans rien enregistrer", required=False, initial=True)


class SafetyImportForm(forms.Form):
    file = forms.FileField(label="Fichier CSV")
    source = forms.CharField(
        label="Source de la base", max_length=255,
        help_text="Nom, version et date. Affichée sur la page d'ordonnance.")


class MedicalActForm(forms.ModelForm):
    # Obligatoire : un acte sans prix empêche de facturer la consultation.
    price = forms.DecimalField(
        label="Prix (DA)", min_value=0, max_digits=10, decimal_places=2,
        help_text="Indiquez 0 si l'acte est gratuit.",
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
    )

    class Meta:
        model = MedicalAct
        fields = ['name', 'category', 'duration_minutes', 'description', 'price']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }


InsurerPriceFormSet = forms.inlineformset_factory(
    MedicalAct, InsurerPrice, fields=['insurer', 'price'], extra=2,
    widgets={'insurer': forms.Select(attrs={'class': 'form-select'}),
             'price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'})})

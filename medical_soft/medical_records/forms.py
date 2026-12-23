# medical_records/forms.py
from django import forms
from django.db.models import Q
from .models import Allergy, ECG, Insurer, Patient, MedicalHistory, Consultation, ConsultationTemplate, DiagnosisCode, MedicalAct, MedicalTest, Medicine, Problem, TestOrder, ConsultationAct, Vaccination
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.conf import settings
import logging
import os
from django.core.files.base import ContentFile
import base64
import re
import uuid
from datetime import date
from io import BytesIO  # Import BytesIO
from PIL import Image, ImageOps

from .vitals import check_possible, parse_blood_pressure, parse_number, thresholds


logger = logging.getLogger(__name__)


class PatientForm(forms.ModelForm):
    captured_image_data = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = Patient
        fields = ['first_name', 'last_name', 'date_of_birth', 'gender', 'height', 'phone_number', 'address',
                  'blood_group', 'occupation', 'smoking', 'pack_years', 'emergency_contact_name',
                  'emergency_contact_phone', 'treating_doctor', 'insurer', 'insurance_number', 'coverage_rate',
                  'profile_image']
        widgets = {
            'date_of_birth': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Un organisme retiré des réglages reste valable pour les patients qui l'ont déjà.
        self.fields['insurer'].queryset = Insurer.objects.filter(
            Q(active=True) | Q(pk=self.instance.insurer_id))
        # Check if an instance is being edited
        if self.instance and self.instance.pk:
            # If date_of_birth exists, format it for the DateInput widget
            if self.instance.date_of_birth:
                self.fields['date_of_birth'].initial = self.instance.date_of_birth.strftime('%Y-%m-%d')


    def resize_image(self, source, name, size=(300, 300)):
        """Réduit une photo en gardant proportions, orientation et transparence."""
        image = Image.open(source)
        # À lire avant toute transformation : Pillow l'oublie sur les copies.
        image_format = 'PNG' if image.format == 'PNG' else 'JPEG'
        image = ImageOps.exif_transpose(image)
        if image_format == 'JPEG' and image.mode != 'RGB':
            image = image.convert('RGB')
        image.thumbnail(size, Image.LANCZOS)

        buffer = BytesIO()
        image.save(buffer, image_format, quality=85)
        extension = 'png' if image_format == 'PNG' else 'jpg'
        return ContentFile(buffer.getvalue(), name=f"{os.path.splitext(name)[0]}.{extension}")

    def save(self, commit=True):
        patient = super().save(commit=False)

        try:
            # Uniquement un nouvel envoi : la photo déjà enregistrée n'est pas retraitée.
            if 'profile_image' in self.changed_data and self.cleaned_data.get('profile_image'):
                upload = self.cleaned_data['profile_image']
                upload.seek(0)
                patient.profile_image = self.resize_image(upload, upload.name)
            elif self.cleaned_data.get('captured_image_data'):
                encoded = self.cleaned_data['captured_image_data'].split(';base64,')[1]
                patient.profile_image = self.resize_image(BytesIO(base64.b64decode(encoded)), str(uuid.uuid4()))
        except Exception as e:
            # Ni le nom du fichier ni celui du patient ne sont écrits dans la console.
            logger.warning("Photo d'un patient illisible (%s).", type(e).__name__)

        if commit:
            patient.save()
        return patient


# class PatientForm(forms.ModelForm):
#     class Meta:
#         model = Patient
#         fields = ['first_name', 'last_name', 'date_of_birth', 'gender','height', 'phone_number', 'address', 'profile_image']
#         widgets = {
#             'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
#         }
        

class KeepMissingFieldsMixin:
    """Un champ absent des données envoyées garde sa valeur : il n'est jamais effacé en silence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.is_bound:
            for name in [name for name in self.fields if self.add_prefix(name) not in self.data]:
                del self.fields[name]


class ECGForm(KeepMissingFieldsMixin, forms.ModelForm):
    LIMITS = {'rate': (20, 350), 'pr': (50, 600), 'qrs': (40, 300), 'qt': (150, 800)}

    class Meta:
        model = ECG
        fields = ['rhythm', 'rate', 'axis', 'pr', 'qrs', 'qt', 'notes']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs['class'] = 'form-select' if name in ('rhythm', 'axis') else 'form-control'
            field.label = field.label[:1].upper() + field.label[1:]

    def clean(self):
        data = super().clean()
        for name, (low, high) in self.LIMITS.items():
            if data.get(name) is not None and not low <= data[name] <= high:
                self.add_error(name, f"Valeur impossible (attendu entre {low} et {high}).")
        return data


class MedicalHistoryForm(KeepMissingFieldsMixin, forms.ModelForm):
    class Meta:
        model = MedicalHistory
        fields = ['serious_conditions', 'past_illnesses', 'surgeries', 'allergies', 'vaccinations', 'family_history',
                  'alcohol', 'physical_activity', 'diet',
                  'pregnancies', 'deliveries', 'miscarriages', 'contraception', 'obstetric_notes']
        widgets = {
            'serious_conditions': forms.Textarea(attrs={'rows': 2}),
            'past_illnesses': forms.Textarea(attrs={'rows': 3}),
            'surgeries': forms.Textarea(attrs={'rows': 3}),
            'allergies': forms.Textarea(attrs={'rows': 3}),
            'vaccinations': forms.Textarea(attrs={'rows': 3}),
            'family_history': forms.Textarea(attrs={'rows': 3}),
            'obstetric_notes': forms.Textarea(attrs={'rows': 2}),
        }

    OBSTETRIC_FIELDS = ('pregnancies', 'deliveries', 'miscarriages', 'contraception', 'obstetric_notes')

    def __init__(self, *args, patient=None, **kwargs):
        super().__init__(*args, **kwargs)
        from dashboard.models import ClinicSettings
        patient = patient or (self.instance.patient if self.instance.pk else None)
        male = patient is not None and patient.gender == 'male'
        if male or not ClinicSettings.load().show_obstetrics:
            for name in self.OBSTETRIC_FIELDS:
                self.fields.pop(name, None)


class AllergyForm(forms.ModelForm):
    class Meta:
        model = Allergy
        fields = ['substance', 'reaction', 'severity']
        widgets = {
            'substance': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Substance'}),
            'reaction': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Réaction'}),
            'severity': forms.Select(attrs={'class': 'form-select'}),
        }


AllergyFormSet = forms.modelformset_factory(Allergy, form=AllergyForm, extra=3)
EMPTY_ALLERGIES = {'allergy-TOTAL_FORMS': '0', 'allergy-INITIAL_FORMS': '0'}


class VitalsForm(KeepMissingFieldsMixin, forms.ModelForm):
    # Texte, pour accepter « 98 % » ou « 16 /min » ; clean_* rend un nombre entier.
    spo2 = forms.CharField(label="SpO2 (%)", required=False, widget=forms.TextInput(attrs={'placeholder': '98'}))
    respiratory_rate = forms.CharField(
        label="Fréquence respiratoire", required=False, widget=forms.TextInput(attrs={'placeholder': '16'}))
    pain = forms.CharField(
        label="Douleur (0 à 10)", required=False, widget=forms.TextInput(attrs={'placeholder': '0'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'

    class Meta:
        model = Consultation
        fields = ['blood_pressure', 'temperature', 'heart_rate', 'weight',
                  'spo2', 'glycemia', 'respiratory_rate', 'waist', 'pain']
        widgets = {
            'blood_pressure': forms.TextInput(attrs={'placeholder': '120/80'}),
            'temperature': forms.TextInput(attrs={'placeholder': '37'}),
            'heart_rate': forms.TextInput(attrs={'placeholder': '70'}),
            'weight': forms.TextInput(attrs={'placeholder': '70'}),
            'glycemia': forms.TextInput(attrs={'placeholder': '1,00'}),
            'waist': forms.TextInput(attrs={'placeholder': '90'}),
        }

    def clean_blood_pressure(self):
        text = self.cleaned_data.get('blood_pressure')
        if not text:
            return text
        systolic, diastolic = parse_blood_pressure(text)
        limits = thresholds()
        try:
            check_possible('systolic', systolic, limits)
            check_possible('diastolic', diastolic, limits)
        except ValidationError as error:
            raise ValidationError(f"{error.message} Écrivez la tension en mmHg : 120/80, et non 12/8.")
        if diastolic >= systolic:
            raise ValidationError("La diastolique doit être plus basse que la systolique.")
        return f"{systolic}/{diastolic}"

    def _clean_number(self, vital, unit):
        text = self.cleaned_data.get(vital)
        if text in (None, ''):
            return text
        value = parse_number(text, unit)
        check_possible(vital, value)
        return f"{value:f}"

    def clean_temperature(self):
        return self._clean_number('temperature', '(°c|°|c)')

    def clean_weight(self):
        return self._clean_number('weight', 'kg')

    def clean_heart_rate(self):
        value = self._clean_number('heart_rate', '')
        return value if value in (None, '') else int(value)

    def _clean_integer(self, vital, unit):
        value = self._clean_number(vital, unit)
        if value in (None, ''):
            return None
        if '.' in value:
            raise ValidationError("Écrivez un nombre entier.")
        return int(value)

    def clean_spo2(self):
        return self._clean_integer('spo2', '%')

    def clean_respiratory_rate(self):
        return self._clean_integer('respiratory_rate', '/ *min')

    def clean_pain(self):
        return self._clean_integer('pain', '/ *10')

    def clean_waist(self):
        return self._clean_number('waist', 'cm')

    def clean_glycemia(self):
        try:
            return self._clean_number('glycemia', 'g/l')
        except ValidationError as error:
            raise ValidationError(f"{error.message} Écrivez la glycémie en g/L : 1,10, et non 110.")

class ExaminationForm(KeepMissingFieldsMixin, forms.ModelForm):
    class Meta:
        model = Consultation
        fields = ['chief_complaint', 'physical_examination', 'clinical_notes', 'diagnosis']
        widgets = {
            'chief_complaint': forms.Textarea(attrs={'rows': 6}),
            'physical_examination': forms.Textarea(attrs={'rows': 5}),
            'clinical_notes': forms.Textarea(attrs={'rows': 5}),
            'diagnosis': forms.Textarea(attrs={'rows': 3}),
        }

class ConsultationTemplateForm(forms.ModelForm):
    class Meta:
        model = ConsultationTemplate
        fields = ['name', 'chief_complaint', 'physical_examination', 'clinical_notes', 'diagnosis']
        widgets = {name: forms.Textarea(attrs={'rows': 5}) for name in fields[1:]}


def parse_partial_date(text):
    """« 2015 », « 05/2015 » ou « 12/05/2015 » → (date, précision)"""
    match = re.fullmatch(r'(?:(?:(\d{1,2})/)?(\d{1,2})/)?(\d{4})', text.strip())
    if not match:
        raise ValidationError("Écrivez 2015, 05/2015 ou 12/05/2015.")
    day, month, year = match.groups()
    try:
        value = date(int(year), int(month or 1), int(day or 1))
    except ValueError:
        raise ValidationError("Cette date n'existe pas.")
    return value, 'day' if day else 'month' if month else 'year'


class ProblemForm(forms.ModelForm):
    started = forms.CharField(
        label="Début", required=False, max_length=10,
        widget=forms.TextInput(attrs={'placeholder': '2015, 05/2015 ou 12/05/2015'}))

    class Meta:
        model = Problem
        fields = ['label', 'code', 'status', 'notes']
        widgets = {'code': forms.HiddenInput()}

    field_order = ['label', 'code', 'started', 'status', 'notes']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['label'].widget.attrs.update({'placeholder': 'Maladie ou code CIM-10', 'autocomplete': 'off'})
        if self.instance.pk:
            self.initial['started'] = self.instance.started_display
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'

    def clean_code(self):
        code = self.cleaned_data['code'].strip().upper()
        if code and code != self.instance.code and not DiagnosisCode.objects.filter(code=code).exists():
            raise ValidationError("Code CIM-10 inconnu.")
        return code

    def clean_started(self):
        text = self.cleaned_data['started']
        if not text:
            return None
        value, precision = parse_partial_date(text)
        if value > timezone.localdate():
            raise ValidationError("La date de début ne peut pas être dans le futur.")
        return value, precision

    def save(self, commit=True):
        started = self.cleaned_data['started']
        self.instance.started_on, self.instance.started_precision = started or (None, 'day')
        return super().save(commit)


class VaccinationForm(forms.ModelForm):
    class Meta:
        model = Vaccination
        fields = ['vaccine', 'given_on', 'dose', 'batch_number', 'next_due_on']
        widgets = {
            'given_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'next_due_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'dose': forms.TextInput(attrs={'placeholder': '1re dose, rappel…'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'


class TestOrderForm(forms.ModelForm):
    test = forms.ModelChoiceField(queryset=MedicalTest.objects.all())
    class Meta:
        model = TestOrder
        fields = ['test']

class MedicalActForm(forms.ModelForm):
    medical_act = forms.ModelChoiceField(
        queryset=MedicalAct.objects.all(), widget=forms.Select(attrs={'class': 'form-select'}))
    class Meta:
        model = ConsultationAct
        fields = ['medical_act', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 2, 'class': 'form-control'}),
        }


class ScheduleAfterAnalysisForm(forms.Form):
    SCHEDULE_CHOICES = [
        ('1_week', '1 semaine'),
        ('2_weeks', '2 semaines'),
        ('1_month', '1 mois'),
        ('2_months', '2 mois'),
        ('3_months', '3 mois'),
    ]
    schedule_after = forms.ChoiceField(
        choices=SCHEDULE_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
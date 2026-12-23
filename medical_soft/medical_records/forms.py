# medical_records/forms.py
from django import forms
from .models import Allergy, Patient, MedicalHistory, Consultation, MedicalAct, MedicalTest, Medicine, TestOrder, ConsultationAct
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.conf import settings
import logging
import os
from django.core.files.base import ContentFile
import base64
import uuid
from io import BytesIO  # Import BytesIO
from PIL import Image, ImageOps

from .vitals import check_possible, parse_blood_pressure, parse_number, thresholds


logger = logging.getLogger(__name__)


class PatientForm(forms.ModelForm):
    captured_image_data = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = Patient
        fields = ['first_name', 'last_name', 'date_of_birth', 'gender', 'height', 'phone_number', 'address',
                  'profile_image']
        widgets = {
            'date_of_birth': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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
        

class MedicalHistoryForm(forms.ModelForm):
    class Meta:
        model = MedicalHistory
        fields = ['serious_conditions', 'past_illnesses', 'surgeries', 'allergies', 'vaccinations', 'family_history']
        widgets = {
            'serious_conditions': forms.Textarea(attrs={'rows': 2}),
            'past_illnesses': forms.Textarea(attrs={'rows': 3}),
            'surgeries': forms.Textarea(attrs={'rows': 3}),
            'allergies': forms.Textarea(attrs={'rows': 3}),
            'vaccinations': forms.Textarea(attrs={'rows': 3}),
            'family_history': forms.Textarea(attrs={'rows': 3}),
        }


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


class VitalsForm(forms.ModelForm):
    class Meta:
        model = Consultation
        fields = ['blood_pressure', 'temperature', 'heart_rate', 'weight']
        widgets = {
            'blood_pressure': forms.TextInput(attrs={'placeholder': '120/80 mmHg'}),
            'temperature': forms.TextInput(attrs={'placeholder': '37 °C'}),
            'heart_rate': forms.TextInput(attrs={'placeholder': '70 battements/min'}),
            'weight': forms.TextInput(attrs={'placeholder': '70 kg'}),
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

class ExaminationForm(forms.ModelForm):
    class Meta:
        model = Consultation
        fields = ['chief_complaint', 'physical_examination', 'clinical_notes', 'diagnosis']
        widgets = {
            'chief_complaint': forms.Textarea(attrs={'rows': 6}),
            'physical_examination': forms.Textarea(attrs={'rows': 5}),
            'clinical_notes': forms.Textarea(attrs={'rows': 5}),
            'diagnosis': forms.Textarea(attrs={'rows': 3}),
        }

class TestOrderForm(forms.ModelForm):
    test = forms.ModelChoiceField(queryset=MedicalTest.objects.all())
    class Meta:
        model = TestOrder
        fields = ['test']

class MedicalActForm(forms.ModelForm):
    medical_act = forms.ModelChoiceField(queryset=MedicalAct.objects.all())
    class Meta:
        model = ConsultationAct
        fields = ['medical_act', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3}),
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
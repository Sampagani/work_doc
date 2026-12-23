# medical_records/forms.py
from django import forms
from .models import Patient, MedicalHistory, Consultation, MedicalAct, MedicalTest, Medicine, TestOrder, ConsultationAct
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.conf import settings
import os
from django.core.files.base import ContentFile
import base64
import uuid
from io import BytesIO  # Import BytesIO
from PIL import Image, ImageOps


class PatientForm(forms.ModelForm):
    captured_image_data = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = Patient
        fields = ['first_name', 'last_name', 'date_of_birth', 'gender', 'height', 'phone_number', 'address',
                  'profile_image']
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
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
            print(f"Error processing patient image: {e}")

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
        fields = ['past_illnesses', 'surgeries', 'allergies', 'vaccinations', 'family_history']
        widgets = {
            'past_illnesses': forms.Textarea(attrs={'rows': 3}),
            'surgeries': forms.Textarea(attrs={'rows': 3}),
            'allergies': forms.Textarea(attrs={'rows': 3}),
            'vaccinations': forms.Textarea(attrs={'rows': 3}),
            'family_history': forms.Textarea(attrs={'rows': 3}),
        }


class VitalsForm(forms.ModelForm):
    class Meta:
        model = Consultation
        fields = ['blood_pressure', 'temperature', 'heart_rate', 'weight']
        widgets = {
            'blood_pressure': forms.TextInput(attrs={'placeholder': '120/80 mmHg'}),
            'temperature': forms.TextInput(attrs={'placeholder': 'temperature C'}),
            'heart_rate': forms.TextInput(attrs={'placeholder': 'heart rate bpm'}),
            'weight': forms.TextInput(attrs={'placeholder': 'weight kg'}),
        }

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
        ('1_week', '1 Week'),
        ('2_weeks', '2 Weeks'),
        ('1_month', '1 Month'),
        ('2_months', '2 Months'),
        ('3_months', '3 Months'),
    ]
    schedule_after = forms.ChoiceField(
        choices=SCHEDULE_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
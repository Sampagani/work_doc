from django import forms
from .models import OrientationLetter, MedicalCertificate


class OrientationLetterForm(forms.ModelForm):
    class Meta:
        model = OrientationLetter
        fields = ['patient_age', 'atcds', 'motif', 'object_of_orientation']  # Include 'motif'
        widgets = {
            'atcds': forms.Textarea(attrs={'rows': 10}),
            'motif': forms.Textarea(attrs={'rows': 6}),  # Increased rows to 6
            'object_of_orientation': forms.Textarea(attrs={'rows': 5}),
        }


class MedicalCertificateForm(forms.ModelForm):
    class Meta:
        model = MedicalCertificate
        fields = ['certificate_type', 'diagnosis', 'notes',
                  'sick_leave_start_date', 'sick_leave_end_date', 'sick_leave_reason',
                  'chronic_illness_pathology', 'chronic_illness_treatments','number_of_day']
        widgets = {
            'certificate_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'sick_leave_start_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'sick_leave_end_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'number_of_day':forms.NumberInput(attrs={'readonly': 'readonly'}),
            'diagnosis': forms.Textarea(attrs={'rows': 3}),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'sick_leave_reason': forms.Textarea(attrs={'rows': 3}),
            'chronic_illness_pathology': forms.Textarea(attrs={'rows': 3}),
            'chronic_illness_treatments': forms.Textarea(attrs={'rows': 3}),
        }
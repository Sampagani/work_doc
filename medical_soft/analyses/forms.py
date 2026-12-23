from django import forms

from medical_records.validators import validate_medical_file

from .models import MedicalTest


class AnalysesTestForm(forms.Form):
    medical_tests = forms.ModelMultipleChoiceField(
        queryset=MedicalTest.objects.all(),
        error_messages={'required': "Cochez au moins une analyse ou un examen."})
    urgent = forms.BooleanField(required=False)
    notes = forms.CharField(required=False, max_length=1000, strip=True)
    clinical_info = forms.CharField(required=False, max_length=1000, strip=True)


def clean_documents(files):
    """(fichiers acceptés, messages d'erreur) : PDF, JPEG ou PNG seulement."""
    accepted, errors = [], []
    for file in files:
        try:
            validate_medical_file(file)
            accepted.append(file)
        except forms.ValidationError as error:
            errors.extend(error.messages)
    return accepted, errors

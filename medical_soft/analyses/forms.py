# analyses/forms.py
from django import forms
from .models import AnalysesTest, MedicalTest, MedicalTestResult

class AnalysesTestForm(forms.ModelForm):
    medical_tests = forms.ModelMultipleChoiceField(
        queryset=MedicalTest.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=True
    )
    class Meta:
        model = AnalysesTest
        fields = []  # No fields needed here

class MedicalTestResultForm(forms.ModelForm):
    id = forms.IntegerField(widget=forms.HiddenInput(), required=False)
    
    class Meta:
        model = MedicalTestResult
        fields = ['test_result']


class AnalysesTestResultsForm(forms.ModelForm):
     class Meta:
        model = AnalysesTest
        fields = []
from django import forms
from django.utils import timezone

from .models import Consent


def date_input():
    return forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})


class ConsentForm(forms.ModelForm):
    class Meta:
        model = Consent
        fields = ['subject', 'text']
        widgets = {'text': forms.Textarea(attrs={'rows': 6})}


class ConsentDecisionForm(forms.ModelForm):
    decision = forms.ChoiceField(label='Décision', choices=Consent.DECISION_CHOICES[1:])

    class Meta:
        model = Consent
        fields = ['decision', 'decided_on', 'signed_file']
        widgets = {'decided_on': date_input()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['decided_on'].required = True
        self.fields['decided_on'].initial = timezone.localdate

    def clean_decided_on(self):
        day = self.cleaned_data['decided_on']
        if day > timezone.localdate():
            raise forms.ValidationError("Cette date est dans le futur.")
        return day

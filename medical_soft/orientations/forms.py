from django import forms

from documents.forms import date_input

from .certificate_text import fields_of, required_fields
from .models import CertificateTemplate, Colleague, MedicalCertificate, OrientationLetter


class ColleagueForm(forms.ModelForm):
    class Meta:
        model = Colleague
        fields = ['name', 'speciality', 'phone', 'email', 'address', 'notes', 'active']


class OrientationLetterForm(forms.ModelForm):
    class Meta:
        model = OrientationLetter
        fields = ['colleague', 'patient_age', 'atcds', 'motif', 'object_of_orientation',
                  'with_treatment', 'with_analyses', 'with_ecg', 'reply_expected']
        widgets = {
            'atcds': forms.Textarea(attrs={'rows': 8}),
            'motif': forms.Textarea(attrs={'rows': 5}),
            'object_of_orientation': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Un confrère retiré du carnet reste choisi dans ses anciennes lettres.
        self.fields['colleague'].queryset = Colleague.objects.filter(active=True) | Colleague.objects.filter(
            pk=self.instance.colleague_id)
        self.fields['colleague'].empty_label = 'Aucun confrère précis'


class LetterReplyForm(forms.ModelForm):
    class Meta:
        model = OrientationLetter
        fields = ['replied_on', 'reply_text', 'reply_file']
        widgets = {'replied_on': date_input(), 'reply_text': forms.Textarea(attrs={'rows': 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['replied_on'].required = True


class CertificateTemplateForm(forms.ModelForm):
    class Meta:
        model = CertificateTemplate
        fields = ['name', 'title', 'body', 'centered', 'active']
        widgets = {'body': forms.Textarea(attrs={'rows': 10})}


class MedicalCertificateForm(forms.ModelForm):
    template = forms.ModelChoiceField(label='Modèle', queryset=CertificateTemplate.objects.none(), empty_label=None)

    class Meta:
        model = MedicalCertificate
        fields = ['template', 'diagnosis', 'notes', 'sick_leave_start_date', 'sick_leave_end_date',
                  'sick_leave_reason', 'chronic_illness_pathology', 'chronic_illness_treatments']
        widgets = {
            'sick_leave_start_date': date_input(),
            'sick_leave_end_date': date_input(),
            **{name: forms.Textarea(attrs={'rows': 3}) for name in (
                'diagnosis', 'notes', 'sick_leave_reason', 'chronic_illness_pathology', 'chronic_illness_treatments')},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['template'].queryset = CertificateTemplate.objects.filter(active=True) | \
            CertificateTemplate.objects.filter(pk=self.instance.template_id)
        if self.instance.pk and not self.instance.template_id:
            self.initial['template'] = CertificateTemplate.objects.filter(kind=self.instance.certificate_type).first()

    def clean(self):
        data = super().clean()
        template, start, end = data.get('template'), data.get('sick_leave_start_date'), data.get('sick_leave_end_date')
        if template:
            for name in required_fields(template.body):
                if not data.get(name) and name not in self.errors:
                    self.add_error(name, "Ce modèle a besoin de cette information.")
        if template:
            # Un champ caché par le modèle choisi n'est pas gardé.
            for name in set(self.fields) - {'template'} - set(fields_of(template.body)):
                data[name] = None
                self.errors.pop(name, None)
            start, end = data.get('sick_leave_start_date'), data.get('sick_leave_end_date')
        if start and end and end < start:
            self.add_error('sick_leave_end_date', "La fin est avant le début.")
        return data

    def save(self, commit=True):
        self.instance.write_from(self.cleaned_data['template'])
        return super().save(commit)

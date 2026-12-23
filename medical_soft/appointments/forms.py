# # appointments/forms.py
# from django import forms
# from .models import Appointment
# from django.utils import timezone
# from django.core.exceptions import ValidationError

# class AppointmentForm(forms.ModelForm):
#     class Meta:
#         model = Appointment
#         fields = ['patient', 'date', 'start_time', 'end_time', 'notes']
#         widgets = {
#             'date': forms.DateInput(attrs={'type': 'date'}),
#             'start_time': forms.TimeInput(attrs={'type': 'time'}),
#             'end_time': forms.TimeInput(attrs={'type': 'time'}),
#         }
#     def clean_date(self):
#         date = self.cleaned_data.get('date')
#         if date and date < timezone.now().date():
#             raise ValidationError("Choisissez une date à venir.")
#         return date
    
#     def clean(self):
#         cleaned_data = super().clean()
#         start_time = cleaned_data.get("start_time")
#         end_time = cleaned_data.get("end_time")

#         if start_time and end_time and start_time >= end_time:
#             raise ValidationError("L'heure de début doit être avant l'heure de fin.")
#         return cleaned_data

# appointments/forms.py
from django import forms
from .models import Appointment
from medical_records.models import Patient # Ensure Patient is imported
from django.utils import timezone
from django.db.models import Q
from django.core.exceptions import ValidationError
from .services import end_time_for

class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['patient', 'date', 'start_time', 'end_time', 'notes']
        widgets = {
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            # Make end_time readonly in the widget, it will be set by JS and validated/set in backend
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control', 'readonly': 'readonly'}),
            'notes': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        # Pop 'selected_patient_instance' before calling super if you pass it this way
        # Or, rely on initial data as originally designed
        initial_data = kwargs.get('initial', {})
        selected_patient_pk = initial_data.get('patient')

        super().__init__(*args, **kwargs)

        if selected_patient_pk and not self.instance.pk: # If patient is pre-selected for a new appointment
            try:
                # Ensure the patient exists, not strictly necessary here as view does get_object_or_404
                # but good for robustness if form used elsewhere.
                patient = Patient.objects.get(pk=selected_patient_pk)
                self.fields['patient'].initial = patient.pk
                self.fields['patient'].widget = forms.HiddenInput()
            except Patient.DoesNotExist:
                # If patient somehow doesn't exist, let the form render normally
                # (though the view's get_object_or_404 should prevent this)
                pass
        else:
            # Ensure patient field uses a standard select widget if not pre-selected or if editing
            self.fields['patient'].widget.attrs.update({'class': 'form-select'})

        # Pas de nouveau rendez-vous pour un patient archivé ; un rendez-vous existant reste modifiable.
        self.fields['patient'].queryset = Patient.objects.filter(
            Q(archived_at__isnull=True) | Q(pk=self.instance.patient_id))


        # End_time is no longer strictly required from user input as it will be calculated
        self.fields['end_time'].required = False


    def clean_date(self):
        date = self.cleaned_data.get('date')
        # Allow same-day appointments if editing an existing one
        if date and date < timezone.localdate() and not self.instance.pk:
            raise ValidationError("Choisissez aujourd'hui ou une date à venir.")
        return date

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get("start_time")
        # end_time is initially from the form (might be empty or from JS)
        end_time = cleaned_data.get("end_time")
        date = cleaned_data.get("date")

        # La fin suit la durée réglée. Un rendez-vous dont l'heure ne change pas garde la sienne.
        if start_time and date:
            unchanged = self.instance.pk and start_time == self.instance.start_time
            end_time = self.instance.end_time if unchanged else end_time_for(start_time)
            cleaned_data['end_time'] = end_time

        # Validate start_time is before end_time (using the potentially auto-calculated end_time)
        if start_time and end_time and start_time >= end_time:
            # This error implies an issue if end_time was auto-calculated,
            # or if user somehow overrode a readonly field with invalid data.
            raise ValidationError("L'heure de début doit être avant l'heure de fin.")
        
        # Ensure patient is provided, especially if it was a hidden field
        # The form's 'patient' field will handle 'required' validation if it's not HiddenInput
        # If it IS HiddenInput, we need to ensure it got a value.
        # The 'initial' and widget handling in __init__ should cover this.
        # Django's default field validation for ForeignKey will also check if 'patient' is empty.

        return cleaned_data
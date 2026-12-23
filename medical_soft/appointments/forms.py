# appointments/forms.py
from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from accounts.models import UserProfile
from dashboard.models import WEEKDAYS
from medical_records.models import Insurer, Patient

from .models import Appointment, AppointmentType, DoctorLeave, DoctorSchedule, MissedReminder, Room
from .services import INTERVALS, doctors, end_time_for


class AppointmentForm(forms.ModelForm):
    repeat = forms.ChoiceField(label="Répéter", choices=INTERVALS, required=False)
    count = forms.IntegerField(
        label="Nombre total de rendez-vous", min_value=2, max_value=24, required=False,
        help_text="Avec le premier. Un jour fermé ou pris est remplacé par le créneau libre suivant.")

    class Meta:
        model = Appointment
        fields = ['patient', 'kind', 'doctor', 'room', 'date', 'start_time', 'end_time', 'notes']
        widgets = {
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'start_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            # Calculée par le serveur d'après la durée.
            'end_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'readonly': 'readonly'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.initial.get('patient') and not self.instance.pk:
            self.fields['patient'].widget = forms.HiddenInput()
        # Pas de nouveau rendez-vous pour un patient archivé ; un rendez-vous existant reste modifiable.
        self.fields['patient'].queryset = Patient.objects.filter(
            Q(archived_at__isnull=True) | Q(pk=self.instance.patient_id))
        # Un choix retiré des réglages reste valable pour les rendez-vous qui l'utilisent.
        for name, model in (('kind', AppointmentType), ('room', Room)):
            choices = model.objects.filter(Q(active=True) | Q(pk=getattr(self.instance, f'{name}_id')))
            if choices.exists():
                self.fields[name].queryset = choices
            else:
                del self.fields[name]
        self.fields['doctor'].queryset = UserProfile.objects.filter(
            Q(pk__in=doctors()) | Q(pk=self.instance.doctor_id)).order_by('last_name', 'username')
        self.fields['doctor'].label_from_instance = lambda user: f"Dr. {user.get_full_name() or user.username}"
        self.fields['end_time'].required = False
        if self.instance.pk:
            del self.fields['repeat'], self.fields['count']

    def clean_date(self):
        date = self.cleaned_data.get('date')
        if date and date < timezone.localdate() and not self.instance.pk:
            raise ValidationError("Choisissez aujourd'hui ou une date à venir.")
        return date

    def clean(self):
        data = super().clean()
        start_time = data.get('start_time')
        if start_time and data.get('date'):
            # La fin suit la durée du motif, du médecin ou du cabinet. Sans changement, elle reste la même.
            unchanged = self.instance.pk and not {'start_time', 'kind'} & set(self.changed_data)
            data['end_time'] = self.instance.end_time if unchanged else end_time_for(
                start_time, data.get('doctor'), data.get('kind') if 'kind' in self.fields else self.instance.kind)
            if start_time >= data['end_time']:
                raise ValidationError("L'heure de début doit être avant l'heure de fin.")
        if data.get('repeat') and not data.get('count') and 'count' not in self.errors:
            self.add_error('count', "Indiquez le nombre de rendez-vous.")
        return data


class ScheduleForm(forms.ModelForm):
    """Deux plages par jour, matin et après-midi. Tout vide : horaires du cabinet."""

    class Meta:
        model = DoctorSchedule
        fields = ['minutes']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for day, _ in WEEKDAYS:
            ranges = self.instance.hours.get(str(day), [])
            for index, name in enumerate(self.names(day)):
                pair = ranges[index // 2] if index // 2 < len(ranges) else ['', '']
                self.fields[name] = forms.TimeField(
                    required=False, initial=pair[index % 2],
                    widget=forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control form-control-sm'}))

    @staticmethod
    def names(day):
        return [f'{part}_{day}' for part in ('start1', 'end1', 'start2', 'end2')]

    def days(self):
        return [(label, [self[name] for name in self.names(day)],
                 [error for name in self.names(day) for error in self.errors.get(name, [])]) for day, label in WEEKDAYS]

    def clean(self):
        data, self.hours = super().clean(), {}
        for day, _ in WEEKDAYS:
            start1, end1, start2, end2 = (data.get(name) for name in self.names(day))
            ranges = []
            for start, end, name in ((start1, end1, 'end1'), (start2, end2, 'end2')):
                if bool(start) != bool(end):
                    self.add_error(f'{name}_{day}', "Indiquez le début et la fin.")
                elif start and end:
                    if end <= start:
                        self.add_error(f'{name}_{day}', "La fin doit suivre le début.")
                    ranges.append([f'{start:%H:%M}', f'{end:%H:%M}'])
            if len(ranges) == 2 and start2 < end1:
                self.add_error(f'end2_{day}', "La deuxième plage doit suivre la première.")
            if ranges:
                self.hours[str(day)] = ranges
        return data

    def save(self, commit=True):
        self.instance.hours = self.hours
        return super().save(commit)


class LeaveForm(forms.ModelForm):
    class Meta:
        model = DoctorLeave
        fields = ['first_day', 'last_day', 'reason']
        widgets = {name: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}) for name in ('first_day', 'last_day')}


class MissedReminderForm(forms.ModelForm):
    class Meta:
        model = MissedReminder
        fields = ['channel', 'note']


KindFormSet = forms.modelformset_factory(AppointmentType, fields=['name', 'minutes', 'active'], extra=2)
RoomFormSet = forms.modelformset_factory(Room, fields=['name', 'active'], extra=2)
InsurerFormSet = forms.modelformset_factory(Insurer, fields=['name', 'active'], extra=2)

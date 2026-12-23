# appointments/services.py
import datetime

from dashboard.models import ClinicSettings

from .models import Appointment

LAST_TIME_OF_DAY = datetime.time(23, 59, 59)


def end_time_for(start_time):
    """Heure de fin d'un rendez-vous, sans dépasser minuit."""
    start = datetime.datetime.combine(datetime.date.min, start_time)
    end = start + ClinicSettings.load().appointment_duration
    return end.time() if end.date() == start.date() else LAST_TIME_OF_DAY


def overlapping_appointments(date, start_time, end_time, exclude_pk=None):
    """Rendez-vous prévus qui chevauchent ce créneau."""
    return Appointment.objects.filter(
        date=date, status='scheduled', start_time__lt=end_time, end_time__gt=start_time,
    ).exclude(pk=exclude_pk)


def first_free_slot(date):
    """Premier créneau libre à partir de cette date, pendant les heures d'ouverture."""
    clinic = ClinicSettings.load()
    while True:
        if date.weekday() not in clinic.closed_weekdays:
            start = datetime.datetime.combine(date, clinic.opening_time)
            closing = datetime.datetime.combine(date, clinic.closing_time)
            while start + clinic.appointment_duration <= closing:
                end = start + clinic.appointment_duration
                if not overlapping_appointments(date, start.time(), end.time()).exists():
                    return date, start.time(), end.time()
                start = end
        date += datetime.timedelta(days=1)

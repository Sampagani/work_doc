# appointments/services.py
import datetime

from django.conf import settings

from .models import Appointment

APPOINTMENT_DURATION = datetime.timedelta(minutes=20)
LAST_TIME_OF_DAY = datetime.time(23, 59, 59)


def end_time_for(start_time):
    """Heure de fin d'un rendez-vous, sans dépasser minuit."""
    start = datetime.datetime.combine(datetime.date.min, start_time)
    end = start + APPOINTMENT_DURATION
    return end.time() if end.date() == start.date() else LAST_TIME_OF_DAY


def overlapping_appointments(date, start_time, end_time, exclude_pk=None):
    """Rendez-vous prévus qui chevauchent ce créneau."""
    return Appointment.objects.filter(
        date=date, status='scheduled', start_time__lt=end_time, end_time__gt=start_time,
    ).exclude(pk=exclude_pk)


def first_free_slot(date):
    """Premier créneau libre à partir de cette date, pendant les heures d'ouverture."""
    while True:
        if date.weekday() not in settings.CLINIC_CLOSED_WEEKDAYS:
            start = datetime.datetime.combine(date, settings.CLINIC_OPENING_TIME)
            closing = datetime.datetime.combine(date, settings.CLINIC_CLOSING_TIME)
            while start + APPOINTMENT_DURATION <= closing:
                end = start + APPOINTMENT_DURATION
                if not overlapping_appointments(date, start.time(), end.time()).exists():
                    return date, start.time(), end.time()
                start = end
        date += datetime.timedelta(days=1)

import re
from datetime import datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.formats import date_format

from appointments.models import Appointment
from dashboard.models import ClinicSettings
from documents.models import Consent
from system.locks import lock

from . import providers
from .models import Reminder, ReminderSettings, fill_text

LAST_SENDING_HOUR = time(20, 0)
MAX_ATTEMPTS = 3


def international(phone, country_code):
    """« 0550 12 34 56 » → « +213550123456 », ou '' si le numéro n'est pas utilisable."""
    text = (phone or '').strip()
    digits = re.sub(r'\D', '', text)
    if re.search(r'[^\d\s().+/-]', text) or '/' in text:
        return ''  # deux numéros, ou un commentaire : ne pas deviner
    if text.startswith('+'):
        pass
    elif digits.startswith('00'):
        digits = digits[2:]
    elif digits.startswith('0'):
        digits = country_code + digits[1:]
    elif not (digits.startswith(country_code) and len(digits) >= len(country_code) + 8):
        return ''
    if digits.startswith(country_code + '0'):  # « +213 (0)550… »
        digits = country_code + digits[len(country_code) + 1:]
    return f'+{digits}' if 9 <= len(digits) <= 15 else ''


def has_agreed(patient):
    """La dernière réponse du patient compte. Un refus ou un retrait arrête les rappels."""
    answers = Consent.objects.filter(patient=patient, subject='reminder').exclude(decision='')
    last = max(answers, key=lambda consent: (consent.day, consent.pk), default=None)
    return bool(last and last.is_valid)


def variables(appointment):
    clinic = ClinicSettings.load()
    return {
        'date': date_format(appointment.date, 'l j F'), 'heure': f"{appointment.start_time:%H:%M}",
        'cabinet': clinic.name, 'telephone': f"Tél. {clinic.phone}" if clinic.phone else ''}


def message_for(appointment, config=None):
    config = config or ReminderSettings.load()
    return fill_text(config.text, variables(appointment))


def current_reminder(appointment):
    return Reminder.objects.filter(
        appointment=appointment, day=appointment.date, time=appointment.start_time).first()


def is_coming(appointment):
    start = timezone.make_aware(datetime.combine(appointment.date, appointment.start_time))
    return appointment.status in Appointment.EXPECTED and start > timezone.now()


def blocking_reason(appointment, config):
    """Pourquoi ce patient ne peut pas recevoir de message, ou ''."""
    if not is_coming(appointment):
        return "Rendez-vous passé ou annulé"
    if appointment.patient.archived_at:
        return "Dossier archivé"
    if not has_agreed(appointment.patient):
        return "Pas d'accord du patient"
    if not international(appointment.patient.phone_number, config.country_code):
        return "Numéro absent ou incorrect"
    return ''


def _reserve(appointment, channel, phone, text, user, again):
    """Réserve l'envoi avant de l'essayer : deux programmes ne peuvent pas écrire deux fois au patient."""
    slot = {'appointment': appointment, 'day': appointment.date, 'time': appointment.start_time}
    values = {'channel': channel, 'phone': phone, 'text': text, 'author': user, 'status': 'sending', 'error': ''}
    try:
        with transaction.atomic():
            return Reminder.objects.create(**slot, **values)
    except IntegrityError:
        allowed = ('failed', 'unknown') if again else ('failed',)
        retried = Reminder.objects.filter(**slot, status__in=allowed)
        if not again:
            retried = retried.filter(attempts__lt=MAX_ATTEMPTS)
        return Reminder.objects.get(**slot) if retried.update(**values, updated_at=timezone.now()) else None


def send_reminder(appointment, user=None, config=None, again=False):
    """Envoie par le fournisseur. Renvoie le rappel, ou None s'il était déjà fait. again : demandé à la main."""
    config = config or ReminderSettings.load()
    if blocking_reason(appointment, config) or not providers.configured(config.channel):
        return None
    phone, text = international(appointment.patient.phone_number, config.country_code), message_for(appointment, config)
    reminder = _reserve(appointment, config.channel, phone, text, user, again)
    if reminder is None:
        return None
    values = variables(appointment)
    try:
        reminder.provider_id = providers.send(config.channel, phone, text, {
            '1': values['date'], '2': values['heure'], '3': values['cabinet'] or '-', '4': values['telephone'] or '-'})
        reminder.status = 'sent'
    except providers.Refused as error:
        reminder.status, reminder.error = 'failed', str(error)[:255]
    except providers.NoAnswer as error:
        reminder.status, reminder.error = 'unknown', str(error)[:255]
    reminder.attempts += 1
    reminder.save()
    return reminder


def note_manual(appointment, channel, user, phone='', text=''):
    """Rappel fait par le cabinet : appel, ou message WhatsApp ouvert à la main."""
    Reminder.objects.update_or_create(
        appointment=appointment, day=appointment.date, time=appointment.start_time,
        defaults={'channel': channel, 'status': 'manual', 'author': user, 'phone': phone, 'text': text, 'error': ''})


def appointments_on(day):
    return Appointment.objects.filter(date=day, status__in=Appointment.EXPECTED).select_related(
        'patient', 'doctor').order_by('start_time')


def next_day():
    """Le prochain jour qui a des rendez-vous, sinon demain."""
    tomorrow = timezone.localdate() + timedelta(days=1)
    first = Appointment.objects.filter(
        date__gte=tomorrow, date__lte=tomorrow + timedelta(days=7), status__in=Appointment.EXPECTED).order_by('date').first()
    return first.date if first else tomorrow


def send_due_reminders(now=None):
    """Travail automatique : une fois l'heure passée, jamais le soir ni la nuit."""
    config, now = ReminderSettings.load(), timezone.localtime(now)
    if not config.automatic or not providers.configured(config.channel):
        return 0
    if not config.hour <= now.time() < LAST_SENDING_HOUR:
        return 0
    sent = 0
    with lock('reminders', minutes=30) as free:
        if not free:
            return 0
        # Un programme arrêté pendant un envoi : on ne sait pas si le message est parti.
        Reminder.objects.filter(status='sending', updated_at__lt=now - timedelta(minutes=30)).update(
            status='unknown', error="Envoi interrompu.")
        retry_after = now - timedelta(minutes=30)
        for appointment in Appointment.objects.filter(
                date__gt=now.date(), date__lte=now.date() + timedelta(days=config.days_before),
                status__in=Appointment.EXPECTED).select_related('patient'):
            existing = current_reminder(appointment)
            if existing and (existing.status != 'failed' or existing.updated_at > retry_after):
                continue
            reminder = send_reminder(appointment, config=config)
            sent += bool(reminder and reminder.status == 'sent')
    return sent

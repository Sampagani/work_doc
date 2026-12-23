from datetime import date
from urllib.parse import quote

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from appointments.models import Appointment

from . import providers
from .models import ReminderSettings
from .services import (
    appointments_on, blocking_reason, current_reminder, international, is_coming, message_for, next_day, note_manual,
    send_reminder)


class ReminderSettingsForm(forms.ModelForm):
    class Meta:
        model = ReminderSettings
        fields = ['automatic', 'channel', 'days_before', 'hour', 'country_code', 'text']
        widgets = {'hour': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
                   'text': forms.Textarea(attrs={'rows': 3})}

    def clean(self):
        data = super().clean()
        if data.get('automatic') and data.get('channel') and not providers.configured(data['channel']):
            self.add_error('automatic', "Réglez d'abord le fournisseur dans le fichier .env (voir MISE_EN_LIGNE.md).")
        return data


def _day(text):
    try:
        return date.fromisoformat(text or '')
    except ValueError:
        return next_day()


def _back(appointment):
    return redirect(f"{reverse('reminders:list')}?day={appointment.date.isoformat()}")


def reminder_list(request):
    day, config = _day(request.GET.get('day')), ReminderSettings.load()
    rows = [{'appointment': item, 'reminder': current_reminder(item), 'reason': blocking_reason(item, config),
             'coming': is_coming(item)} for item in appointments_on(day)]
    can_send = providers.configured(config.channel)
    return render(request, 'reminders/list.html', {
        'rows': rows, 'day': day, 'config': config, 'can_send': can_send,
        'waiting': sum(not row['reason'] and not row['reminder'] for row in rows) if can_send else 0})


@require_POST
def reminder_send(request, pk):
    """Envoi par le fournisseur, à la demande."""
    appointment = get_object_or_404(Appointment.objects.select_related('patient'), pk=pk)
    reminder = send_reminder(appointment, request.user, again=True)
    if reminder is None:
        messages.error(request, "Aucun message envoyé : rappel déjà fait, accord absent ou numéro incorrect.")
    elif reminder.is_done:
        messages.success(request, "Rappel remis au fournisseur.")
    else:
        messages.error(request, reminder.error)
    return _back(appointment)


@require_POST
def reminder_send_all(request):
    day, config = _day(request.POST.get('day')), ReminderSettings.load()
    results = [send_reminder(item, request.user, config) for item in appointments_on(day) if not current_reminder(item)]
    done = [item for item in results if item]
    sent = sum(item.is_done for item in done)
    messages.success(request, f"{sent} rappel(s) remis au fournisseur.")
    if sent < len(done):
        messages.error(request, f"{len(done) - sent} rappel(s) en échec : voir la liste.")
    return redirect(f"{reverse('reminders:list')}?day={day.isoformat()}")


@require_POST
def reminder_whatsapp(request, pk):
    """Ouvre WhatsApp avec le message déjà écrit : la secrétaire l'envoie elle-même, sans fournisseur."""
    appointment = get_object_or_404(Appointment.objects.select_related('patient'), pk=pk)
    config = ReminderSettings.load()
    reason = blocking_reason(appointment, config)
    if reason:
        messages.error(request, f"{reason} : message impossible.")
        return _back(appointment)
    phone, text = international(appointment.patient.phone_number, config.country_code), message_for(appointment, config)
    note_manual(appointment, 'whatsapp', request.user, phone, text)
    return redirect(f"https://wa.me/{phone.lstrip('+')}?text={quote(text)}")


@require_POST
def reminder_called(request, pk):
    appointment = get_object_or_404(Appointment, pk=pk)
    if is_coming(appointment):
        note_manual(appointment, 'phone', request.user)
        messages.success(request, "Appel noté.")
    else:
        messages.error(request, "Ce rendez-vous est passé ou annulé.")
    return _back(appointment)


def reminder_settings(request):
    form = ReminderSettingsForm(request.POST or None, instance=ReminderSettings.load())
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Réglages enregistrés.")
        return redirect('reminders:list')
    return render(request, 'reminders/settings.html', {
        'form': form, 'sms': providers.configured('sms'), 'whatsapp': providers.configured('whatsapp')})

"""Menu de gauche, menu du bas sur téléphone, et journée du cabinet sur la page de connexion."""
from django import template
from django.utils import timezone
from django.utils.formats import date_format

from accounts.permissions import is_care_staff
from dashboard import navigation
from dashboard.models import ClinicSettings

register = template.Library()


def _sections(context):
    # Les deux menus sont sur la même page : une seule lecture.
    request = context['request']
    if not hasattr(request, 'menu_sections'):
        request.menu_sections = navigation.sections(request)
    return request.menu_sections


@register.inclusion_tag('includes/sidebar.html', takes_context=True)
def sidebar(context):
    user, visit = context['request'].user, context.get('consultation')
    visit = visit if getattr(visit, 'patient_id', None) and is_care_staff(user) else None
    return {
        'request': context['request'], 'user': user, 'csrf_token': context.get('csrf_token'), 'clinic': context['clinic'],
        'sections': _sections(context), 'is_care_staff': is_care_staff(user), 'consultation': visit,
        'unread_messages': context['global_unread_message_count'],
        'groups': navigation.patient_groups(user, visit, context.get('active_tab')) if visit else [],
        'day': navigation.my_day(user) if is_care_staff(user) and not visit else None,
    }


@register.inclusion_tag('includes/phone_menu.html', takes_context=True)
def phone_menu(context):
    return {'sections': navigation.phone_sections(_sections(context)),
            'unread_messages': context['global_unread_message_count']}


def _hour(moment):
    return f'{moment.hour} h {moment.minute:02d}' if moment.minute else f'{moment.hour} h'


@register.inclusion_tag('includes/clinic_day.html')
def clinic_day():
    """Date, horaires et heure actuelle, à côté de la connexion. Aucune donnée de patient."""
    clinic, now = ClinicSettings.load(), timezone.localtime()
    opening, closing = clinic.opening_time, clinic.closing_time
    closed = now.weekday() in (clinic.closed_weekdays or [])
    start = max(0, opening.hour - 1)
    end = min(24, closing.hour + (2 if closing.minute else 1))

    def place(hour):
        # Texte, pas nombre : en français un nombre aurait une virgule, que le style ne comprend pas.
        return f'{(hour - start) * 100 / (end - start):.2f}'

    def decimal(moment):
        return moment.hour + moment.minute / 60

    if closed:
        text = "Cabinet fermé aujourd'hui."
    elif now.time() < opening:
        text = f'Le cabinet ouvre à {_hour(opening)}.'
    elif now.time() < closing:
        text = f"Cabinet ouvert jusqu'à {_hour(closing)}."
    else:
        text = f'Le cabinet a fermé à {_hour(closing)}.'
    step = 1 if end - start <= 12 else 2
    return {
        'clinic': clinic, 'weekday': date_format(now, 'l').capitalize(), 'day': date_format(now, 'j F'), 'text': text,
        'ticks': [{'at': place(hour), 'label': f'{hour} h', 'open': not closed and opening.hour <= hour <= decimal(closing)}
                  for hour in range(start, end + 1, step)],
        'open_from': None if closed else place(decimal(opening)), 'open_to': f'{100 - float(place(decimal(closing))):.2f}',
        'now_at': place(decimal(now)) if start <= decimal(now) <= end else None,
        'now': f'{now:%H:%M}', 'start': start, 'end': end, 'minutes': now.hour * 60 + now.minute,
    }

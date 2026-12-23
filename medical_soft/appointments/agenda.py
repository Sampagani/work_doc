"""Agenda : jour, semaine et mois, par médecin et par salle."""
import calendar
from datetime import timedelta

from django.utils import timezone

from dashboard.models import ClinicSettings
from medical_records.search import parse_day

from .models import Appointment, Room
from .services import Hours, doctors, shift

VIEWS = [('day', 'Jour'), ('week', 'Semaine'), ('month', 'Mois')]
PIXELS_PER_MINUTE = 1.4


def _minutes(moment):
    return moment.hour * 60 + moment.minute


def _choice(queryset, text):
    return queryset.filter(pk=text).first() if text and text.isdigit() and len(text) < 19 else None


def chosen_day(params, today):
    """Jour demandé. « week » est un nombre de semaines depuis aujourd'hui ; une adresse fausse donne aujourd'hui."""
    day = parse_day(params.get('date'))
    if day is None:
        try:
            day = today + timedelta(weeks=int(params.get('week', 0)))
        except (ValueError, OverflowError):
            day = today
    # Loin des limites du calendrier, pour que « précédent » et « suivant » existent toujours.
    return day if 1900 <= day.year <= 2200 else today


def _lanes(appointments):
    """Place côte à côte les rendez-vous qui se chevauchent : [(rendez-vous, rang, nombre de rangs), …]"""
    placed, cluster, ends = [], [], []

    def flush():
        placed.extend((item, lane, len(ends)) for item, lane in cluster)
        cluster.clear()
        ends.clear()

    for item in sorted(appointments, key=lambda a: (a.start_time, a.pk)):
        if ends and item.start_time >= max(ends):
            flush()
        lane = next((index for index, end in enumerate(ends) if end <= item.start_time), len(ends))
        if lane == len(ends):
            ends.append(item.end_time)
        else:
            ends[lane] = item.end_time
        cluster.append((item, lane))
    flush()
    return placed


def _grid(columns):
    """Calcule la place de chaque rendez-vous dans les colonnes."""
    clinic = ClinicSettings.load()
    starts, ends = [_minutes(clinic.opening_time)], [_minutes(clinic.closing_time)]
    for column in columns:
        starts += [_minutes(start) for start, _ in column['open']] + [_minutes(a.start_time) for a in column['items']]
        ends += [_minutes(end) for _, end in column['open']] + [_minutes(a.end_time) for a in column['items']]
    first, last = min(starts) // 60 * 60, min(24 * 60, -(-max(ends) // 60) * 60)

    def top(moment):
        return round((_minutes(moment) - first) * PIXELS_PER_MINUTE)

    for column in columns:
        column['open'] = [{'top': top(start), 'height': top(end) - top(start)} for start, end in column['open']]
        column['items'] = [{
            'appointment': item, 'top': top(item.start_time), 'height': max(20, top(item.end_time) - top(item.start_time) - 1),
            'left': round(100 * lane / lanes, 2), 'width': round(100 / lanes, 2),
        } for item, lane, lanes in _lanes(column['items'])]
    return {
        'columns': columns, 'first_minute': first, 'height': round((last - first) * PIXELS_PER_MINUTE),
        'scale': str(PIXELS_PER_MINUTE),
        'hours': [{'label': f"{minute // 60:02d}:00", 'top': round((minute - first) * PIXELS_PER_MINUTE)}
                  for minute in range(first, last, 60)],
    }


def agenda(params):
    """Tout ce que la page de l'agenda affiche, d'après les filtres de l'adresse."""
    today, clinic = timezone.localdate(), ClinicSettings.load()
    view = params.get('view') if params.get('view') in dict(VIEWS) else 'week'
    day = chosen_day(params, today)
    team, rooms = list(doctors()), list(Room.objects.filter(active=True))
    doctor, room = _choice(doctors(), params.get('doctor')), _choice(Room.objects.all(), params.get('room'))
    by = 'room' if params.get('by') == 'room' and rooms else 'doctor'

    week_start = day - timedelta(days=(day.weekday() - clinic.first_weekday) % 7)
    this_week = today - timedelta(days=(today.weekday() - clinic.first_weekday) % 7)
    if view == 'day':
        first = last = day
        previous, following = day - timedelta(days=1), day + timedelta(days=1)
    elif view == 'week':
        first, last = week_start, week_start + timedelta(days=6)
        previous, following = day - timedelta(weeks=1), day + timedelta(weeks=1)
    else:
        month_days = calendar.Calendar(clinic.first_weekday).monthdatescalendar(day.year, day.month)
        first, last = month_days[0][0], month_days[-1][-1]
        previous, following = shift(day.replace(day=1), '1m', -1), shift(day.replace(day=1), '1m', 1)

    found = Appointment.objects.filter(date__range=(first, last)).exclude(status='cancelled').select_related(
        'patient', 'doctor', 'room', 'kind').order_by('date', 'start_time')
    if doctor:
        found = found.filter(doctor=doctor)
    if room:
        found = found.filter(room=room)
    per_day = {}
    for item in found:
        per_day.setdefault(item.date, []).append(item)

    context = {
        'view': view, 'views': VIEWS, 'day': day, 'today': today, 'previous': previous, 'following': following,
        'first': first, 'last': last, 'doctors': team, 'rooms': rooms, 'chosen_doctor': doctor, 'chosen_room': room,
        'by': by, 'week_offset': (week_start - this_week).days // 7,
    }
    if view == 'month':
        context['weeks'] = [[{
            'date': item, 'items': per_day.get(item, []), 'other_month': item.month != day.month,
            'closed': item.weekday() in clinic.closed_weekdays} for item in week] for week in month_days]
        return context

    if view == 'week':
        hours = Hours(doctor)
        # Un jour fermé n'est affiché que s'il contient un rendez-vous.
        days = [item for item in (first + timedelta(days=n) for n in range(7))
                if item in per_day or item.weekday() not in clinic.closed_weekdays]
        columns = [{'date': item, 'open': hours.on(item), 'leave': hours.leave_on(item), 'items': per_day.get(item, []),
                    'doctor': doctor, 'room': room} for item in days]
        context['days_of_week'] = days
    else:
        items, columns = per_day.get(day, []), []
        if by == 'room':
            groups = [room] if room else rooms
            groups = groups + ([None] if not room and any(a.room_id not in {r.pk for r in rooms} for a in items) else [])
            hours, known = Hours(doctor), {r.pk for r in groups if r}
            for group in groups:
                columns.append({
                    'date': day, 'title': group.name if group else 'Sans salle', 'open': hours.on(day),
                    'leave': hours.leave_on(day), 'doctor': doctor, 'room': group,
                    'items': [a for a in items if (a.room_id == group.pk if group else a.room_id not in known)]})
        else:
            groups = [doctor] if doctor else team
            known = {d.pk for d in groups}
            groups = groups + ([None] if not doctor and (not team or any(a.doctor_id not in known for a in items)) else [])
            for group in groups:
                hours = Hours(group)
                columns.append({
                    'date': day, 'title': f"Dr. {group.last_name or group.username}" if group else 'Médecin non précisé',
                    'open': hours.on(day), 'leave': hours.leave_on(day), 'doctor': group, 'room': room,
                    'items': [a for a in items if (a.doctor_id == group.pk if group else a.doctor_id not in known)]})
    context['grid'] = _grid(columns)
    return context

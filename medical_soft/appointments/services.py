# appointments/services.py
import datetime
import uuid

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone

from accounts.models import UserProfile
from accounts.permissions import PRESCRIBERS
from dashboard.models import ClinicSettings
from medical_records.models import Consultation, WaitingList

from .models import Appointment, DoctorLeave, DoctorSchedule

LAST_TIME_OF_DAY = datetime.time(23, 59, 59)
SEARCH_DAYS = 366
MISSED_WINDOW = datetime.timedelta(days=31)


def doctors():
    return UserProfile.objects.filter(user_type__in=PRESCRIBERS, is_active=True).order_by('last_name', 'username')


def default_doctor(user):
    """Le médecin connecté, sinon le seul médecin du cabinet."""
    if user.user_type in PRESCRIBERS:
        return user
    known = list(doctors()[:2])
    return known[0] if len(known) == 1 else None


def _add(start, duration):
    begin = datetime.datetime.combine(datetime.date.min, start)
    end = begin + duration
    return end.time() if end.date() == begin.date() else LAST_TIME_OF_DAY


def duration_for(doctor=None, kind=None):
    """Durée du motif, sinon celle du médecin, sinon celle du cabinet."""
    if kind:
        return datetime.timedelta(minutes=kind.minutes)
    schedule = DoctorSchedule.objects.filter(doctor=doctor).first() if doctor else None
    if schedule and schedule.minutes:
        return datetime.timedelta(minutes=schedule.minutes)
    return ClinicSettings.load().appointment_duration


def end_time_for(start_time, doctor=None, kind=None):
    """Heure de fin d'un rendez-vous, sans dépasser minuit."""
    return _add(start_time, duration_for(doctor, kind))


class Hours:
    """Heures travaillées par le cabinet, ou par un médecin. Lues une fois, pour parcourir plusieurs jours."""

    def __init__(self, doctor=None):
        self.clinic = ClinicSettings.load()
        self.schedule = DoctorSchedule.objects.filter(doctor=doctor).first() if doctor else None
        self.leaves = list(DoctorLeave.objects.filter(doctor=doctor)) if doctor else []

    def leave_on(self, day):
        return next((leave for leave in self.leaves if leave.first_day <= day <= leave.last_day), None)

    def on(self, day):
        """[(début, fin), …], vide si fermé ou en congé."""
        if day.weekday() in self.clinic.closed_weekdays or self.leave_on(day):
            return []
        if self.schedule and self.schedule.hours:
            return [tuple(datetime.time.fromisoformat(text) for text in pair)
                    for pair in self.schedule.hours.get(str(day.weekday()), [])]
        return [(self.clinic.opening_time, self.clinic.closing_time)]


def overlapping_appointments(date, start_time, end_time, exclude_pk=None, doctor=None, room=None):
    """Rendez-vous qui gênent ce créneau : même médecin, même salle, ou médecin non précisé."""
    others = Appointment.objects.filter(
        date=date, status__in=Appointment.ACTIVE, start_time__lt=end_time, end_time__gt=start_time,
    ).exclude(pk=exclude_pk)
    if doctor:
        same = Q(doctor=doctor) | Q(doctor=None)
        others = others.filter(same | Q(room=room) if room else same)
    return others


def problems(date, start_time, end_time, doctor=None, room=None, exclude_pk=None):
    """Raisons de ne pas prendre ce créneau, à montrer à l'utilisateur."""
    hours, found = Hours(doctor), []
    leave = hours.leave_on(date)
    if leave:
        found.append(f"le médecin est en congé jusqu'au {leave.last_day:%d/%m/%Y}")
    elif not any(start <= start_time and end_time <= end for start, end in hours.on(date)):
        found.append("ce rendez-vous est en dehors des horaires du cabinet ou du médecin")
    others = overlapping_appointments(
        date, start_time, end_time, exclude_pk, doctor, room).select_related('patient')
    if others:
        names = ', '.join(f"{other.patient} ({other.start_time:%H:%M})" for other in others)
        found.append(f"ce créneau chevauche déjà : {names}")
    return found


def free_slots(first_day, doctor=None, kind=None, room=None, limit=1, days=SEARCH_DAYS, exclude_pk=None):
    """Créneaux libres à partir de ce jour : [(jour, début, fin), …]"""
    hours, duration, now = Hours(doctor), duration_for(doctor, kind), timezone.localtime()
    combine, slots = datetime.datetime.combine, []
    for offset in range(days):
        day = first_day + datetime.timedelta(days=offset)
        ranges = hours.on(day)
        if not ranges or day < now.date():
            continue
        busy = sorted(overlapping_appointments(
            day, datetime.time.min, datetime.time.max, exclude_pk, doctor, room).values_list('start_time', 'end_time'))
        for opening, closing in ranges:
            start, closing = combine(day, opening), combine(day, closing)
            while start + duration <= closing:
                end = start + duration
                taken = [stop for begin, stop in busy if begin < end.time() and stop > start.time()]
                if taken:
                    # Reprend à la fin du rendez-vous gênant : aucun petit trou n'est perdu.
                    start = max(combine(day, max(taken)), start + datetime.timedelta(minutes=1))
                    continue
                if day > now.date() or start.time() > now.time():
                    slots.append((day, start.time(), end.time()))
                    if len(slots) >= limit:
                        return slots
                start = end
    return slots


def first_free_slot(date, doctor=None, kind=None, room=None):
    """Premier créneau libre à partir de cette date, ou None si rien n'est libre dans l'année."""
    slots = free_slots(date, doctor, kind, room)
    return slots[0] if slots else None


# --- Rendez-vous répétés ---

INTERVALS = [('', 'Une seule fois'), ('1w', 'Chaque semaine'), ('2w', 'Toutes les 2 semaines'),
             ('1m', 'Chaque mois'), ('3m', 'Tous les 3 mois'), ('6m', 'Tous les 6 mois')]


def shift(day, interval, times):
    """Le même jour, « times » intervalles plus tard."""
    count, unit = int(interval[0]) * times, interval[1]
    if unit == 'w':
        return day + datetime.timedelta(weeks=count)
    index = day.year * 12 + day.month - 1 + count
    year, month = index // 12, index % 12 + 1
    for number in range(day.day, 27, -1):
        try:
            return datetime.date(year, month, number)
        except ValueError:
            continue
    return datetime.date(year, month, min(day.day, 28))


@transaction.atomic
def repeat_appointment(appointment, interval, count):
    """Crée les rendez-vous suivants. Un créneau pris ou fermé est remplacé par le premier libre après lui.

    Renvoie (créés, déplacés, jours sans place).
    """
    appointment.series = uuid.uuid4()
    appointment.save()
    created, moved, without_place = [], [], []
    for number in range(1, count):
        wanted = shift(appointment.date, interval, number)
        slot = (wanted, appointment.start_time, appointment.end_time)
        if problems(*slot, doctor=appointment.doctor, room=appointment.room):
            slot = first_free_slot(wanted, appointment.doctor, appointment.kind, appointment.room)
            if slot is None:
                without_place.append(wanted)
                continue
        item = Appointment.objects.create(
            patient=appointment.patient, doctor=appointment.doctor, room=appointment.room, kind=appointment.kind,
            date=slot[0], start_time=slot[1], end_time=slot[2], notes=appointment.notes, series=appointment.series)
        created.append(item)
        if slot[:2] != (wanted, appointment.start_time):
            moved.append(item)
    return created, moved, without_place


# --- Statuts ---

BEFORE = {
    'arrived': Appointment.EXPECTED,
    'in_consultation': Appointment.EXPECTED + ('arrived',),
    'completed': Appointment.ACTIVE,
}


def follow_patient(patient, status, day=None):
    """Le rendez-vous du jour suit le patient : arrivé, en consultation, terminé."""
    appointment = Appointment.objects.filter(
        patient=patient, date=day or timezone.localdate(), status__in=BEFORE[status]).order_by('start_time').first()
    if appointment:
        appointment.status = status
        appointment.save()
    return appointment


def set_status(appointment, status):
    """Change le statut. « Arrivé » met aussi le patient en salle d'attente."""
    appointment.status = status
    appointment.save()
    if (status == 'arrived' and appointment.date == timezone.localdate() and not appointment.patient.archived_at):
        WaitingList.objects.get_or_create(patient=appointment.patient)


def _seen_that_day():
    return Exists(Consultation.objects.filter(
        patient=OuterRef('patient'), started_at__date=OuterRef('date')).exclude(status='cancelled'))


def mark_missed():
    """Après la fermeture, un rendez-vous sans consultation devient « Manqué », les autres « Terminé ».

    Appelée à l'ouverture de l'accueil et de l'agenda. Ne touche pas aux rendez-vous de plus de 31 jours.
    """
    clinic = ClinicSettings.load()
    if not clinic.auto_missed:
        return 0
    now = timezone.localtime()
    over = Q(date__lt=now.date())
    if now.time() > clinic.closing_time:
        over |= Q(date=now.date(), end_time__lt=now.time())
    waiting = Appointment.objects.filter(
        over, status__in=Appointment.EXPECTED, date__gte=now.date() - MISSED_WINDOW)
    seen = list(waiting.filter(_seen_that_day()).values_list('pk', flat=True))
    Appointment.objects.filter(pk__in=seen).update(status='completed', updated_at=now)
    return waiting.update(status='missed', updated_at=now)


def missed_appointments():
    """Rendez-vous manqués, sauf si le patient a été vu le même jour."""
    return Appointment.objects.filter(status='missed').exclude(_seen_that_day())


def missed_rates(months=12):
    """[(mois, manqués, attendus, taux en %), …], du plus récent au plus ancien."""
    today = timezone.localdate()
    index = today.year * 12 + today.month - months
    first = datetime.date(index // 12, index % 12 + 1, 1)
    rows = Appointment.objects.filter(
        date__range=(first, today)).exclude(status__in=('cancelled',) + Appointment.EXPECTED).annotate(
        month=TruncMonth('date'), seen=_seen_that_day()).order_by().values('month').annotate(
        missed=Count('pk', filter=Q(status='missed', seen=False)), expected=Count('pk')).order_by('-month')
    return [(row['month'], row['missed'], row['expected'], round(row['missed'] * 100 / row['expected'])) for row in rows]

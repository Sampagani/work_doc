# appointments/views.py
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.models import UserProfile
from accounts.permissions import PRESCRIBERS, is_admin, is_care_staff
from medical_records.models import Consultation, Insurer, Patient
from medical_records.search import parse_day, patient_search

from . import services
from .agenda import agenda
from .forms import (
    AppointmentForm, InsurerFormSet, KindFormSet, LeaveForm, MissedReminderForm, RoomFormSet, ScheduleForm)
from .models import Appointment, AppointmentType, DoctorLeave, DoctorSchedule, Room


def _refuse(request):
    messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
    return redirect('home')


def _back(request, default='appointments:appointment_list', **kwargs):
    """Retourne à la page d'où vient l'action, si elle est dans l'application."""
    target = request.POST.get('next', '')
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return redirect(target)
    return redirect(default, **kwargs)


@login_required
def appointment_list(request):
    if not is_care_staff(request.user):
        return _refuse(request)
    services.mark_missed()
    context = agenda(request.GET)
    query = request.GET.get('q', '').strip()
    appointments = Appointment.objects.select_related('patient', 'doctor', 'room', 'kind')
    if context['chosen_doctor']:
        appointments = appointments.filter(doctor=context['chosen_doctor'])
    if context['chosen_room']:
        appointments = appointments.filter(room=context['chosen_room'])
    if query:  # une recherche montre aussi les rendez-vous passés
        appointments = appointments.filter(
            patient__in=Patient.objects.filter(patient_search(query))).order_by('-date', '-start_time')
    else:
        appointments = appointments.filter(date__gte=context['today']).order_by('date', 'start_time')
    return render(request, 'appointments/appointment_list.html', {
        **context, 'query': query, 'page_obj': Paginator(appointments, 10).get_page(request.GET.get('page')),
        'active_tab': 'appointment_list'})


def warn_if_overlapping(request, appointment):
    if appointment.status not in Appointment.ACTIVE:
        return
    for problem in services.problems(
            appointment.date, appointment.start_time, appointment.end_time, appointment.doctor, appointment.room,
            exclude_pk=appointment.pk):
        messages.warning(request, f"Attention, {problem}.")


def _parse_time(text):
    try:
        return datetime.strptime(text or '', '%H:%M').time()
    except ValueError:
        return None


def _missed_origin(request, patient):
    """Rendez-vous que l'on reprogramme, s'il est bien à ce patient."""
    number = request.GET.get('from', '')
    if not number.isdigit() or patient is None:
        return None
    return Appointment.objects.filter(pk=number, patient=patient).first()


@login_required
def appointment_add(request):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ajouter un rendez-vous.")
        return redirect('home')

    selected_patient = None
    if request.GET.get('patient'):
        try:
            selected_patient = get_object_or_404(Patient, pk=request.GET['patient'], archived_at__isnull=True)
        except (ValueError, Http404):
            messages.error(request, "Patient introuvable.")
            return redirect('appointments:appointment_list')
    origin = _missed_origin(request, selected_patient)

    initial = {'doctor': services.default_doctor(request.user), 'date': parse_day(request.GET.get('date')),
               'start_time': _parse_time(request.GET.get('start'))}
    if origin:
        initial.update(doctor=origin.doctor, room=origin.room, kind=origin.kind, notes=origin.notes)
    for name in ('doctor', 'room'):
        if request.GET.get(name, '').isdigit():
            initial[name] = request.GET[name]
    if selected_patient:
        initial['patient'] = selected_patient.pk

    form = AppointmentForm(request.POST if request.method == 'POST' else None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.instance.rescheduled_from = origin
            appointment = form.save()
            result = None
            if form.cleaned_data.get('repeat'):
                result = services.repeat_appointment(appointment, form.cleaned_data['repeat'], form.cleaned_data['count'])
        messages.success(request, 'Rendez-vous enregistré.')
        warn_if_overlapping(request, appointment)
        if result:
            _report_series(request, *result)
        return redirect(f"{reverse('appointments:appointment_list')}?date={appointment.date:%Y-%m-%d}")
    return render(request, 'appointments/appointment_form.html', {
        'form': form, 'form_type': 'Add', 'selected_patient': selected_patient, 'origin': origin})


def _report_series(request, created, moved, without_place):
    days = ', '.join(f"{item.date:%d/%m/%Y} à {item.start_time:%H:%M}" for item in created)
    if created:
        messages.info(request, f"Rendez-vous suivants : {days}.")
    if moved:
        changed = ', '.join(f"{item.date:%d/%m/%Y}" for item in moved)
        messages.warning(request, f"Jour fermé ou créneau pris : un autre créneau libre a été choisi le {changed}.")
    if without_place:
        messages.warning(request, "Aucune place trouvée à partir du " + ', '.join(f"{day:%d/%m/%Y}" for day in without_place) + ".")


@login_required
def appointment_detail(request, pk):
    if not is_care_staff(request.user):
        return _refuse(request)
    appointment = get_object_or_404(
        Appointment.objects.select_related('patient', 'doctor', 'room', 'kind', 'rescheduled_from'), pk=pk)
    series = Appointment.objects.filter(series=appointment.series).order_by('date') if appointment.series else []
    return render(request, 'appointments/appointment_detail.html', {
        'appointment': appointment, 'series': series,
        'can_cancel_series': any(item.date > appointment.date and item.can_move for item in series),
        'reminders': appointment.reminders.select_related('author')})


@login_required
def appointment_edit(request, pk):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas de modifier un rendez-vous.")
        return redirect('home')
    appointment = get_object_or_404(Appointment, pk=pk)
    form = AppointmentForm(request.POST if request.method == 'POST' else None, instance=appointment)
    if request.method == 'POST' and form.is_valid():
        appointment = form.save()
        messages.success(request, 'Rendez-vous modifié.')
        warn_if_overlapping(request, appointment)
        return redirect(f"{reverse('appointments:appointment_list')}?date={appointment.date:%Y-%m-%d}")
    return render(request, 'appointments/appointment_form.html', {
        'form': form, 'form_type': 'Edit', 'appointment': appointment})


@login_required
@require_POST
def appointment_move(request, pk):
    """Déplacement à la souris. Un créneau gênant n'est pris qu'après confirmation (force=1)."""
    appointment = get_object_or_404(Appointment, pk=pk)
    day, start = parse_day(request.POST.get('date')), _parse_time(request.POST.get('start'))
    if not appointment.can_move:
        return JsonResponse({'error': f"Un rendez-vous « {appointment.get_status_display()} » ne se déplace pas."}, status=409)
    if day is None:
        return JsonResponse({'error': "Date ou heure invalide."}, status=400)
    start = start or appointment.start_time  # vue du mois : on ne change que le jour
    if timezone.make_aware(datetime.combine(day, start)) < timezone.now():
        return JsonResponse({'error': "Ce créneau est déjà passé."}, status=409)
    length = datetime.combine(day, appointment.end_time) - datetime.combine(day, appointment.start_time)
    end = datetime.combine(day, start) + length
    if end.date() != day:
        return JsonResponse({'error': "Le rendez-vous dépasserait minuit."}, status=409)
    doctor, room = appointment.doctor, appointment.room
    if request.POST.get('doctor', '').isdigit():
        doctor = get_object_or_404(services.doctors(), pk=request.POST['doctor'])
    if request.POST.get('room', '').isdigit():
        room = get_object_or_404(Room, pk=request.POST['room'])
    found = services.problems(day, start, end.time(), doctor, room, exclude_pk=appointment.pk)
    if found and request.POST.get('force') != '1':
        return JsonResponse({'confirm': "Attention, " + ' ; '.join(found) + "."}, status=409)
    appointment.date, appointment.start_time, appointment.end_time = day, start, end.time()
    appointment.doctor, appointment.room = doctor, room
    appointment.save()
    return JsonResponse({'ok': True})


@login_required
def free_slots(request):
    """Créneaux libres pour le médecin, la salle et le motif choisis."""
    def pick(queryset, name):
        text = request.GET.get(name, '')
        return queryset.filter(pk=text).first() if text.isdigit() and len(text) < 19 else None

    exclude = request.GET.get('exclude', '')
    slots = services.free_slots(
        max(parse_day(request.GET.get('date')) or timezone.localdate(), timezone.localdate()),
        doctor=pick(services.doctors(), 'doctor'), kind=pick(AppointmentType.objects, 'kind'),
        room=pick(Room.objects, 'room'), limit=12, days=60, exclude_pk=int(exclude) if exclude.isdigit() else None)
    return JsonResponse({'slots': [
        {'date': day.isoformat(), 'start': f'{start:%H:%M}', 'end': f'{end:%H:%M}',
         'label': f"{date_format(day, 'D j M')} {start:%H:%M}"} for day, start, end in slots]})


@login_required
def appointment_delete(request, pk):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas de supprimer un rendez-vous.")
        return redirect('home')
    appointment = get_object_or_404(Appointment, pk=pk)
    if request.method == 'POST':
        appointment.delete()
        messages.success(request, 'Rendez-vous supprimé.')
        return redirect('appointments:appointment_list')
    return render(request, 'appointments/appointment_confirm_delete.html', {'appointment': appointment})


@login_required
@require_POST
def appointment_status_update(request, pk, status):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas cette action.")
        return redirect('home')
    appointment = get_object_or_404(Appointment, pk=pk)
    if status not in dict(Appointment.STATUS_CHOICES):
        messages.error(request, "Statut de rendez-vous inconnu.")
        return redirect('appointments:appointment_list')
    services.set_status(appointment, status)
    messages.success(request, f"Rendez-vous marqué « {appointment.get_status_display()} ».")
    return _back(request)


@login_required
@require_POST
def series_cancel(request, pk):
    """Annule les rendez-vous suivants de la série, pas celui-ci ni les précédents."""
    appointment = get_object_or_404(Appointment, pk=pk, series__isnull=False)
    count = Appointment.objects.filter(
        series=appointment.series, date__gt=appointment.date, status__in=Appointment.EXPECTED,
    ).update(status='cancelled', updated_at=timezone.now())
    messages.success(request, f"{count} rendez-vous suivants annulés.")
    return redirect('appointments:appointment_detail', pk=pk)


# --- Rendez-vous manqués ---

@login_required
def missed_appointments_list(request):
    if not is_care_staff(request.user):
        return _refuse(request)
    services.mark_missed()
    show_all = request.GET.get('all') == '1'
    missed = services.missed_appointments().annotate(last_visit=Subquery(Consultation.objects.filter(
        patient=OuterRef('patient'), status='completed').order_by('-started_at').values('started_at')[:1]))
    upcoming = Appointment.objects.filter(patient=OuterRef('patient'), date__gte=timezone.localdate(),
                                          status__in=Appointment.ACTIVE).order_by('date', 'start_time')
    missed = missed.annotate(next_date=Subquery(upcoming.values('date')[:1]))
    if not show_all:  # à relancer : ni reprogrammé, ni autre rendez-vous à venir, ni archivé
        missed = missed.filter(next_date=None, rescheduled_to=None, patient__archived_at=None)
    missed = missed.select_related('patient', 'doctor').prefetch_related('reminders__author', 'rescheduled_to')
    page_obj = Paginator(missed.order_by('-date', '-start_time'), 20).get_page(request.GET.get('page'))
    today = timezone.localdate()
    for appointment in page_obj:
        appointment.time_since_missed = (today - appointment.date).days
        appointment.days_since_last_visit = (
            (today - timezone.localtime(appointment.last_visit).date()).days if appointment.last_visit else None)
    return render(request, 'appointments/missed_appointments.html', {
        'page_obj': page_obj, 'show_all': show_all, 'rates': services.missed_rates(),
        'reminder_form': MissedReminderForm(), 'active_tab': 'missed_appointments'})


@login_required
@require_POST
def missed_reminder_add(request, pk):
    appointment = get_object_or_404(Appointment, pk=pk)
    form = MissedReminderForm(request.POST)
    if form.is_valid():
        form.instance.appointment, form.instance.author = appointment, request.user
        form.save()
        messages.success(request, f"Relance de {appointment.patient} notée.")
    else:
        messages.error(request, "Relance non enregistrée : vérifiez le moyen et le résultat.")
    return _back(request, 'appointments:missed_appointments_list')


# --- Réglages de l'agenda ---

@login_required
def setup(request):
    """Motifs, salles et organismes d'assurance. Réservé à l'administrateur."""
    data = request.POST if request.method == 'POST' else None
    kinds = KindFormSet(data, prefix='kind', queryset=AppointmentType.objects.all())
    rooms = RoomFormSet(data, prefix='room', queryset=Room.objects.all())
    insurers = InsurerFormSet(data, prefix='insurer', queryset=Insurer.objects.all())
    if request.method == 'POST' and all([kinds.is_valid(), rooms.is_valid(), insurers.is_valid()]):
        with transaction.atomic():
            for formset in (kinds, rooms, insurers):
                formset.save()
        messages.success(request, "Réglages enregistrés.")
        return redirect('appointments:setup')
    return render(request, 'appointments/setup.html', {'sections': [
        ('Motifs de rendez-vous', "Chaque motif a sa durée.", kinds),
        ('Salles', "", rooms),
        ("Organismes d'assurance", "Le tarif par assurance se règle dans la fiche de chaque acte.", insurers)]})


@login_required
def doctor_schedule(request, user_id):
    """Horaires et congés d'un médecin : lui-même, ou l'administrateur."""
    doctor = get_object_or_404(UserProfile, pk=user_id, user_type__in=PRESCRIBERS)
    if request.user != doctor and not is_admin(request.user):
        raise PermissionDenied
    schedule = DoctorSchedule.objects.filter(doctor=doctor).first() or DoctorSchedule(doctor=doctor)
    adding_leave = request.method == 'POST' and request.POST.get('action') == 'leave'
    form = ScheduleForm(request.POST if request.method == 'POST' and not adding_leave else None, instance=schedule)
    leave_form = LeaveForm(request.POST if adding_leave else None, instance=DoctorLeave(doctor=doctor))
    if request.method == 'POST':
        if adding_leave and leave_form.is_valid():
            leave = leave_form.save()
            messages.success(request, "Congé enregistré.")
            count = doctor.doctor_appointments.filter(
                date__range=(leave.first_day, leave.last_day), status__in=Appointment.EXPECTED).count()
            if count:
                messages.warning(request, f"Attention, {count} rendez-vous sont déjà prévus pendant ce congé.")
            return redirect('appointments:doctor_schedule', user_id=user_id)
        if not adding_leave and form.is_valid():
            form.save()
            messages.success(request, "Horaires enregistrés.")
            return redirect('appointments:doctor_schedule', user_id=user_id)
    return render(request, 'appointments/doctor_schedule.html', {
        'doctor': doctor, 'form': form, 'leave_form': leave_form,
        'leaves': doctor.leaves.filter(last_day__gte=timezone.localdate() - timedelta(days=30))})


@login_required
@require_POST
def leave_delete(request, leave_id):
    leave = get_object_or_404(DoctorLeave, pk=leave_id)
    if request.user != leave.doctor and not is_admin(request.user):
        raise PermissionDenied
    leave.delete()
    messages.success(request, "Congé retiré.")
    return redirect('appointments:doctor_schedule', user_id=leave.doctor_id)


@login_required
def search_patients(request):
    """Patients trouvés, en JSON, pour les champs de recherche."""
    query = request.GET.get('q', '').strip()
    patients = Patient.objects.filter(patient_search(query), archived_at__isnull=True).order_by(
        'last_name', 'first_name')[:20] if query else []
    return JsonResponse([{
        'id': patient.id,
        'name': f"{patient.first_name} {patient.last_name}",
        'detail': f"né(e) le {patient.date_of_birth:%d/%m/%Y} · dossier n° {patient.pk}",
        'url': reverse('medical_records:patient_detail', args=[patient.pk]),
    } for patient in patients], safe=False)

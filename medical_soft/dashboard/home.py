"""Contenu de l'accueil, selon le rôle."""
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.db.models import Q, Sum
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessLog, LoginFailure
from accounts.permissions import ACCOUNTANT, NURSE, SECRETARY, can_prescribe, can_see_revenue, is_admin, is_care_staff
from accounts.two_factor import active_device, is_concerned
from analyses.services import unread_orders
from appointments.models import Appointment
from appointments.services import mark_missed
from billing.reports import home_figures
from billing.services import unpaid_patients
from dashboard.day_strip import day_strip
from lab_import.services import waiting as waiting_lab_messages
from medical_records.allergies import known_allergies
from medical_records.dossier import due_vaccinations
from medical_records.models import Consultation, WaitingList
from messaging.models import Task
from prescriptions.services import ending_treatments
from system.backup import backup_state

TODO_SHOWN = 8   # les suivants sont repliés
TODO_LOADED = 50  # par sorte ; la page des résultats à lire les montre tous


def _todo(rank, level, pill, text, url, action, patient=None, title='', task=None):
    return {'rank': rank, 'level': level, 'pill': pill, 'text': text, 'url': url, 'action': action,
            'patient': patient, 'title': title, 'task': task}


def _result_text(order):
    """Les valeurs signalées, sinon le nom des analyses."""
    results = [result for result in order.test_results.all() if result.test_result]
    flagged = sorted((result for result in results if result.flag not in ('', 'normal')),
                     key=lambda result: not result.is_critical)
    if flagged:
        text = ', '.join(f'{result.medical_test.name_fr} {result.display}'
                         f'{f" (normale : {result.normal_text})" if result.normal_text else ""}' for result in flagged[:3])
        if len(flagged) > 3:
            text += f' et {len(flagged) - 3} autre{"s" if len(flagged) > 4 else ""}'
    else:
        text = ', '.join(result.medical_test.name_fr for result in results[:3]) or order.get_kind_display()
        if results and all(result.flag == 'normal' for result in results):
            text += ', valeurs normales'
    return f'{text}, reçu le {timezone.localtime(order.received_at):%d/%m à %H:%M}'


def todo_list(context, today):
    """Tout ce qui attend une action, le plus grave en premier."""
    items = []
    for order in context.get('results') or []:
        rank, level, pill = ((0, 'danger', 'Critique') if order.has_critical else
                             (2, 'warning', 'Urgent') if order.urgent else (6, 'info', 'À lire'))
        items.append(_todo(rank, level, pill, _result_text(order),
                           reverse('analyses:analyses_test_detail', args=[order.pk]), 'Lire le résultat', order.patient))
    for task in context['my_tasks']:
        items.append(_todo(*((1, 'warning', 'En retard') if task.is_late else (4, 'info', "Aujourd'hui")),
                           f'Tâche : {task.title}' if task.patient else f'Tâche pour le {task.due_on:%d/%m}',
                           reverse('messaging:task_list'), '', task.patient, task.title, task))
    for patient in context.get('ending_treatments', []):
        late = patient.treatment_until < today
        items.append(_todo(1 if late else 3, 'warning', 'Terminé' if late else f'Avant le {patient.treatment_until:%d/%m}',
                           f'Traitement au long cours {"terminé" if late else "à renouveler avant"} le {patient.treatment_until:%d/%m/%Y}',
                           reverse('medical_records:patient_detail', args=[patient.pk]), 'Voir le dossier', patient))
    for vaccination in context.get('due_vaccines', []):
        late = vaccination.next_due_on < today
        items.append(_todo(5 if late else 7, 'warning' if late else 'info', 'En retard' if late else f'Le {vaccination.next_due_on:%d/%m}',
                           f'Vaccin {vaccination.vaccine}, rappel prévu le {vaccination.next_due_on:%d/%m/%Y}',
                           reverse('medical_records:patient_detail', args=[vaccination.patient_id]) + '#vaccinations-list',
                           'Voir le vaccin', vaccination.patient))
    for visit in context.get('forgotten_visits', []):
        items.append(_todo(4, 'warning', 'Restée ouverte',
                           f'Consultation du {timezone.localtime(visit.started_at):%d/%m/%Y} avec {visit.doctor.display_name}, jamais terminée',
                           reverse('medical_records:consultation_page', args=[visit.pk]), 'Ouvrir', visit.patient))
    count = context.get('lab_messages_count')
    if count:
        plural = 's' if count > 1 else ''
        items.append(_todo(2, 'warning', 'À rattacher', 'Le patient n\'a pas été reconnu avec certitude',
                           reverse('lab_import:list'), 'Les voir', title=f'{count} compte{plural} rendu{plural} du laboratoire'))
    return sorted(items, key=lambda item: item['rank'])


def _care_context(user):
    now = timezone.localtime()
    today = now.date()
    midnight = timezone.make_aware(datetime.combine(today, datetime.min.time()))
    mark_missed()
    everyone = Appointment.objects.filter(date=today).exclude(status='cancelled')
    appointments = everyone
    if can_prescribe(user):
        # Comme « Ma journée » : ses rendez-vous et ceux qui n'ont pas de médecin.
        appointments = appointments.filter(Q(doctor=user) | Q(doctor=None))
    appointments = list(appointments.select_related('patient').order_by('start_time', 'pk'))

    booked = {}
    for patient, start in everyone.exclude(status='missed').order_by('-start_time').values_list('patient_id', 'start_time'):
        booked[patient] = start
    waiting = list(WaitingList.objects.select_related('patient'))
    for entry in waiting:
        entry.booked_at = booked.get(entry.patient_id)

    visits = list(Consultation.objects.filter(status='in_progress').select_related(
        'patient', 'doctor').order_by('-started_at'))
    current = [visit for visit in visits if visit.started_at >= midnight]
    # Un médecin voit d'abord la sienne ; les autres voient toutes celles du cabinet.
    mine = [visit for visit in current if visit.doctor_id == user.pk] if can_prescribe(user) else current
    main = mine[0] if mine else None
    if main:
        main.minutes = int((now - main.started_at).total_seconds() // 60)
        main.allergies = known_allergies(main.patient)
    treatments, vaccines = ending_treatments(), due_vaccinations()
    return {
        'today_appointments': appointments,
        'day_strip': day_strip(appointments, now),
        'next_appointment': next((item for item in appointments if item.status in ('scheduled', 'confirmed') and item.start_time >= now.time()), None),
        'waiting_entries': waiting,
        'open_consultations': visits,
        'main_visit': main,
        'other_visits': [visit for visit in current if visit is not main],
        'forgotten_visits': [visit for visit in visits if visit.started_at < midnight],
        'lab_messages_count': waiting_lab_messages().count(),
        'ending_treatments': treatments[:TODO_LOADED],
        'due_vaccines': vaccines[:TODO_LOADED],
    }


def home_context(user):
    today = timezone.localdate()
    context = {'my_tasks': Task.objects.filter(
        assigned_to=user, done_at=None, due_on__lte=today).select_related('patient')}
    if can_see_revenue(user):
        context['revenue'] = home_figures()
    context['suggest_two_factor'] = is_concerned(user) and active_device(user) is None
    if is_care_staff(user):
        context.update(_care_context(user))
    if can_prescribe(user) or user.user_type == NURSE:
        results = unread_orders().prefetch_related('test_results__medical_test')
        context['results'], context['results_count'] = results[:TODO_LOADED], results.count()
    if can_prescribe(user) or user.user_type in (SECRETARY, ACCOUNTANT):
        patients = unpaid_patients()
        context['unpaid_patients'] = patients[:5]
        context['unpaid_count'] = patients.count()
        context['unpaid_total'] = patients.aggregate(total=Sum('total_unpaid'))['total'] or 0
    if is_admin(user):
        context['backup'] = backup_state()
        since = timezone.now() - timedelta(days=1)
        accounts = get_user_model().objects.filter(is_active=True)
        context['admin_stats'] = {
            'accounts': accounts.count(),
            'login_failures': LoginFailure.objects.filter(failed_at__gte=since).count(),
            'denied': AccessLog.objects.filter(action='denied', at__gte=since).count(),
        }
    todo = todo_list(context, today)
    context['todo'], context['todo_more'] = todo[:TODO_SHOWN], todo[TODO_SHOWN:]
    return context

"""Contenu de l'accueil, selon le rôle."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone

from accounts.models import AccessLog, LoginFailure
from accounts.permissions import ACCOUNTANT, NURSE, SECRETARY, can_prescribe, can_see_revenue, is_admin, is_care_staff
from analyses.services import unread_orders
from appointments.models import Appointment
from accounts.two_factor import active_device, is_concerned
from appointments.services import mark_missed
from billing.reports import home_figures
from billing.services import unpaid_patients
from medical_records.dossier import due_vaccinations
from medical_records.models import Consultation, WaitingList
from messaging.models import Task
from lab_import.services import waiting as waiting_lab_messages
from prescriptions.services import ending_treatments
from system.backup import backup_state

def home_context(user):
    context = {'my_tasks': Task.objects.filter(
        assigned_to=user, done_at=None, due_on__lte=timezone.localdate()).select_related('patient')}
    if can_see_revenue(user):
        context['revenue'] = home_figures()
    context['suggest_two_factor'] = is_concerned(user) and active_device(user) is None
    if is_care_staff(user):
        mark_missed()
        context['lab_messages_count'] = waiting_lab_messages().count()
        context['today_appointments'] = Appointment.objects.filter(
            date=timezone.localdate()).exclude(status='cancelled').select_related('patient').order_by('start_time')
        context['waiting_entries'] = WaitingList.objects.select_related('patient')
        context['open_consultations'] = Consultation.objects.filter(
            status='in_progress').select_related('patient', 'doctor').order_by('-started_at')
        treatments, vaccines = ending_treatments(), due_vaccinations()
        context['ending_treatments'], context['ending_treatments_count'] = treatments[:5], treatments.count()
        context['due_vaccines'], context['due_vaccines_count'] = vaccines[:5], vaccines.count()
    if can_prescribe(user) or user.user_type == NURSE:
        results = unread_orders()
        context['results'], context['results_count'] = results[:10], results.count()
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
    return context

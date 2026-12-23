"""Contenu de l'accueil, selon le rôle."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Max, Sum
from django.utils import timezone

from accounts.models import AccessLog, LoginFailure
from accounts.permissions import ACCOUNTANT, NURSE, SECRETARY, can_prescribe, is_admin, is_care_staff
from analyses.models import AnalysesTest
from appointments.models import Appointment
from billing.services import unpaid_patients
from medical_records.dossier import due_vaccinations
from medical_records.models import Consultation, WaitingList
from prescriptions.services import ending_treatments

RESULTS_DAYS = 7


def recent_results():
    """Demandes d'analyses dont un résultat a été saisi ces derniers jours."""
    since = timezone.now() - timedelta(days=RESULTS_DAYS)
    return AnalysesTest.objects.filter(
        test_results__updated_at__gte=since, test_results__test_result__gt='',
    ).annotate(received_at=Max('test_results__updated_at')).select_related('patient').order_by('-received_at')


def home_context(user):
    context = {'results_days': RESULTS_DAYS}
    if is_care_staff(user):
        context['today_appointments'] = Appointment.objects.filter(
            date=timezone.localdate()).exclude(status='cancelled').select_related('patient').order_by('start_time')
        context['waiting_entries'] = WaitingList.objects.select_related('patient').order_by('added_at')
        context['open_consultations'] = Consultation.objects.filter(
            status='in_progress').select_related('patient', 'doctor').order_by('-started_at')
        treatments, vaccines = ending_treatments(), due_vaccinations()
        context['ending_treatments'], context['ending_treatments_count'] = treatments[:5], treatments.count()
        context['due_vaccines'], context['due_vaccines_count'] = vaccines[:5], vaccines.count()
    if can_prescribe(user) or user.user_type == NURSE:
        context['results'] = recent_results()[:10]
    if can_prescribe(user) or user.user_type in (SECRETARY, ACCOUNTANT):
        patients = unpaid_patients()
        context['unpaid_patients'] = patients[:5]
        context['unpaid_count'] = patients.count()
        context['unpaid_total'] = patients.aggregate(total=Sum('total_unpaid'))['total'] or 0
    if is_admin(user):
        since = timezone.now() - timedelta(days=1)
        accounts = get_user_model().objects.filter(is_active=True)
        context['admin_stats'] = {
            'accounts': accounts.count(),
            'login_failures': LoginFailure.objects.filter(failed_at__gte=since).count(),
            'denied': AccessLog.objects.filter(action='denied', at__gte=since).count(),
        }
    return context

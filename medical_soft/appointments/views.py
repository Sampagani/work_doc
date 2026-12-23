
# appointments/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from accounts.permissions import is_care_staff
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Q, Subquery, OuterRef, Max, ExpressionWrapper, F, DurationField
from django.urls import reverse
from django.utils import timezone
from datetime import datetime, timedelta, date # Import date for type hinting and clarity
from .forms import AppointmentForm
from .models import Appointment
from .services import overlapping_appointments
from dashboard.models import ClinicSettings
from medical_records.search import patient_search
from medical_records.models import Patient, Consultation
from django.http import JsonResponse, Http404


def get_calendar_data(week_offset=0):
    """La semaine affichée, depuis le premier jour choisi dans les réglages du cabinet."""
    today = timezone.localdate()
    clinic = ClinicSettings.load()
    week_start = today - timedelta(days=(today.weekday() - clinic.first_weekday) % 7)
    try:
        week_offset = int(week_offset)
        current_week_start = week_start + timedelta(weeks=week_offset)
        current_week_start + timedelta(days=6)
    except (ValueError, OverflowError):  # adresse modifiée à la main : semaine en cours
        week_offset, current_week_start = 0, week_start
    days_of_week = [current_week_start + timedelta(days=i) for i in range(7)]
    return {
        'days_of_week': days_of_week,
        'current_week_start': current_week_start,
        'week_offset': week_offset,
        'closed_weekdays': clinic.closed_weekdays,
    }

@login_required
def appointment_list(request):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')

    query = request.GET.get('q', '')
    today = timezone.localdate()

    # Subquery to get the latest consultation date for each patient
    latest_consultation_date = Subquery(
        Consultation.objects.filter(
            patient=OuterRef('patient'),
            status='completed' # Only consider completed consultations as "visits"
        ).order_by('-started_at__date').values('started_at__date')[:1]
    )

    # Base queryset for appointments
    appointments_qs = Appointment.objects.select_related('patient').annotate(
        last_visit_date=latest_consultation_date,
        days_since_last_visit=ExpressionWrapper(
            (date.today() - F('last_visit_date')),
            output_field=DurationField()
        )
    ).order_by('date', 'start_time') # Efficiently fetch patient

    if query:
        appointments_qs = appointments_qs.filter(
            Q(patient__first_name__icontains=query) |
            Q(patient__last_name__icontains=query)
            # Removed date__gte=today from here to allow searching past appointments if needed for the list
            # but the calendar will naturally show current/future weeks.
            # If you strictly want the list to also be only future, add it back.
        )

    # Get calendar data
    calendar_data = get_calendar_data(request.GET.get('week', 0))

    # Organize appointments for the calendar view
    # Organize appointments for the calendar view
    # Filter appointments specifically for the calendar's date range
    calendar_appointments_qs = Appointment.objects.select_related('patient').annotate(
        last_visit_date=latest_consultation_date,
        days_since_last_visit=ExpressionWrapper(
            (date.today() - F('last_visit_date')),
            output_field=DurationField()
        )
    ).filter(
        date__range=[calendar_data['days_of_week'][0], calendar_data['days_of_week'][-1]]
    ).order_by('date', 'start_time')

    # If there's a search query, apply it to calendar appointments as well
    if query:
        calendar_appointments_qs = calendar_appointments_qs.filter(
            Q(patient__first_name__icontains=query) |
            Q(patient__last_name__icontains=query)
        )

    appointments_by_day = {day: [] for day in calendar_data['days_of_week']}
    for appt in calendar_appointments_qs: # Use the calendar-specific, potentially searched, queryset
        if appt.date in appointments_by_day: # Ensure date is in the current calendar week
            appointments_by_day[appt.date].append(appt)

    # Un jour fermé n'est affiché que s'il contient un rendez-vous.
    calendar_data['days_of_week'] = [
        day for day in calendar_data['days_of_week']
        if appointments_by_day[day] or day.weekday() not in calendar_data['closed_weekdays']
    ]


    # Handle pagination for the main list (which is already filtered by 'q' if query exists)
    # Filter the main list for display to be from today onwards if not searching,
    # or all matching if searching (user might want to find a past appointment)
    list_display_qs = appointments_qs
    if not query: # If not searching, only show appointments from today onwards in the list
        list_display_qs = appointments_qs.filter(date__gte=today)
    else: # If searching, show all matching appointments (past and future)
        list_display_qs = appointments_qs # Already filtered by name

    paginator = Paginator(list_display_qs.order_by('-date', '-start_time'), 10) # Order for list display
    page_number = request.GET.get('page', 1) # Default to 1 if 'page' is not present
    try:
        page_obj = paginator.page(page_number)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)


    context = {
        'page_obj': page_obj,       # Paginated list, filtered by search query
        'query': query,
        'appointments_by_day': appointments_by_day, # Calendar data, also filtered by search query for its week
        'days_of_week': calendar_data['days_of_week'],
        'current_week_start': calendar_data['current_week_start'],
        'week_offset': calendar_data['week_offset']
    }

    return render(request, 'appointments/appointment_list.html', context)


from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Q
from django.utils import timezone
from datetime import datetime, timedelta # Ensure datetime is imported here too
from .forms import AppointmentForm
from .models import Appointment
from medical_records.models import Patient, Consultation
from django.http import JsonResponse, Http404


# ... (get_calendar_data and appointment_list remain the same) ...

def warn_if_overlapping(request, appointment):
    clinic = ClinicSettings.load()
    if appointment.status == 'scheduled' and (
            appointment.date.weekday() in clinic.closed_weekdays
            or appointment.start_time < clinic.opening_time or appointment.start_time >= clinic.closing_time):
        messages.warning(request, "Attention, ce rendez-vous est en dehors des horaires du cabinet.")
    others = overlapping_appointments(
        appointment.date, appointment.start_time, appointment.end_time, exclude_pk=appointment.pk
    ).select_related('patient')
    if appointment.status == 'scheduled' and others:
        names = ', '.join(f"{other.patient} ({other.start_time:%H:%M})" for other in others)
        messages.warning(request, f"Attention, ce créneau chevauche déjà : {names}.")


@login_required
def appointment_add(request):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ajouter un rendez-vous.")
        return redirect('home')

    selected_patient = None
    patient_id_get = request.GET.get('patient')

    if patient_id_get:
        try:
            selected_patient = get_object_or_404(Patient, pk=patient_id_get, archived_at__isnull=True)
        except (ValueError, Http404):
            messages.error(request, "Patient introuvable.")
            return redirect('appointments:appointment_list')

    if request.method == 'POST':
        # If a patient was pre-selected via GET, their ID should be in a hidden field
        # handled by the form's __init__ if widget was changed to HiddenInput.
        # Or, if we kept preselected_patient_id hidden input in template:
        # preselected_patient_id = request.POST.get('preselected_patient_id')

        form = AppointmentForm(request.POST) # Pass request.POST directly

        # The form's 'patient' field (even if hidden) should get its value from POST.
        # If 'patient' was made a HiddenInput and correctly received initial value,
        # it will be in request.POST.

        if form.is_valid():
            appointment = form.save(commit=False)
            
            # If patient was set via HiddenInput from initial data, it's already on form.cleaned_data
            # If there was a scenario where patient was NOT part of the form (e.g. field removed)
            # then you'd assign it here:
            # if selected_patient and not appointment.patient_id:
            #     appointment.patient = selected_patient
            
            appointment.save()
            messages.success(request, 'Rendez-vous enregistré.')
            warn_if_overlapping(request, appointment)
            return redirect('appointments:appointment_list')
        else:
            # Form is invalid, re-render with errors
            # The form's __init__ will again handle the patient field display
            # based on whether 'selected_patient' (from GET) is passed in 'initial'.
            patient_search_query = request.POST.get('patient_search', '') # For non-preselected case
            patients_qs = [] # Renamed from patients to avoid conflict if selected_patient is None
            if not selected_patient and patient_search_query: # Only search if no patient is pre-selected
                 patients_qs = Patient.objects.filter(archived_at__isnull=True).filter(
                    Q(first_name__icontains=patient_search_query) |
                    Q(last_name__icontains=patient_search_query)
                 )
            # If form is invalid, re-initialize it with initial data if a patient was pre-selected via GET
            # This ensures the patient field is correctly hidden on re-render.
            initial_data_for_error = {}
            if selected_patient:
                initial_data_for_error['patient'] = selected_patient.pk
            
            # Re-create the form instance with initial data for proper field handling on error
            # AND pass the POST data to show errors and keep user input
            # And pass the original instance if we were editing (not applicable here for 'add')
            form_with_errors = AppointmentForm(request.POST, initial=initial_data_for_error)


            return render(request, 'appointments/appointment_form.html', {
                'form': form_with_errors, # Use the re-initialized form
                'form_type': 'Add',
                'selected_patient': selected_patient, # For display purposes in template
                'patients': patients_qs, # Search results if applicable
                'patient_search_query': patient_search_query,
            })

    else:  # GET request
        initial_data = {}
        if selected_patient:
            initial_data['patient'] = selected_patient.pk
        form = AppointmentForm(initial=initial_data)

    return render(request, 'appointments/appointment_form.html', {
        'form': form,
        'form_type': 'Add',
        'selected_patient': selected_patient,
    })



@login_required
def appointment_detail(request, pk):
    # (appointment_detail view remains the same)
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')
    
    appointment = get_object_or_404(Appointment, pk=pk)
    return render(request, 'appointments/appointment_detail.html', {'appointment': appointment})

@login_required
def appointment_edit(request, pk):
    # (appointment_edit view remains the same)
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas de modifier un rendez-vous.")
        return redirect('home')
    
    appointment = get_object_or_404(Appointment, pk=pk)
    if request.method == 'POST':
        form = AppointmentForm(request.POST, instance=appointment)
        if form.is_valid():
            appointment = form.save()
            messages.success(request, 'Rendez-vous modifié.')
            warn_if_overlapping(request, appointment)
            return redirect('appointments:appointment_list')
    else:
        form = AppointmentForm(instance=appointment)
    
    return render(request, 'appointments/appointment_form.html', {
        'form': form,
        'form_type': 'Edit',
        'appointment': appointment
    })

@login_required
def appointment_delete(request, pk):
    # (appointment_delete view remains the same)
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
    # (appointment_status_update view remains the same)
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas cette action.")
        return redirect('home')
    
    appointment = get_object_or_404(Appointment, pk=pk)
    if status not in dict(Appointment.STATUS_CHOICES):
        messages.error(request, "Statut de rendez-vous inconnu.")
        return redirect('appointments:appointment_list')
    appointment.status = status
    appointment.save()
    messages.success(request, f"Rendez-vous marqué « {appointment.get_status_display()} ».")
    return redirect('appointments:appointment_list')


@login_required
def missed_appointments_list(request):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')

    # Subquery to get the latest consultation date for each patient
    latest_consultation_date = Subquery(
        Consultation.objects.filter(
            patient=OuterRef('patient'),
            status='completed'
        ).order_by('-started_at__date').values('started_at__date')[:1]
    )

    missed_appointments = Appointment.objects.filter(status='missed').select_related('patient').annotate(
        last_visit_date=latest_consultation_date,
        days_since_last_visit=ExpressionWrapper(
            (date.today() - F('last_visit_date')),
            output_field=DurationField()
        )
    )

    # Get patient IDs from the missed appointments
    patient_ids = missed_appointments.values_list('patient_id', flat=True)

    # Find consultations that occurred on the same day as ANY of the missed appointments
    # for the patients in question.
    patients_with_same_day_consultation = Consultation.objects.filter(
        patient_id__in=patient_ids,
        started_at__date__in=missed_appointments.values_list('date', flat=True)
    ).values_list('patient_id', flat=True)

    # Exclude patients who have consultations on the same day as their missed appointments.
    missed_appointments = missed_appointments.exclude(patient_id__in=patients_with_same_day_consultation)

    # Calculate time since missed appointment (already done for days_since_last_visit, but keeping this for missed_appointment specific days)
    for appointment in missed_appointments:
        time_difference = timezone.localdate() - appointment.date
        appointment.time_since_missed = time_difference.days  # Store the days since missed
        # Convert days_since_last_visit from timedelta to days for easier template use
        if appointment.days_since_last_visit:
            appointment.days_since_last_visit_value = appointment.days_since_last_visit.days
        else:
            appointment.days_since_last_visit_value = None

    return render(request, 'appointments/missed_appointments.html', {
        'missed_appointments': missed_appointments,
        'active_tab': 'missed_appointments'
    })

@login_required
def search_patients(request):
    """
    Searches for patients based on a query and returns JSON data.
    """
    query = request.GET.get('q', '').strip()
    results = []
    if query:
        patients = Patient.objects.filter(patient_search(query), archived_at__isnull=True).order_by('last_name', 'first_name')[:20]
        for patient in patients:
            results.append({
                'id': patient.id,
                'name': f"{patient.first_name} {patient.last_name}",
                'detail': f"né(e) le {patient.date_of_birth:%d/%m/%Y} · dossier n° {patient.pk}",
                'url': reverse('medical_records:patient_detail', args=[patient.pk]),
            })
    return JsonResponse(results, safe=False)

# medical_records/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from .charts import vitals_series
from .forms import ECGForm, AllergyForm, AllergyFormSet, EMPTY_ALLERGIES, PatientForm, MedicalHistoryForm, VitalsForm, ExaminationForm, TestOrderForm, MedicalActForm, ScheduleAfterAnalysisForm
from .models import Allergy, Patient, WaitingList, MedicalHistory, Consultation, MedicalTest, MedicalAct, TestOrder, ConsultationAct, Medicine, ECG, ConsultationFile, ConsultationTemplate, DiagnosisCode
from django.db.models import Count, Q, Max, OuterRef, Subquery, Prefetch
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.http import HttpResponseBadRequest, JsonResponse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.http import require_POST
from accounts.audit import note_export
from accounts.models import UserProfile
from accounts.permissions import NURSE, NURSE_FORBIDDEN_ACTIONS, can_prescribe, is_admin, is_care_staff
from .allergies import known_allergies, normalize
from .dossier import visit_matches
from .search import parse_day, patient_search, same_person
from .services import (
    EXAMINATION_FIELDS, delete_patient_permanently, patient_contents, set_diagnoses, unsaved_drafts)
from .spreadsheet import excel_response
from .validators import validate_medical_file
from .vitals import abnormal_vitals
from django.utils import timezone
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json
from datetime import timedelta
from itertools import zip_longest
from appointments.models import Appointment
from appointments.services import first_free_slot, follow_patient
from analyses.models import AnalysesTest, LabDocument, MedicalTestResult
from analyses.services import kidney_function, result_series, save_results
from billing.services import UnpricedActError, close_consultation, patient_balance
from prescriptions.models import Prescription, PrescriptionItem
from django.utils.safestring import mark_safe
import random


def _patient_filters(request):
    """Patients choisis par la recherche et les filtres de la liste, pour la page et pour l'export."""
    query = request.GET.get('q', '').strip()
    show_archived = request.GET.get('archived') == '1'
    now = timezone.now()

    latest_consultation_date = Consultation.objects.filter(
        patient=OuterRef('pk')
    ).order_by('-started_at').values('started_at')[:1]
    visible_patients = Patient.objects.filter(archived_at__isnull=not show_archived).annotate(
        last_visit=Subquery(latest_consultation_date))

    # Les filtres et leurs compteurs portent sur tous les patients, pas sur la page affichée.
    filters = {
        'recent': ('Vus depuis moins de 30 jours', Q(last_visit__gt=now - timedelta(days=30))),
        'overdue': ('Non vus depuis 90 jours', Q(last_visit__lte=now - timedelta(days=90))),
        'waiting': ("Salle d'attente", Q(waiting_list_entry__isnull=False)),
        'new': ('Jamais vus', Q(last_visit__isnull=True)),
    }
    counts = visible_patients.aggregate(
        all=Count('pk'), **{name: Count('pk', filter=condition) for name, (_, condition) in filters.items()})
    active_filter = request.GET.get('f') if request.GET.get('f') in filters else 'all'

    patients = visible_patients.select_related('waiting_list_entry')
    if query:
        patients = patients.filter(patient_search(query)).order_by('last_name', 'first_name', 'pk')
    else:
        patients = patients.order_by('-id')
    if active_filter != 'all':
        patients = patients.filter(filters[active_filter][1])
    return patients, filters, counts, active_filter, query, show_archived


@login_required
def patient_list(request):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')

    patients, filters, counts, active_filter, query, show_archived = _patient_filters(request)
    today = timezone.localdate()

    def add_days_since_last_visit(patient, last_visit):
        patient.days_since_last_visit = (
            (today - timezone.localtime(last_visit).date()).days if last_visit else None)

    waiting_list = list(WaitingList.objects.select_related('patient').annotate(
        last_visit=Subquery(Consultation.objects.filter(
            patient=OuterRef('patient')).order_by('-started_at').values('started_at')[:1])))
    for entry in waiting_list:
        add_days_since_last_visit(entry.patient, entry.last_visit)

    page = request.GET.get('page', 1)
    paginator = Paginator(patients, 15)
    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = None

    if page_obj:
        for patient in page_obj:
            add_days_since_last_visit(patient, patient.last_visit)
        elided_page_range = paginator.get_elided_page_range(number=page_obj.number, on_each_side=2, on_ends=1)
    else:
        elided_page_range = []

    context = {
        'page_obj': page_obj,
        'query': query,
        'waiting_list': waiting_list,
        'filter_choices': [('all', 'Tous', counts['all'])] + [
            (name, label, counts[name]) for name, (label, _) in filters.items()],
        'counts': counts,
        'active_filter': active_filter,
        'elided_page_range': elided_page_range,
        'show_archived': show_archived,
    }
    return render(request, 'medical_records/patient_list.html', context)


@login_required
def patient_export(request):
    """Liste des patients vers Excel, avec les filtres de la page. Réservé au médecin et noté dans le journal."""
    patients = list(_patient_filters(request)[0].select_related('insurer'))
    note_export(request, f"{len(patients)} patients")
    return excel_response('patients', 'Patients', [
        'Dossier', 'Nom', 'Prénom', 'Naissance', 'Sexe', 'Téléphone', 'Adresse', 'Assurance', "N° d'assuré",
        'Prise en charge (%)', 'Dernière visite'],
        [[patient.pk, patient.last_name, patient.first_name, patient.date_of_birth, patient.get_gender_display(),
          patient.phone_number, patient.address, patient.insurer.name if patient.insurer else '',
          patient.insurance_number, patient.coverage_rate,
          timezone.localtime(patient.last_visit).date() if patient.last_visit else None] for patient in patients])


@login_required
def patient_add(request):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')
    if request.method == 'POST':
        form = PatientForm(request.POST, request.FILES)
        allergy_formset = AllergyFormSet(
            request.POST if 'allergy-TOTAL_FORMS' in request.POST else EMPTY_ALLERGIES,
            queryset=Allergy.objects.none(), prefix='allergy')
        if form.is_valid() and allergy_formset.is_valid():
            duplicates = [] if 'confirm_duplicate' in request.POST else same_person(
                form.cleaned_data['first_name'], form.cleaned_data['last_name'], form.cleaned_data['date_of_birth'])
            if duplicates:
                return render(request, 'medical_records/patient_form.html', {
                    'form': form, 'form_type': 'Add', 'allergy_formset': allergy_formset, 'duplicates': duplicates})
            patient = form.save()
            for allergy in allergy_formset.save(commit=False):
                allergy.patient = patient
                allergy.created_by = request.user
                allergy.save()
            messages.success(request, f'Patient {patient.first_name} {patient.last_name} ajouté.')
            
            next_action = request.POST.get('next_action', 'list')
            if next_action == 'consultation' and can_prescribe(request.user):
                return _open_consultation(request, patient)
            elif next_action == 'waiting':
                WaitingList.objects.create(patient=patient)
                follow_patient(patient, 'arrived')
                messages.info(request, f"{patient.first_name} {patient.last_name} est en salle d'attente.")
                return redirect('medical_records:patient_list')
            else:
                return redirect('medical_records:patient_list')
        else:
            messages.error(request, 'Corrigez les erreurs ci-dessous.')
    else:
        form = PatientForm()
        allergy_formset = AllergyFormSet(queryset=Allergy.objects.none(), prefix='allergy')
    return render(request, 'medical_records/patient_form.html',
                  {'form': form, 'form_type': 'Add', 'allergy_formset': allergy_formset})


@login_required
def patient_detail(request, pk):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')
    patient = get_object_or_404(Patient, pk=pk)
    medical_history = getattr(patient, 'medical_history', None)

    last_analyses_test = AnalysesTest.objects.filter(patient=patient, kind='lab').order_by('-created_at').first()
    pending_results = last_analyses_test.test_results.filter(
        Q(test_result=None) | Q(test_result='')).select_related('medical_test') if last_analyses_test else []

    if request.method == 'POST':
        if 'medical_history_form_submitted' in request.POST:
            medical_history_form = MedicalHistoryForm(request.POST, instance=medical_history, patient=patient)
            if medical_history_form.is_valid():
                if medical_history:
                    medical_history_form.save()
                else:
                    new_medical_history = medical_history_form.save(commit=False)
                    new_medical_history.patient = patient
                    new_medical_history.save()
                messages.success(request, 'Antécédents enregistrés.')
                return redirect('medical_records:patient_detail', pk=pk)
            else:
                form = PatientForm(instance=patient)
                return render(request, 'medical_records/patient_form.html',
                              {'form': form, 'form_type': 'Edit', 'patient': patient,
                               'medical_history_form': medical_history_form})
        elif 'analyses_results_form_submitted' in request.POST and last_analyses_test:
            texts = {result.pk: request.POST.get(f'test_result_{result.pk}', '') for result in pending_results}
            for warning in save_results(last_analyses_test, texts, request.user):
                messages.warning(request, warning)
            messages.success(request, "Résultats d'analyses enregistrés.")
            return redirect('medical_records:patient_detail', pk=pk)
        else:
            form = PatientForm(request.POST, request.FILES, instance=patient)
            medical_history_form = MedicalHistoryForm(instance=medical_history, patient=patient)
            if form.is_valid():
                form.save()
                messages.success(request, 'Patient enregistré.')
                return redirect('medical_records:patient_detail', pk=pk)
            else:
                return render(request, 'medical_records/patient_form.html',
                              {'form': form, 'form_type': 'Edit', 'patient': patient,
                               'medical_history_form': medical_history_form})
    else:
        form = PatientForm(instance=patient)
        medical_history_form = MedicalHistoryForm(instance=medical_history, patient=patient)

    return render(request, 'medical_records/patient_detail.html', {
        'patient': patient,
        'consultations': patient.patient_consultations.select_related('doctor').order_by('-started_at'),
        'medical_history_form': medical_history_form,
        'form': form,
        'results': pending_results,
        'kidney': kidney_function(patient),
        'balance': patient_balance(patient),
        'tasks': patient.tasks.filter(done_at=None).select_related('assigned_to'),
    })


@login_required
def patient_edit(request, pk):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas de modifier un patient.")
        return redirect('home')

    patient = get_object_or_404(Patient, pk=pk)
    medical_history = getattr(patient, 'medical_history', None)
    medical_history_form = MedicalHistoryForm(instance=medical_history, patient=patient)

    if request.method == 'POST' and 'medical_history_form_submitted' in request.POST:
        # Onglet « Antécédents » : formulaire distinct de celui du profil.
        medical_history_form = MedicalHistoryForm(request.POST, instance=medical_history, patient=patient)
        form = PatientForm(instance=patient)
        if medical_history_form.is_valid():
            history = medical_history_form.save(commit=False)
            history.patient = patient
            history.save()
            messages.success(request, 'Antécédents enregistrés.')
            return redirect('medical_records:patient_detail', pk=pk)
        messages.error(request, 'Corrigez les erreurs ci-dessous.')
    elif request.method == 'POST':
        form = PatientForm(request.POST, request.FILES, instance=patient)
        if form.is_valid():
            form.save()
            messages.success(request, 'Patient enregistré.')
            return redirect('medical_records:patient_detail', pk=pk)
        else:
            messages.error(request, 'Corrigez les erreurs ci-dessous.')
            return render(request, 'medical_records/patient_form.html', {'form': form, 'form_type': 'Edit', 'patient': patient, 'medical_history_form': medical_history_form})
    else:
        form = PatientForm(instance=patient)
    return render(request, 'medical_records/patient_form.html', {'form': form, 'form_type': 'Edit', 'patient': patient, 'medical_history_form': medical_history_form})


def _return_to_patient(request, patient):
    """Revient à la page d'où vient le formulaire, sinon à la fiche du patient."""
    target = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return redirect(target)
    return redirect('medical_records:patient_detail', pk=patient.pk)


@login_required
@require_POST
def allergy_add(request, patient_pk):
    patient = get_object_or_404(Patient, pk=patient_pk)
    form = AllergyForm(request.POST)
    if form.is_valid():
        allergy = form.save(commit=False)
        allergy.patient = patient
        allergy.created_by = request.user
        allergy.save()
        if patient.no_known_allergies:
            patient.no_known_allergies = False
            patient.save()
        messages.success(request, f"Allergie ajoutée : {allergy.substance}.")
    else:
        messages.error(request, "Indiquez la substance de l'allergie.")
    return _return_to_patient(request, patient)


@login_required
@require_POST
def allergy_delete(request, pk):
    allergy = get_object_or_404(Allergy, pk=pk)
    allergy.delete()  # reste visible dans l'historique des modifications
    messages.success(request, f"Allergie retirée : {allergy.substance}.")
    return _return_to_patient(request, allergy.patient)


@login_required
@require_POST
def declare_no_allergies(request, patient_pk):
    """Note que la question a été posée au patient et que la réponse est non."""
    patient = get_object_or_404(Patient, pk=patient_pk)
    if known_allergies(patient):
        messages.error(request, "Ce patient a des allergies enregistrées : retirez-les d'abord.")
    else:
        patient.no_known_allergies = True
        patient.save()
        messages.success(request, "Aucune allergie connue : noté dans le dossier.")
    return _return_to_patient(request, patient)


@login_required
@require_POST
def patient_archive(request, pk):
    """Retire le patient des listes sans rien effacer."""
    patient = get_object_or_404(Patient, pk=pk)
    if patient.patient_consultations.filter(status='in_progress').exists():
        messages.error(request, "Une consultation est en cours : terminez-la avant d'archiver ce patient.")
        return redirect('medical_records:patient_detail', pk=pk)
    patient.archived_at = timezone.now()
    patient.archived_by = request.user
    patient.save()
    WaitingList.objects.filter(patient=patient).delete()
    messages.success(request, f"{patient} est archivé. Son dossier est conservé et peut être restauré.")
    upcoming = patient.appointments.filter(status__in=Appointment.EXPECTED, date__gte=timezone.localdate()).count()
    if upcoming:
        messages.warning(request, f"Attention, ce patient a encore {upcoming} rendez-vous à venir.")
    return redirect('medical_records:patient_list')


@login_required
@require_POST
def patient_restore(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    patient.archived_at = patient.archived_by = None
    patient.save()
    messages.success(request, f"{patient} est de nouveau dans la liste des patients.")
    return redirect('medical_records:patient_detail', pk=pk)


@login_required
def patient_delete(request, pk):
    """Suppression définitive : administrateur, dossier déjà archivé, nom du patient retapé."""
    if not is_admin(request.user):
        raise PermissionDenied
    patient = get_object_or_404(Patient, pk=pk)
    if not patient.archived_at:
        messages.error(request, "Archivez d'abord ce patient. Seul un dossier archivé peut être supprimé.")
        return redirect('medical_records:patient_detail', pk=pk)
    if request.method == 'POST':
        typed = sorted(normalize(request.POST.get('patient_name')).split())
        if typed and typed == sorted(normalize(str(patient)).split()):
            delete_patient_permanently(patient)
            messages.success(request, 'Dossier supprimé définitivement.')
            return redirect('medical_records:patient_list')
        messages.error(request, "Le nom ne correspond pas : rien n'a été supprimé.")
    return render(request, 'medical_records/patient_confirm_delete.html', {
        'patient': patient, 'contents': patient_contents(patient)})


def _refuse_archived(request, patient):
    if patient.archived_at:
        messages.error(request, "Ce patient est archivé : restaurez d'abord son dossier.")
        return True
    return False


@login_required
@require_POST
def add_to_waiting_list(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if _refuse_archived(request, patient):
        return redirect('medical_records:patient_detail', pk=pk)
    if hasattr(patient, 'waiting_list_entry'):
        messages.warning(request, f"{patient.first_name} {patient.last_name} est déjà en salle d'attente.")
        return redirect('medical_records:patient_list')
    WaitingList.objects.create(patient=patient)
    follow_patient(patient, 'arrived')
    messages.success(request, f"{patient.first_name} {patient.last_name} est en salle d'attente.", extra_tags='waiting_list_updated')
    return redirect('medical_records:patient_list')


@login_required
@require_POST
def waiting_priority(request, pk):
    entry = get_object_or_404(WaitingList.objects.select_related('patient'), patient_id=pk)
    choices = {str(value): (value, label) for value, label in WaitingList.PRIORITY_CHOICES}
    if request.POST.get('priority') not in choices:
        messages.error(request, "Priorité inconnue.")
    else:
        entry.priority, label = choices[request.POST['priority']]
        entry.save(update_fields=['priority'])
        messages.success(request, f"{entry.patient} : priorité « {label} ».")
    return redirect('medical_records:patient_list')


@login_required
@require_POST
def remove_from_waiting_list(request, pk):
    try:
        waiting_entry = WaitingList.objects.get(patient_id=pk)
        patient_name = f"{waiting_entry.patient.first_name} {waiting_entry.patient.last_name}"
        waiting_entry.delete()
        messages.success(request, f"{patient_name} n'est plus en salle d'attente.", extra_tags='waiting_list_updated')
    except WaitingList.DoesNotExist:
        messages.error(request, "Ce patient n'est pas en salle d'attente.")
    return redirect('medical_records:patient_list')


@login_required
@require_POST
def start_consultation(request, pk):
    return _open_consultation(request, get_object_or_404(Patient, pk=pk))


def _refuse_unsaved_draft(request, consultation):
    """Une consultation terminée est verrouillée : un examen pas encore enregistré serait perdu."""
    drafts = unsaved_drafts(consultation)
    if drafts:
        authors = ', '.join(draft.author.get_full_name() or draft.author.username for draft in drafts)
        messages.error(request, f"Un examen saisi par {authors} n'est pas enregistré. "
                                "Enregistrez-le ou effacez le brouillon avant de terminer la consultation.")
    return bool(drafts)


def _open_consultation(request, patient):
    if _refuse_archived(request, patient):
        return redirect('medical_records:patient_detail', pk=patient.pk)

    in_progress_consultations = Consultation.objects.filter(
        patient=patient, status='in_progress'
    )

    # Une consultation restée ouverte est terminée ET facturée avant d'en ouvrir une autre.
    for previous in in_progress_consultations:
        if _refuse_unsaved_draft(request, previous):
            return redirect('medical_records:consultation_page', consultation_id=previous.id)
        try:
            invoice, created = close_consultation(previous, invoice_if_empty=False)
        except UnpricedActError as error:
            messages.error(request, f"La consultation précédente ne peut pas être terminée. {error}")
            return redirect('medical_records:consultation_page', consultation_id=previous.id)
        if created:
            messages.warning(
                request,
                f"La consultation précédente était encore ouverte : elle a été terminée et "
                f"la facture n° {invoice.number} de {invoice.total_amount} DA a été créée."
            )

    consultation = Consultation.objects.create(patient=patient, doctor=request.user, status='in_progress')

    follow_patient(patient, 'in_consultation')
    messages.success(request, f"Consultation commencée pour {patient.first_name} {patient.last_name}.", extra_tags='consultation_started')

    try:
        waiting_entry = WaitingList.objects.get(patient=patient)
        waiting_entry.delete()
    except WaitingList.DoesNotExist:
        pass

    return redirect('medical_records:consultation_page', consultation_id=consultation.id)


@login_required
def medical_history_add(request, patient_pk):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')
    patient = get_object_or_404(Patient, pk=patient_pk)
    if hasattr(patient, 'medical_history'):
        messages.error(request, "Ce patient a déjà des antécédents : modifiez-les.")
        return redirect('medical_records:patient_detail', pk=patient_pk)
    if request.method == 'POST':
        form = MedicalHistoryForm(request.POST, patient=patient)
        if form.is_valid():
            medical_history = form.save(commit=False)
            medical_history.patient = patient
            medical_history.save()
            messages.success(request, 'Antécédents enregistrés.')
            return redirect('medical_records:patient_detail', pk=patient_pk)
    else:
        form = MedicalHistoryForm(patient=patient)
    return render(request, 'medical_records/medical_history_form.html',
                  {'form': form, 'form_type': 'Add', 'patient': patient})


@login_required
def medical_history_detail(request, patient_pk):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')
    patient = get_object_or_404(Patient, pk=patient_pk)
    medical_history = get_object_or_404(MedicalHistory, patient=patient)
    return render(request, 'medical_records/medical_history_detail.html',
                  {'medical_history': medical_history, 'patient': patient})


@login_required
def medical_history_edit(request, patient_pk):
    if not is_care_staff(request.user):
        messages.error(request, "Votre rôle ne permet pas d'ouvrir cette page.")
        return redirect('home')
    patient = get_object_or_404(Patient, pk=patient_pk)
    medical_history = get_object_or_404(MedicalHistory, patient=patient)
    if request.method == 'POST':
        form = MedicalHistoryForm(request.POST, instance=medical_history)
        if form.is_valid():
            form.save()
            messages.success(request, 'Antécédents enregistrés.')
            return redirect('medical_records:medical_history_edit', patient_pk=patient_pk)
    else:
        form = MedicalHistoryForm(instance=medical_history, patient=patient)
    return render(request, 'medical_records/medical_history_form.html',
                  {'form': form, 'form_type': 'Edit', 'patient': patient, 'medical_history': medical_history})


class ConsultationView(LoginRequiredMixin, View):
    template_name = 'medical_records/consultation_page.html'

    def get(self, request, consultation_id, vitals_form=None, ecg_form=None):
        consultation = get_object_or_404(Consultation, id=consultation_id)
        patient = consultation.patient
        today = timezone.now().date()

        consultation_count = patient.patient_consultations.count()
        previous_consultation = patient.patient_consultations.filter(
            started_at__lt=consultation.started_at
        ).order_by('-started_at').first()

        is_first_consultation = previous_consultation is None

        days_since_last_consultation = None
        if previous_consultation:
            consultation_date = consultation.started_at.date()
            previous_date = previous_consultation.started_at.date()
            days_since_last_consultation = (consultation_date - previous_date).days

        bmi = None
        bmi_category = None
        bmi_color_class = None

        try:
            height_cm = float(patient.height)
            weight_kg = float(consultation.weight)

            if height_cm > 0 and weight_kg > 0:
                height_m = height_cm / 100
                bmi = round(weight_kg / (height_m ** 2), 2)

                if bmi < 18.5:
                    bmi_category = "Insuffisance pondérale"
                    bmi_color_class = "bg-primary"
                elif 18.5 <= bmi < 25:
                    bmi_category = "Poids normal"
                    bmi_color_class = "bg-success"
                elif 25 <= bmi < 30:
                    bmi_category = "Surpoids"
                    bmi_color_class = "bg-warning"
                else:
                    bmi_category = "Obésité"
                    bmi_color_class = "bg-danger"

        except (TypeError, ValueError):
            bmi = None
            bmi_category = "N/A"
            bmi_color_class = "bg-secondary"

        except ZeroDivisionError:
            bmi = None
            bmi_category = "Taille invalide"
            bmi_color_class = "bg-secondary"

        drafts = [] if consultation.is_locked else unsaved_drafts(consultation)
        draft = next((d for d in drafts if d.author_id == request.user.pk), None)
        examination_form, diagnoses, copied_from = self._examination(request, consultation, draft)

        context = {
            'locked': consultation.is_locked,
            'diagnoses': diagnoses,
            'copied_from': copied_from,
            'draft': draft,
            'other_drafts': [d for d in drafts if d is not draft],
            'can_examine': not consultation.is_locked and request.user.user_type != NURSE,
            'previous_visits': patient.patient_consultations.exclude(
                pk=consultation.pk).select_related('doctor').order_by('-started_at')[:10],
            'addenda': consultation.addenda.select_related('author'),
            'consultation_templates': [
                {'name': template.name, **{name: getattr(template, name) for name in EXAMINATION_FIELDS}}
                for template in ConsultationTemplate.objects.all()],
            'consultation': consultation,
            'vitals_form': vitals_form or VitalsForm(instance=consultation),
            'abnormal_vitals': abnormal_vitals(consultation),
            'examination_form': examination_form,
            'test_form': TestOrderForm(),
            'act_form': MedicalActForm(),
            'schedule_form': ScheduleAfterAnalysisForm(),
            'available_acts': MedicalAct.objects.all(),
            'vitals_data': vitals_series(patient),
            'ecg_form': ecg_form or ECGForm(instance=consultation.ecgs.first()),
            'kidney': kidney_function(patient),
            'medical_history_form': MedicalHistoryForm(
                instance=getattr(patient, 'medical_history', None), patient=patient),
            'today': today,
            'bmi': bmi,
            'bmi_category': bmi_category,
            'bmi_color_class': bmi_color_class,
            'is_first_consultation': is_first_consultation,
            'consultation_count': consultation_count,
            'active_tab': 'consultation_page',
            'days_since_last_consultation': days_since_last_consultation,
        }
        return render(request, self.template_name, context)

    @staticmethod
    def _examination(request, consultation, draft):
        """Formulaire d'examen : examen enregistré, ou brouillon, plus la copie d'une visite précédente.

        Rien n'est enregistré ici : le médecin relit puis enregistre lui-même.
        """
        initial = {name: getattr(consultation, name) or '' for name in EXAMINATION_FIELDS}
        diagnoses = list(consultation.coded_diagnoses.values('code', 'label'))
        if draft:
            initial = {name: draft.data.get(name, '') for name in EXAMINATION_FIELDS}
            codes = draft.data.get('codes', [])
            labels = {**dict(DiagnosisCode.objects.filter(code__in=codes).values_list('code', 'label')),
                      **{diagnosis['code']: diagnosis['label'] for diagnosis in diagnoses}}
            diagnoses = [{'code': code, 'label': labels[code]} for code in codes if code in labels]

        source_id = request.GET.get('copy_exam', '')
        source = None
        if source_id.isdigit() and not consultation.is_locked:
            source = consultation.patient.patient_consultations.filter(
                pk=source_id).exclude(pk=consultation.pk).first()
        if source:
            for name in ('physical_examination', 'clinical_notes', 'diagnosis'):
                # Le texte déjà saisi aujourd'hui n'est jamais remplacé.
                text = (getattr(source, name) or '').strip()
                if text and text not in initial[name].replace('\r\n', '\n'):
                    initial[name] = f"{initial[name]}\n{text}".strip()
            known = {diagnosis['code'] for diagnosis in diagnoses}
            diagnoses += [d for d in source.coded_diagnoses.values('code', 'label') if d['code'] not in known]
        return ExaminationForm(instance=consultation, initial=initial), diagnoses, source

    # Refusées après la fin : la consultation ne se modifie plus, on y ajoute une correction signée.
    LOCKED_ACTIONS = {'save_vitals', 'save_examination', 'order_test', 'add_act', 'save_ecg'}

    def post(self, request, consultation_id):
        consultation = get_object_or_404(Consultation, id=consultation_id)
        action = request.POST.get('action')
        if request.user.user_type == NURSE and action in NURSE_FORBIDDEN_ACTIONS:
            raise PermissionDenied
        if consultation.is_locked and action in self.LOCKED_ACTIONS:
            messages.error(request, "Cette consultation est terminée et verrouillée. Ajoutez une correction signée.")
            return redirect('medical_records:consultation_page', consultation_id=consultation_id)

        if action == 'save_vitals':
            form = VitalsForm(request.POST, instance=consultation)
            if form.is_valid():
                form.save()
                messages.success(request, 'Constantes enregistrées.', extra_tags='vitals_saved')
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            else:
                messages.error(request, "Constantes non enregistrées : corrigez les valeurs signalées.")
                return self.get(request, consultation_id, vitals_form=form)

        elif action == 'save_examination':
            form = ExaminationForm(request.POST, instance=consultation)
            if form.is_valid():
                form.save()
                if 'diagnosis_codes_present' in request.POST:
                    unknown = set_diagnoses(consultation, request.POST.getlist('diagnosis_code'))
                    if unknown:
                        messages.warning(request, f"Code CIM-10 inconnu, non enregistré : {', '.join(unknown)}.")
                consultation.drafts.filter(author=request.user).delete()
                messages.success(request, 'Examen enregistré.', extra_tags='examination_saved')
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            else:
                messages.error(request, 'Examen non enregistré : vérifiez le formulaire.')
                return self.get(request, consultation_id)

        elif action == 'order_test':
            form = TestOrderForm(request.POST)
            if form.is_valid():
                test_order = form.save(commit=False)
                test_order.consultation = consultation
                test_order.save()
                messages.success(request, f'Examen « {test_order.test.name} » demandé.', extra_tags='test_ordered')
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            else:
                messages.error(request, 'Examen non demandé : vérifiez le formulaire.')
                return self.get(request, consultation_id)

        elif action == 'add_act':
            form = MedicalActForm(request.POST)
            if form.is_valid():
                consultation_act = form.save(commit=False)
                consultation_act.consultation = consultation
                consultation_act.price = consultation_act.medical_act.price_for(consultation.patient)
                consultation_act.save()
                messages.success(request, f'Acte « {consultation_act.medical_act.name} » ajouté.', extra_tags='act_added')
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            else:
                messages.error(request, 'Acte non ajouté : vérifiez le formulaire.')
                return self.get(request, consultation_id)

        elif action == 'save_ecg':
            ecg_pdf = request.FILES.get('ecg_pdf')
            form = ECGForm(request.POST, instance=consultation.ecgs.first() or ECG(consultation=consultation))
            if not form.is_valid():
                messages.error(request, "ECG non enregistré : corrigez les valeurs signalées.")
                return self.get(request, consultation_id, ecg_form=form)
            if ecg_pdf:
                try:
                    validate_medical_file(ecg_pdf)
                except ValidationError as error:
                    messages.error(request, error.message)
                    ecg_pdf = None
                    if not any(form.cleaned_data.values()):
                        return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            ecg = form.save(commit=False)
            if ecg_pdf:
                ecg.ecg_pdf = ecg_pdf
            ecg.save()
            messages.success(request, 'ECG enregistré.', extra_tags='ecg_saved')
            return redirect('medical_records:consultation_page', consultation_id=consultation_id)

        elif action == 'upload_files':
            files = request.FILES.getlist('files')
            descriptions = request.POST.getlist('file_descriptions')
            if not files:
                messages.warning(request, "Aucun fichier choisi.")
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            saved = 0
            # Une description manquante ne doit jamais faire perdre un fichier.
            for file, description in zip_longest(files, descriptions[:len(files)], fillvalue=''):
                try:
                    validate_medical_file(file)
                except ValidationError as error:
                    messages.error(request, error.message)
                    continue
                ConsultationFile.objects.create(consultation=consultation, file=file, description=description)
                saved += 1
            if saved:
                messages.success(request, f'{saved} fichier(s) envoyé(s).', extra_tags='files_uploaded')
            return redirect('medical_records:consultation_page', consultation_id=consultation_id)

        elif action == 'end_consultation':
            if not consultation.is_locked and _refuse_unsaved_draft(request, consultation):
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            try:
                invoice, created = close_consultation(consultation)
            except UnpricedActError as error:
                messages.error(request, str(error))
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)
            if created:
                messages.success(request, f"Consultation terminée. Facture n° {invoice.number} créée : {invoice.total_amount} DA.", extra_tags='consultation_ended')
            else:
                messages.info(request, f"Cette consultation était déjà terminée (facture n° {invoice.number}).")
            return redirect('medical_records:patient_list')

        elif action == 'schedule_appointment':
            schedule_form = ScheduleAfterAnalysisForm(request.POST)
            if schedule_form.is_valid():
                schedule_after = schedule_form.cleaned_data['schedule_after']
                if schedule_after:
                    today = timezone.localdate()
                    if schedule_after == '1_week':
                        appointment_date = today + timedelta(weeks=1)
                    elif schedule_after == '2_weeks':
                        appointment_date = today + timedelta(weeks=2)
                    elif schedule_after == '1_month':
                        appointment_date = today + timedelta(days=30)
                    elif schedule_after == '2_months':
                        appointment_date = today + timedelta(days=60)
                    elif schedule_after == '3_months':
                        appointment_date = today + timedelta(days=90)
                    else:
                        appointment_date = None

                    if appointment_date:
                        # Premier créneau libre du médecin de la consultation.
                        slot = first_free_slot(appointment_date, consultation.doctor)
                        if slot is None:
                            messages.error(request, "Aucun créneau libre à partir de cette date : vérifiez les horaires et les congés du médecin.")
                            return redirect('medical_records:consultation_page', consultation_id=consultation_id)
                        appointment_date, start_time, end_time = slot
                        appointment = Appointment.objects.create(
                            patient=consultation.patient,
                            doctor=consultation.doctor,
                            date=appointment_date,
                            start_time=start_time,
                            end_time=end_time,
                            notes=f"Rendez-vous de suivi après analyses"
                        )

                        messages.success(request, f"Prochain rendez-vous le {appointment_date.strftime('%d/%m/%Y')} à {start_time:%H:%M}.", extra_tags='appointment_scheduled')
                else:
                    messages.warning(request, "Choisissez un délai.")
            else:
                messages.error(request, "Choix invalide.")
            return redirect('medical_records:consultation_page', consultation_id=consultation_id)

        return self.get(request, consultation_id)


@login_required
def search_medicines(request):
    query = request.GET.get('q', '')
    medicines = Medicine.objects.filter(withdrawn_at=None).filter(Q(Nom__icontains=query) | Q(Dci__icontains=query))[:10]
    results = [{'id': med.id, 'Nom': med.Nom, 'Dci': med.Dci} for med in medicines]
    return JsonResponse(results, safe=False)


@login_required
def consultation_history(request, consultation_id):
    current_consultation = get_object_or_404(Consultation, id=consultation_id)
    patient = current_consultation.patient

    consultations_qs = patient.patient_consultations.select_related(
        'doctor'
    ).prefetch_related(
        Prefetch(
            'analyses_tests',
            queryset=AnalysesTest.objects.prefetch_related(
                Prefetch(
                    'test_results',
                    queryset=MedicalTestResult.objects.select_related(
                        'medical_test'
                    )
                )
            )
        ),
        Prefetch(
            'consultationact_set',
            queryset=ConsultationAct.objects.select_related('medical_act')
        ),
        Prefetch(
            'prescriptions',
            queryset=Prescription.objects.prefetch_related(
                Prefetch(
                    'items',
                    queryset=PrescriptionItem.objects.select_related('medicine')
                )
            )
        ),
        Prefetch('ecgs'),
        'coded_diagnoses',
        'addenda__author',
    ).order_by('-started_at')

    query = request.GET.get('q', '').strip()
    first_day, last_day = parse_day(request.GET.get('from')), parse_day(request.GET.get('to'))
    if first_day:
        consultations_qs = consultations_qs.filter(started_at__date__gte=first_day)
    if last_day:
        consultations_qs = consultations_qs.filter(started_at__date__lte=last_day)
    if query:
        words = normalize(query).split()
        consultations_qs = [visit for visit in consultations_qs if words and visit_matches(visit, words)]

    processed_consultations_list = []
    for cons in consultations_qs:
        cons.has_ecg_act = False
        cons.has_echo_act = False
        if hasattr(cons, 'consultationact_set'):
            for act_relation in cons.consultationact_set.all():
                if act_relation.medical_act:
                    act_name_lower = act_relation.medical_act.name.lower()
                    if 'ecg' in act_name_lower:
                        cons.has_ecg_act = True
                    if 'echo' in act_name_lower:
                        cons.has_echo_act = True
                    if cons.has_ecg_act and cons.has_echo_act:
                        break
        processed_consultations_list.append(cons)

    paginator = Paginator(processed_consultations_list, 5)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    context = {
        'page_obj': page_obj,
        'consultation': current_consultation,
        'active_tab': 'consultation_history',
        'query': query,
        'first_day': first_day,
        'last_day': last_day,
        'filtered': bool(query or first_day or last_day),
        'open_consultation': patient.patient_consultations.filter(status='in_progress').first(),
    }
    return render(request, 'medical_records/consultation_history_list.html', context)


@login_required
def consultation_delete(request, pk):
    if not can_prescribe(request.user):
        messages.error(request, "Votre rôle ne permet pas cette action.")
        return redirect('home')

    consultation_to_delete = get_object_or_404(Consultation, pk=pk)
    patient = consultation_to_delete.patient
    current_consultation_id = request.POST.get('current_consultation_id')

    active_consultation = Consultation.objects.filter(patient=patient, status='in_progress').first()
    if active_consultation and consultation_to_delete.id == active_consultation.id:
         messages.error(request, "Impossible de supprimer la consultation en cours.")
         return redirect('medical_records:consultation_history', consultation_id=active_consultation.id)

    if request.method == 'POST':
        try:
            consultation_date = consultation_to_delete.started_at.strftime("%Y-%m-%d %H:%M")
            documents = [(d.file.storage, d.file.name) for d in LabDocument.objects.filter(
                analyses_test__consultation=consultation_to_delete)]
            consultation_to_delete.delete()
            for storage, name in documents:
                storage.delete(name)
            messages.success(request, f"Consultation du {consultation_date} supprimée, avec toutes ses données.")

            if current_consultation_id:
                 if Consultation.objects.filter(id=current_consultation_id).exists():
                     return redirect('medical_records:consultation_history', consultation_id=current_consultation_id)
                 else:
                     messages.warning(request, "Consultation d'origine introuvable.")
                     return redirect('medical_records:patient_list')
            else:
                 return redirect('medical_records:patient_list')

        except Exception as e:
            messages.error(request, f"La consultation n'a pas pu être supprimée : {e}")
            if current_consultation_id and Consultation.objects.filter(id=current_consultation_id).exists():
                return redirect('medical_records:consultation_history', consultation_id=current_consultation_id)
            else:
                return redirect('medical_records:patient_list')

    messages.warning(request, "Action refusée.")
    if current_consultation_id and Consultation.objects.filter(id=current_consultation_id).exists():
        return redirect('medical_records:consultation_history', consultation_id=current_consultation_id)
    else:
        return redirect('medical_records:patient_list')


@login_required
def save_medical_history(request, pk):
    if not is_care_staff(request.user):
        return JsonResponse({'success': False, 'message': 'Votre rôle ne permet pas cette action.'},
                            status=403)

    patient = get_object_or_404(Patient, pk=pk)
    medical_history = getattr(patient, 'medical_history', None)

    if request.method == 'POST':
        form = MedicalHistoryForm(request.POST, instance=medical_history, patient=patient)
        if form.is_valid():
            if medical_history:
                form.save()
            else:
                new_medical_history = form.save(commit=False)
                new_medical_history.patient = patient
                new_medical_history.save()
            return JsonResponse({'success': True, 'message': 'Antécédents enregistrés.'})
        else:
            return JsonResponse({'success': False, 'message': 'Données invalides.', 'errors': form.errors},
                                status=400)
    else:
        return JsonResponse({'success': False, 'message': 'Action refusée.'}, status=405)


@login_required
def patient_report_view(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)

    consultations = Consultation.objects.filter(
        patient=patient
    ).select_related(
        'doctor'
    ).prefetch_related(
        Prefetch(
            'consultationact_set',
            queryset=ConsultationAct.objects.select_related('medical_act')
        ),
        'coded_diagnoses',
        'addenda__author',
    ).order_by('-started_at')

    prescriptions = Prescription.objects.filter(
        patient=patient, cancelled_at__isnull=True
    ).prefetch_related(
        Prefetch(
            'items',
            queryset=PrescriptionItem.objects.select_related('medicine')
        )
    ).order_by('created_at')

    prescription_history = []
    previous_items_dict = {}

    for i, prescription in enumerate(prescriptions):
        current_items_dict = {item.medicine.id: {'dosage': item.dosage, 'instance': item} for item in prescription.items.all()}
        history_entry = {
            'prescription': prescription,
            'changes': []
        }

        if i > 0:
            added_ids = current_items_dict.keys() - previous_items_dict.keys()
            for med_id in added_ids:
                item = current_items_dict[med_id]['instance']
                history_entry['changes'].append({'item': item, 'status': 'added'})

            deleted_ids = previous_items_dict.keys() - current_items_dict.keys()
            for med_id in deleted_ids:
                item = previous_items_dict[med_id]['instance']
                history_entry['changes'].append({'item': item, 'status': 'deleted'})

            common_ids = current_items_dict.keys() & previous_items_dict.keys()
            for med_id in common_ids:
                current_item = current_items_dict[med_id]['instance']
                previous_item_data = previous_items_dict[med_id]
                status = 'same'
                try:
                    current_dosage = Decimal(current_item.dosage) if current_item.dosage is not None else Decimal('0')
                    previous_dosage = Decimal(previous_item_data['dosage']) if previous_item_data['dosage'] is not None else Decimal('0')

                    if current_dosage > previous_dosage:
                        status = 'increased'
                    elif current_dosage < previous_dosage:
                        status = 'decreased'
                except (TypeError, ValueError, Decimal.InvalidOperation):
                    pass
                history_entry['changes'].append({'item': current_item, 'status': status})

        else:
            for med_id in current_items_dict:
                item = current_items_dict[med_id]['instance']
                history_entry['changes'].append({'item': item, 'status': 'added'})

        prescription_history.append(history_entry)
        previous_items_dict = current_items_dict

    results = MedicalTestResult.objects.filter(
        analyses_test__patient=patient, test_result__gt='',
    ).select_related('medical_test', 'analyses_test').order_by('medical_test__name_fr', 'analyses_test__created_at')
    analyses_evolution = defaultdict(list)
    for result in results:
        analyses_evolution[result.medical_test.name_fr].append(result)

    latest_consultation = Consultation.objects.filter(patient=patient).order_by('-started_at').first()

    context = {
        'patient': patient,
        'consultations': consultations,
        'prescription_history': prescription_history,
        'analyses_evolution': dict(analyses_evolution),
        'result_series': result_series(patient),
        'vitals_data': vitals_series(patient),
        'risk_assessments': patient.risk_assessments.select_related('author'),
        'consultation': latest_consultation,
        'active_tab': 'patient_report'
    }
    return render(request, 'medical_records/report_page.html', context)
"""Dossier structuré : maladies suivies, vaccins, ligne de temps, comparaison, brouillon, corrections, modèles."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.permissions import can_prescribe

from .dossier import EVENT_TYPES, compare_visits, timeline
from .forms import ConsultationTemplateForm, ProblemForm, VaccinationForm
from .models import (
    Consultation, ConsultationAddendum, ConsultationDraft, ConsultationTemplate, Patient, Problem, Vaccination)
from .search import diagnosis_search
from .services import EXAMINATION_FIELDS
from .views import _return_to_patient


@login_required
def patient_timeline(request, patient_pk):
    patient = get_object_or_404(Patient, pk=patient_pk)
    kinds = [name for name, _, _ in EVENT_TYPES]
    kind = request.GET.get('type') if request.GET.get('type') in kinds else None
    return render(request, 'medical_records/timeline.html', {
        'patient': patient,
        'page_obj': Paginator(timeline(patient, kind), 30).get_page(request.GET.get('page')),
        'event_types': EVENT_TYPES,
        'active_type': kind,
        'record_tab': 'timeline',
    })


@login_required
def compare_consultations(request, patient_pk):
    """Deux visites côte à côte. Par défaut, les deux dernières."""
    patient = get_object_or_404(Patient, pk=patient_pk)
    visits = list(patient.patient_consultations.select_related('doctor').order_by('-started_at', '-pk'))
    by_pk = {str(visit.pk): visit for visit in visits}
    second = by_pk.get(request.GET.get('b')) or (visits[0] if visits else None)
    first = by_pk.get(request.GET.get('a')) or next((visit for visit in visits if visit != second), None)
    return render(request, 'medical_records/compare.html', {
        'patient': patient, 'visits': visits, 'first': first, 'second': second,
        'rows': compare_visits(first, second) if first and second else [],
    })


def _edit_record(request, form, patient, title, saved_message):
    """Enregistre une maladie ou un vaccin, ou réaffiche le formulaire avec ses erreurs."""
    if request.method == 'POST' and form.is_valid():
        if form.instance.pk is None:
            form.instance.created_by = request.user
        form.save()
        messages.success(request, saved_message)
        return _return_to_patient(request, patient)
    return render(request, 'medical_records/record_form.html', {
        'form': form, 'patient': patient, 'title': title,
        'delete_url': reverse(f'medical_records:{form.instance._meta.model_name}_delete', args=[form.instance.pk])
        if form.instance.pk else '',
        'next': request.POST.get('next') or request.GET.get('next', '')})


@login_required
@require_POST
def problem_add(request, patient_pk):
    patient = get_object_or_404(Patient, pk=patient_pk)
    form = ProblemForm(request.POST, instance=Problem(patient=patient))
    return _edit_record(request, form, patient, "Nouvelle maladie suivie", "Maladie ajoutée.")


@login_required
def problem_edit(request, pk):
    problem = get_object_or_404(Problem, pk=pk)
    form = ProblemForm(request.POST or None, instance=problem)
    return _edit_record(request, form, problem.patient, "Modifier une maladie suivie", "Maladie modifiée.")


@login_required
@require_POST
def problem_delete(request, pk):
    problem = get_object_or_404(Problem, pk=pk)
    problem.delete()  # reste visible dans l'historique des modifications
    messages.success(request, f"Retirée des maladies suivies : {problem.label}.")
    return _return_to_patient(request, problem.patient)


@login_required
@require_POST
def vaccination_add(request, patient_pk):
    patient = get_object_or_404(Patient, pk=patient_pk)
    form = VaccinationForm(request.POST, instance=Vaccination(patient=patient))
    return _edit_record(request, form, patient, "Nouveau vaccin", "Vaccin ajouté.")


@login_required
def vaccination_edit(request, pk):
    vaccination = get_object_or_404(Vaccination, pk=pk)
    form = VaccinationForm(request.POST or None, instance=vaccination)
    return _edit_record(request, form, vaccination.patient, "Modifier un vaccin", "Vaccin modifié.")


@login_required
@require_POST
def vaccination_delete(request, pk):
    vaccination = get_object_or_404(Vaccination, pk=pk)
    vaccination.delete()
    messages.success(request, f"Vaccin retiré : {vaccination.vaccine}.")
    return _return_to_patient(request, vaccination.patient)


@login_required
@require_POST
def consultation_draft(request, consultation_id):
    """Garde l'examen en cours de saisie, sans toucher à la consultation."""
    consultation = get_object_or_404(Consultation, pk=consultation_id)
    if request.POST.get('discard'):
        # Le médecin peut aussi effacer le brouillon d'un autre : sinon il bloquerait la fin de la consultation.
        author = request.POST.get('author', '')
        author_id = int(author) if author.isdigit() and can_prescribe(request.user) else request.user.pk
        consultation.drafts.filter(author_id=author_id).delete()
        return redirect(reverse('medical_records:consultation_page', args=[consultation.pk]) + '#examination')
    if consultation.is_locked:
        return JsonResponse({'saved': False, 'error': 'Consultation terminée.'}, status=409)
    data = {name: request.POST.get(name, '') for name in EXAMINATION_FIELDS}
    data['codes'] = request.POST.getlist('diagnosis_code')
    ConsultationDraft.objects.update_or_create(
        consultation=consultation, author=request.user, defaults={'data': data})
    return JsonResponse({'saved': True})


@login_required
@require_POST
def addendum_add(request, consultation_id):
    consultation = get_object_or_404(Consultation, pk=consultation_id)
    text = request.POST.get('text', '').strip()
    if not consultation.is_locked:
        messages.error(request, "La consultation est encore ouverte : modifiez directement l'examen.")
    elif not text:
        messages.error(request, "Écrivez le texte de la correction.")
    else:
        ConsultationAddendum.objects.create(consultation=consultation, author=request.user, text=text)
        messages.success(request, "Correction ajoutée, datée et signée.")
    return redirect(reverse('medical_records:consultation_page', args=[consultation.pk]) + '#examination')


@login_required
def search_diagnosis_codes(request):
    return JsonResponse(
        list(diagnosis_search(request.GET.get('q', '')).values('code', 'label')), safe=False)


@login_required
def template_list(request):
    return render(request, 'medical_records/consultation_template_list.html', {
        'templates': ConsultationTemplate.objects.all()})


@login_required
@require_http_methods(['GET', 'POST'])
def template_edit(request, template_id=None):
    template = get_object_or_404(ConsultationTemplate, pk=template_id) if template_id else None
    form = ConsultationTemplateForm(request.POST or None, instance=template)
    if form.is_valid():
        form.save()
        messages.success(request, "Modèle enregistré.")
        return redirect('medical_records:consultation_template_list')
    return render(request, 'medical_records/record_form.html', {
        'form': form, 'title': "Modifier le modèle" if template else "Nouveau modèle de consultation",
        'back': reverse('medical_records:consultation_template_list')})


@login_required
@require_POST
def template_delete(request, template_id):
    template = get_object_or_404(ConsultationTemplate, pk=template_id)
    template.delete()
    messages.success(request, f"Modèle supprimé : {template.name}.")
    return redirect('medical_records:consultation_template_list')

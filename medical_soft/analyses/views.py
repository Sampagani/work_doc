"""Demandes d'analyses et d'imagerie : création, résultats, lecture, impression."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import can_prescribe
from documents.views import print_page
from medical_records.models import Consultation

from .forms import AnalysesTestForm, clean_documents
from .models import AnalysesTest, LabDocument, MedicalTest, MedicalTestResult, TestPanel, range_text
from .services import mark_read, range_for, refresh_reception, save_results, unread_orders


@login_required
def analyses_test_create(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    form = AnalysesTestForm(
        request.POST if request.method == 'POST' else None, initial={'clinical_info': suggest_clinical_info(consultation)})
    if request.method == 'POST':
        if form.is_valid():
            orders = _create_orders(request.user, consultation, form.cleaned_data)
            messages.success(request, "Demande enregistrée." if len(orders) == 1 else
                             "Deux demandes enregistrées : les analyses et l'imagerie s'impriment à part.")
            if len(orders) == 1:
                return redirect('analyses:analyses_test_detail', pk=orders[0].pk)
            return redirect('analyses:patient_analyses_list', consultation_id=consultation.pk)
        messages.error(request, 'Corrigez les erreurs ci-dessous.')

    tests = list(MedicalTest.objects.order_by('-en_premier', 'name_fr'))
    groups = [(label, [test for test in tests if test.category == category])
              for category, label in MedicalTest.CATEGORY_CHOICES]
    return render(request, 'analyses/analyses_test_form.html', {
        'form': form,
        'consultation': consultation,
        'groups': [(label, items) for label, items in groups if items],
        'checked': set(request.POST.getlist('medical_tests')),
        'panels': [{'name': panel.name, 'tests': [test.pk for test in panel.tests.all()]}
                   for panel in TestPanel.objects.prefetch_related('tests')],
        'active_tab': 'analyses',
    })


def suggest_clinical_info(consultation):
    """Motif et diagnostics de la consultation, à relire avant l'envoi au laboratoire."""
    codes = ', '.join(diagnosis.label for diagnosis in consultation.coded_diagnoses.all())
    parts = [('Motif', consultation.chief_complaint), ('Diagnostic', codes or consultation.diagnosis)]
    return '\n'.join(f"{label} : {text.strip()}" for label, text in parts if (text or '').strip())[:1000]


@transaction.atomic
def _create_orders(user, consultation, data):
    """Une demande pour le laboratoire, une autre pour l'imagerie : elles ne vont pas au même endroit."""
    orders = []
    for kind in ('lab', 'imaging'):
        tests = [test for test in data['medical_tests'] if test.is_imaging == (kind == 'imaging')]
        if tests:
            order = AnalysesTest.objects.create(
                doctor=user, patient=consultation.patient, consultation=consultation, kind=kind,
                urgent=data['urgent'], notes=data['notes'],
                clinical_info=data['clinical_info'])
            for test in tests:
                MedicalTestResult.objects.create(analyses_test=order, medical_test=test)
            orders.append(order)
    return orders


def _order(pk):
    return get_object_or_404(
        AnalysesTest.objects.select_related('patient', 'consultation', 'doctor', 'read_by').prefetch_related(
            'test_results__medical_test__ranges', 'documents'), pk=pk)


@login_required
def analyses_test_detail(request, pk):
    order = _order(pk)
    return render(request, 'analyses/analyses_test_detail.html', {
        'analyses_test': order,
        'consultation': order.consultation,
        'active_tab': 'analyses_detail',
    })


@login_required
def print_analyses_test(request, pk):
    return print_page(request, 'analysis', get_object_or_404(AnalysesTest, pk=pk))


@login_required
def analyses_test_update_results(request, pk):
    order = _order(pk)
    results = list(order.test_results.all())
    if request.method == 'POST':
        # Un champ absent de la page envoyée garde sa valeur.
        texts = {result.pk: request.POST[f'test_result_{result.pk}'] for result in results
                 if f'test_result_{result.pk}' in request.POST}
        files, errors = clean_documents(request.FILES.getlist('documents'))
        read = 'mark_read' in request.POST and can_prescribe(request.user) and not errors
        warnings = save_results(order, texts, request.user, files, read)
        for warning in warnings:
            messages.warning(request, warning)
        for error in errors:
            messages.error(request, error)
        messages.success(request, "Résultats enregistrés.")
        critical = MedicalTestResult.objects.filter(
            analyses_test=order, flag__startswith='critical').select_related('medical_test')
        if critical and not read:
            messages.error(request, "Valeur critique, prévenez le médecin : " + ', '.join(
                f"{result.medical_test.name_fr} {result.display}" for result in critical) + '.')
        return redirect('analyses:analyses_test_detail', pk=pk)

    rows = []
    for result in results:
        limits = range_for(result.medical_test, order.patient)
        rows.append({'result': result, 'normal': (
            range_text(limits.low, limits.high, result.medical_test.unit) if limits else ''
        ) or result.medical_test.normal_range or ''})
    return render(request, 'analyses/analyses_test_results_form.html', {
        'analyses_test': order,
        'rows': rows,
        'consultation': order.consultation,
        'active_tab': 'analyses_update',
    })


@login_required
@require_POST
def analyses_test_read(request, pk):
    """« Lu par le médecin ». Réservé aux prescripteurs (voir accounts/permissions.py)."""
    order = get_object_or_404(AnalysesTest, pk=pk)
    if not order.received_at:
        messages.error(request, "Aucun résultat reçu à lire.")
    elif order.read_at:
        messages.info(request, "Ces résultats sont déjà marqués comme lus.")
    elif request.POST.get('received_at') != order.received_at.isoformat():
        # Un résultat est arrivé pendant que la page était ouverte : le médecin ne l'a pas vu.
        messages.error(request, "Un résultat a changé depuis l'ouverture de la page. Relisez avant de confirmer.")
    else:
        mark_read(order, request.user)
        messages.success(request, "Résultats marqués comme lus.")
    return redirect('analyses:analyses_test_detail', pk=pk)


@login_required
def unread_list(request):
    return render(request, 'analyses/unread_list.html', {
        'page_obj': Paginator(unread_orders(), 20).get_page(request.GET.get('page'))})


@login_required
def patient_analyses_list(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    orders = AnalysesTest.objects.filter(patient=consultation.patient).select_related('read_by').prefetch_related(
        'test_results__medical_test', 'documents').order_by('-created_at')
    return render(request, 'analyses/patient_analyses_list.html', {
        'analyses_tests': orders, 'patient': consultation.patient, 'consultation': consultation,
        'active_tab': 'analyses_list', 'record_tab': 'analyses'})


def _delete_files(documents):
    for storage, name in [(document.file.storage, document.file.name) for document in documents]:
        transaction.on_commit(lambda storage=storage, name=name: storage.delete(name))


@login_required
def analyses_test_delete(request, pk):
    order = get_object_or_404(AnalysesTest, pk=pk)
    consultation_id = order.consultation_id
    if request.method == 'POST':
        with transaction.atomic():
            _delete_files(order.documents.all())
            # Le compte rendu du laboratoire n'est pas perdu : il attend une autre demande.
            order.lab_messages.update(status='pending', reason="La demande a été supprimée.", handled_at=None)
            order.delete()
        messages.success(request, "Demande supprimée.")
    return redirect('analyses:patient_analyses_list', consultation_id=consultation_id)


@login_required
@require_POST
def document_delete(request, document_id):
    document = get_object_or_404(LabDocument.objects.select_related('analyses_test'), pk=document_id)
    order = document.analyses_test
    with transaction.atomic():
        _delete_files([document])
        document.delete()
        refresh_reception(order)
    messages.success(request, "Document supprimé.")
    return redirect('analyses:analyses_test_detail', pk=order.pk)

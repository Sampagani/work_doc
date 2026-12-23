from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from analyses.models import MedicalTest

from .messages import CANCELLED, FINAL, UnreadableMessage
from .models import LabCode, LabMessage
from .services import (
    NotAttached, attach, find_order, known_tests, line_key, numbered_order, possible_orders, receive, remember_codes, same_patient, suggested_test,
    unreadable_files, waiting)


def message_list(request):
    if request.method == 'POST':
        total = 0
        for file in request.FILES.getlist('files'):
            try:
                created, known = receive(file.read(), file.name)
            except UnreadableMessage as error:
                messages.error(request, f"{file.name} : {error}")
                continue
            total += len(created)
            if known:
                messages.info(request, f"{file.name} : {known} compte(s) rendu(s) déjà reçu(s).")
        if total:
            messages.success(request, f"{total} compte(s) rendu(s) reçu(s).")
        return redirect('lab_import:list')
    done = LabMessage.objects.exclude(status='pending').select_related('order__patient', 'handled_by').order_by('-handled_at')
    return render(request, 'lab_import/list.html', {
        'waiting': waiting(), 'page_obj': Paginator(done, 20).get_page(request.GET.get('page')),
        'unreadable': unreadable_files()})


def message_detail(request, message_id):
    message = get_object_or_404(LabMessage.objects.select_related('order__patient'), pk=message_id)
    report = message.report()
    orders = possible_orders(report)
    chosen = str(request.POST.get('order') or request.GET.get('order') or '')
    order = message.order or find_order(request.POST.get('other_order') or request.GET.get('other_order') or chosen)
    if order is None and not chosen and request.method == 'GET':
        # Le numéro annoncé passe avant tout ; sinon la demande la plus récente qui attend encore.
        order = numbered_order(report) or next(
            (item for item in orders if same_patient(report, item.patient) and not item.received_at), None)
    if order:  # la demande n'était pas encore connue quand le journal d'accès a cherché le patient
        request.audit = {'patient_id': order.patient_id, 'patient_name': str(order.patient)}
    known = known_tests(report)
    rows = [{'line': line, 'key': line_key(line), 'name': f'test_{number}',
             'usable': line.state == FINAL, 'cancelled': line.state == CANCELLED,
             'test': known.get(line_key(line)) or suggested_test(line, order), 'known': line_key(line) in known}
            for number, line in enumerate(report.lines)]

    if request.method == 'POST' and message.status == 'pending':
        catalogue = {str(test.pk): test for test in MedicalTest.objects.all()}
        for row in rows:
            row['test'] = catalogue.get(request.POST.get(row['name'], ''))
        tests = {row['key']: row['test'] for row in rows if row['test'] and row['usable']}
        if order is None:
            messages.error(request, "Choisissez la demande.")
        elif not same_patient(report, order.patient) and 'confirm_patient' not in request.POST:
            messages.error(request, "L'identité est différente : cochez la confirmation après avoir vérifié.")
        else:
            try:
                attach(message, order, tests, request.user, 'replace' in request.POST)
            except NotAttached as error:
                messages.error(request, str(error))
            else:
                remember_codes(report, tests)
                messages.success(request, "Résultats enregistrés. Ils sont dans « Résultats à lire ».")
                return redirect('analyses:analyses_test_detail', pk=order.pk)
    return render(request, 'lab_import/detail.html', {
        'message': message, 'report': report, 'orders': orders, 'order': order, 'rows': rows,
        'same_patient': order is not None and same_patient(report, order.patient),
        'tests': MedicalTest.objects.order_by('name_fr') if message.status == 'pending' else (),
        'filled': order is not None and order.test_results.filter(test_result__gt='').exists()})


@require_POST
def message_reject(request, message_id):
    updated = LabMessage.objects.filter(pk=message_id, status='pending').update(
        status='rejected', handled_at=timezone.now(), handled_by=request.user)
    if updated:
        messages.success(request, "Compte rendu écarté. Il reste dans l'historique.")
    return redirect('lab_import:list')


@require_POST
def message_reopen(request, message_id):
    LabMessage.objects.filter(pk=message_id, status='rejected').update(
        status='pending', handled_at=None, handled_by=None)
    return redirect('lab_import:detail', message_id=message_id)


def codes(request):
    return render(request, 'lab_import/codes.html', {
        'page_obj': Paginator(LabCode.objects.select_related('medical_test'), 50).get_page(request.GET.get('page'))})


@require_POST
def code_delete(request, code_id):
    get_object_or_404(LabCode, pk=code_id).delete()
    messages.success(request, "Association supprimée. Le prochain compte rendu la redemandera.")
    return redirect('lab_import:codes')

# billing/views.py
from decimal import Decimal, InvalidOperation
from itertools import groupby

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from accounts.audit import note_export
from accounts.permissions import DOCTOR, can_see_revenue, is_care_staff
from appointments.services import doctors
from medical_records.models import MedicalAct, Patient
from medical_records.search import parse_day, patient_search
from medical_records.spreadsheet import excel_response

from . import services
from .forms import METHODS, DebtReminderForm, ExpenseForm
from .models import CashClosing, Expense, Invoice, Payment
from .reports import period_report, revenue_series, total
from .services import BillingError, unpaid_patients
from .words import amount_words

ZERO = Decimal(0)
SECRETARY_CASH_DAYS = 7


def parse_amount(text, current=None):
    """Montant saisi, ou la valeur actuelle si le champ est vide."""
    text = (text or '').strip().replace(',', '.').replace(' ', '').replace('\u202f', '').replace('\xa0', '')
    if not text and current is not None:
        return current
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise BillingError("Montant invalide : saisissez un nombre positif, avec 2 décimales au plus.")
    if not amount.is_finite() or amount < 0 or amount.as_tuple().exponent < -2 or amount >= 10 ** 8:
        raise BillingError("Montant invalide : saisissez un nombre positif, avec 2 décimales au plus.")
    return amount


def parse_period(request, default_first=None):
    """Période choisie : (premier jour, dernier jour). Des dates inversées sont remises dans l'ordre."""
    first = parse_day(request.GET.get('from')) or default_first
    last = parse_day(request.GET.get('to'))
    if first and last and last < first:
        first, last = last, first
    return first, last


# --- Factures ---

def _filtered_invoices(request):
    """Factures choisies par les filtres de la page, et les filtres retenus."""
    first, last = parse_period(request)
    status, doctor = request.GET.get('status', ''), request.GET.get('doctor', '')
    query = request.GET.get('q', '').strip()
    invoices = Invoice.objects.select_related('patient', 'consultation__doctor')
    if first:
        invoices = invoices.filter(invoice_date__gte=first)
    if last:
        invoices = invoices.filter(invoice_date__lte=last)
    if status in dict(Invoice.STATUS_CHOICES):
        invoices = invoices.filter(status=status)
    else:
        status = ''
    if doctor.isdigit():
        invoices = invoices.filter(consultation__doctor=doctor)
    else:
        doctor = ''
    if query:
        # Un nombre court est un n° de facture ; plus long, c'est un téléphone.
        invoices = invoices.filter(number=int(query)) if query.isdecimal() and len(query) < 7 else invoices.filter(
            patient__in=Patient.objects.filter(patient_search(query)))
    return invoices.order_by('-invoice_date', '-pk'), {
        'first': first, 'last': last, 'status': status, 'doctor': doctor, 'query': query}


def _sums(invoices):
    """Les factures annulées ne comptent pas dans les totaux."""
    counted = [invoice for invoice in invoices if invoice.status != 'cancelled']
    return {
        'amount': sum((invoice.total_amount for invoice in counted), ZERO),
        'discount': sum((invoice.discount_amount for invoice in counted), ZERO),
        'paid': sum((invoice.amount_paid for invoice in counted), ZERO),
        'unpaid': sum((invoice.unpaid_amount for invoice in counted), ZERO),
    }


@login_required
def invoice_list(request):
    invoices, filters = _filtered_invoices(request)
    page_obj = Paginator(invoices, 20).get_page(request.GET.get('page'))
    groups = {}
    for day, group in groupby(page_obj.object_list, key=lambda invoice: invoice.invoice_date):
        group = list(group)
        groups[day] = {'invoices': group, 'sums': _sums(group)}
    active = {name: value for name, value in filters.items() if value}
    totals = invoices.exclude(status='cancelled').order_by().aggregate(
        amount=Sum('total_amount'), discount=Sum('discount_amount'), paid=Sum('amount_paid')) if active else None
    if totals:
        totals = {name: value or ZERO for name, value in totals.items()}
        totals['unpaid'] = totals['amount'] - totals['discount'] - totals['paid']
    return render(request, 'billing/invoice_list.html', {
        'page_obj': page_obj, 'invoices_by_date_with_sums': groups, 'filters': filters, 'filtered': bool(active),
        'totals': totals, 'statuses': Invoice.STATUS_CHOICES, 'doctors': doctors(), 'active_tab': 'billing'})


@login_required
def invoice_export(request):
    """Factures de la page, avec leurs filtres, pour le comptable."""
    invoices, _ = _filtered_invoices(request)
    methods = dict(Payment.METHOD_CHOICES)
    rows = []
    for invoice in invoices.prefetch_related('items__medical_act', 'payments'):
        paid = [payment for payment in invoice.payments.all() if not payment.cancelled_at]
        doctor = invoice.consultation.doctor
        rows.append([
            invoice.number, invoice.invoice_date, str(invoice.patient), doctor.get_full_name() or doctor.username,
            ', '.join(item.medical_act.name for item in invoice.items.all()),
            invoice.total_amount, invoice.discount_amount, invoice.amount_paid,
            ZERO if invoice.status == 'cancelled' else invoice.unpaid_amount, invoice.get_status_display(),
            ', '.join(dict.fromkeys(methods[payment.method] for payment in paid)),
            max((payment.paid_on for payment in paid), default=None), invoice.insurer_name])
    note_export(request, f"{len(rows)} factures")
    return excel_response('factures', 'Factures', [
        'N°', 'Date', 'Patient', 'Médecin', 'Actes', 'Total (DA)', 'Remise (DA)', 'Payé (DA)', 'Reste dû (DA)',
        'Statut', 'Mode de paiement', 'Dernier paiement', 'Assurance'], rows)


def _invoice_action(request, invoice):
    """Exécute l'action demandée et renvoie le message à afficher."""
    action, reason = request.POST.get('action'), request.POST.get('reason')
    if action == 'pay':
        method = request.POST.get('method')
        if method not in dict(METHODS):
            raise BillingError("Choisissez le mode de paiement.")
        day = request.POST.get('paid_on')
        paid_on = parse_day(day)
        if day and not paid_on:
            raise BillingError("Date de paiement invalide.")
        payment = services.add_payment(
            invoice, parse_amount(request.POST.get('amount')), method, request.user, paid_on,
            request.POST.get('note', '').strip())
        return f"Paiement de {payment.amount} DA enregistré (reçu n° {payment.number})."
    if action == 'discount':
        amount = parse_amount(request.POST.get('discount_amount'))
        if request.POST.get('discount_unit') == 'percent':
            amount, reason = services.percent_discount(invoice, amount, reason)
        services.set_discount(invoice, amount, request.user, reason)
        return f"Remise de {amount} DA enregistrée." if amount else "Remise enlevée."
    if action == 'cancel':
        services.cancel_invoice(invoice, request.user, reason)
        return "Facture annulée. Son numéro et son contenu sont gardés."
    if action == 'restore':
        services.restore_invoice(invoice, request.user, reason)
        return "Facture rétablie."
    if action == 'add_act':
        if not is_care_staff(request.user):
            raise PermissionDenied
        act_id = request.POST.get('medical_act', '')
        act = MedicalAct.objects.filter(pk=act_id).first() if act_id.isdigit() else None
        if act is None:
            raise BillingError("Choisissez un acte.")
        services.add_act(invoice, act, request.user, reason)
        return f"Acte « {act.name} » ajouté à la facture et à la consultation."
    if action == 'notes':
        Invoice.objects.filter(pk=invoice.pk).update(notes=request.POST.get('notes', '').strip())
        return "Notes enregistrées."
    raise BillingError("Action inconnue.")


@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(Invoice.objects.select_related('patient', 'consultation__doctor'), pk=pk)
    if request.method == 'POST':
        try:
            messages.success(request, _invoice_action(request, invoice))
        except BillingError as error:
            messages.error(request, str(error))
        return redirect('billing:invoice_detail', pk=pk)
    return render(request, 'billing/invoice_detail.html', {
        'invoice': invoice, 'methods': METHODS, 'today': timezone.localdate(), 'active_tab': 'billing',
        'payments': invoice.payments.select_related('received_by', 'cancelled_by', 'refund'),
        'events': invoice.events.select_related('author'), 'items': invoice.items.select_related('medical_act'),
        'acts': MedicalAct.objects.exclude(price=None).order_by('name') if is_care_staff(request.user) else []})


@login_required
@require_POST
def payment_cancel(request, payment_id):
    payment = get_object_or_404(Payment, pk=payment_id)
    try:
        kind = services.cancel_payment(payment, request.user, request.POST.get('reason'))
    except BillingError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Paiement annulé." if kind == 'payment_cancelled' else (
            "La caisse de ce jour est clôturée : un remboursement a été inscrit à la date d'aujourd'hui."))
    return redirect('billing:invoice_detail', pk=payment.invoice_id)


@login_required
def invoice_print(request, pk):
    invoice = get_object_or_404(Invoice.objects.select_related('patient', 'consultation__doctor'), pk=pk)
    return render(request, 'billing/invoice_print.html', {
        'invoice': invoice, 'amount_words': amount_words(invoice.net_amount),
        'payments': invoice.payments.filter(cancelled_at=None)})


@login_required
def receipt_print(request, payment_id):
    payment = get_object_or_404(Payment.objects.select_related('invoice__patient', 'received_by'), pk=payment_id)
    # Le reste dû le jour du reçu, et non celui d'aujourd'hui.
    earlier = payment.invoice.payments.filter(cancelled_at=None, pk__lte=payment.pk).aggregate(total=Sum('amount'))['total'] or ZERO
    return render(request, 'billing/receipt_print.html', {
        'payment': payment, 'invoice': payment.invoice, 'amount_words': amount_words(payment.amount),
        'remaining': max(ZERO, payment.invoice.net_amount - earlier)})


# --- Un patient ---

def _statement(patient):
    """Factures et paiements du patient, dans l'ordre, avec le solde après chaque ligne."""
    lines = []
    for invoice in patient.invoices.exclude(status='cancelled').prefetch_related('payments'):
        lines.append((invoice.invoice_date, 0, invoice.pk, f"Facture n° {invoice.number}", invoice.net_amount, None))
        for payment in invoice.payments.all():
            if not payment.cancelled_at:
                label = 'Remboursement' if payment.amount < 0 else 'Paiement'
                lines.append((payment.paid_on, 1, payment.pk,
                              f"{label} (reçu n° {payment.number}, facture n° {invoice.number})", None, payment.amount))
    balance, rows = ZERO, []
    for day, _, _, label, debit, credit in sorted(lines, key=lambda line: line[:3]):
        balance += (debit or ZERO) - (credit or ZERO)
        rows.append({'date': day, 'label': label, 'debit': debit, 'credit': credit, 'balance': balance})
    return rows, balance


@login_required
def patient_invoice_list(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    invoices = patient.invoices.order_by('-invoice_date', '-pk')
    counted = invoices.exclude(status='cancelled').order_by().aggregate(
        amount=Sum('total_amount'), discount=Sum('discount_amount'), paid=Sum('amount_paid'))
    return render(request, 'billing/patient_invoice_list.html', {
        'page_obj': Paginator(invoices, 10).get_page(request.GET.get('page')), 'patient': patient,
        'balance': services.patient_balance(patient), 'totals': {k: v or ZERO for k, v in counted.items()},
        'reminders': patient.debt_reminders.select_related('author'), 'reminder_form': DebtReminderForm(),
        'active_tab': 'billing', 'record_tab': 'billing'})


@login_required
def patient_statement_print(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    rows, balance = _statement(patient)
    # L'en-tête porte le nom du médecin s'il est le seul à avoir suivi ce patient.
    doctors = {invoice.consultation.doctor for invoice in
               patient.invoices.exclude(status='cancelled').select_related('consultation__doctor')}
    return render(request, 'billing/statement_print.html', {
        'patient': patient, 'rows': rows, 'balance': balance, 'doctor': doctors.pop() if len(doctors) == 1 else None})


@login_required
def unpaid_invoice_list(request):
    patients, today = unpaid_patients(), timezone.localdate()
    page_obj = Paginator(patients, 10).get_page(request.GET.get('page'))
    for patient in page_obj:
        patient.debt_days = (today - patient.first_unpaid_date).days
        for invoice in patient.unpaid_invoices:
            invoice.age_days = (today - invoice.invoice_date).days
    bands = services.debt_by_age()
    return render(request, 'billing/unpaid_invoice_list.html', {
        'page_obj': page_obj, 'bands': bands, 'grand_total': sum((band[2] for band in bands), ZERO),
        'patient_count': page_obj.paginator.count, 'reminder_form': DebtReminderForm(), 'active_tab': 'billing'})


@login_required
@require_POST
def debt_reminder_add(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    form = DebtReminderForm(request.POST)
    if form.is_valid():
        form.instance.patient, form.instance.author = patient, request.user
        form.save()
        messages.success(request, f"Relance de {patient} notée.")
    else:
        messages.error(request, "Relance non enregistrée : vérifiez le moyen et le résultat.")
    if request.POST.get('back') == 'unpaid':
        return redirect('billing:unpaid_invoice_list')
    return redirect('billing:patient_invoice_list', patient_id=patient_id)


# --- Caisse, dépenses et revenus ---

@login_required
def cash_day(request):
    """Caisse d'un jour : encaissements, dépenses et clôture."""
    today = timezone.localdate()
    day = parse_day(request.GET.get('date')) or today
    closing = CashClosing.objects.filter(date=day, reopened_at=None).select_related('closed_by').first()
    if not can_see_revenue(request.user):
        # Le secrétariat tient la caisse, mais ne remonte pas dans les revenus.
        if day > today or (today - day).days > SECRETARY_CASH_DAYS or (closing and day != today):
            raise PermissionDenied
    if request.method == 'POST':
        try:
            if request.POST.get('action') == 'reopen':
                if request.user.user_type != DOCTOR:
                    raise PermissionDenied
                services.reopen_cash(day, request.user, request.POST.get('reason'))
                messages.success(request, "Caisse rouverte. Pensez à la clôturer de nouveau.")
            else:
                services.close_cash(
                    day, parse_amount(request.POST.get('counted_cash')), request.user, request.POST.get('note', ''))
                messages.success(request, f"Caisse du {day:%d/%m/%Y} clôturée.")
        except BillingError as error:
            messages.error(request, str(error))
        return redirect(f"{request.path}?{urlencode({'date': day.isoformat()})}")
    return render(request, 'billing/cash_day.html', {
        **services.cash_day(day), 'day': day, 'today': today, 'closing': closing,
        'reopened': CashClosing.objects.filter(date=day).exclude(reopened_at=None).select_related('closed_by', 'reopened_by'),
        'can_reopen': request.user.user_type == DOCTOR,
        'recent': CashClosing.objects.filter(reopened_at=None).select_related('closed_by')[:10]
        if can_see_revenue(request.user) else [], 'active_tab': 'billing'})


@login_required
def expense_add(request):
    form = ExpenseForm(request.POST) if request.method == 'POST' else ExpenseForm()
    if request.method == 'POST' and form.is_valid():
        try:
            services.add_expense(form.save(commit=False), request.user)
        except BillingError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, "Dépense enregistrée.")
            return redirect('billing:expense_list' if can_see_revenue(request.user) else 'billing:cash_day')
    return render(request, 'billing/expense_form.html', {'form': form, 'active_tab': 'billing'})


@login_required
def expense_list(request):
    today = timezone.localdate()
    first, last = parse_period(request, today.replace(day=1))
    last = last or max(first, today)
    expenses = Expense.objects.filter(spent_on__range=(first, last)).select_related('created_by', 'cancelled_by')
    return render(request, 'billing/expense_list.html', {
        'page_obj': Paginator(expenses, 20).get_page(request.GET.get('page')), 'first': first, 'last': last,
        'total': total(expenses.filter(cancelled_at=None)), 'active_tab': 'billing'})


@login_required
@require_POST
def expense_cancel(request, expense_id):
    try:
        services.cancel_expense(get_object_or_404(Expense, pk=expense_id), request.user, request.POST.get('reason'))
        messages.success(request, "Dépense annulée.")
    except BillingError as error:
        messages.error(request, str(error))
    return redirect('billing:expense_list')


@login_required
def revenue_report(request):
    today = timezone.localdate()
    first, last = parse_period(request, today.replace(day=1))
    last = last or max(first, today)
    days, weeks, months = revenue_series()
    return render(request, 'billing/revenue_report.html', {
        'report': period_report(first, last), 'first': first, 'last': last,
        'daily_revenue_list': days[::-1], 'weekly_revenue_list': weeks[::-1], 'monthly_revenue_list': months[::-1],
        'daily_chart_labels': [str(item['date'].day) for item in days],
        'daily_chart_values': [float(item['total_revenue']) for item in days],
        'weekly_chart_labels': [f"{item['week']:%d/%m}" for item in weeks],
        'weekly_chart_values': [float(item['total_revenue']) for item in weeks],
        'monthly_chart_labels': [date_format(item['month'], 'F') for item in months],
        'monthly_chart_values': [float(item['total_revenue']) for item in months],
        'current_month_name': date_format(today, 'F Y'), 'active_tab': 'billing'})

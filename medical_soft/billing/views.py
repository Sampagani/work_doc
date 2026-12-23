# billing/views.py
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from .models import Invoice
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from medical_records.models import Patient
from django.contrib import messages
from django.db import OperationalError
from django.db.models import Q, F, Max, Prefetch, Sum, Value, DecimalField
from django.db.models.functions import TruncMonth, Coalesce
from decimal import Decimal, InvalidOperation
from collections import defaultdict, OrderedDict
from itertools import groupby
from django.utils import timezone
from datetime import timedelta, date as datetime_date
from django.urls import reverse
import calendar # Import the calendar module


# @login_required
# def invoice_list(request):
#     invoices = Invoice.objects.all().order_by('-invoice_date', 'consultation__started_at')
#     paginator = Paginator(invoices, 10)  # Show 10 invoices per page
#     page_number = request.GET.get('page')
#     try:
#         page_obj = paginator.get_page(page_number)
#     except PageNotAnInteger:
#         page_obj = paginator.page(1)
#     except EmptyPage:
#         page_obj = paginator.page(paginator.num_pages)

#     # Group invoices by date - preserve order of dates
#     invoices_by_date = OrderedDict()
#     for invoice_date, invoice_group in groupby(page_obj.object_list, key=lambda invoice: invoice.invoice_date):
#         invoices_by_date[invoice_date] = list(invoice_group)


#     context = {
#         'page_obj': page_obj,  # Pass the paginated page object
#         # 'row_colors': cycle(['#f8f9fa', '#ffffff']),  # Pass the cycle iterator remove this
#         'invoices_by_date': invoices_by_date,  # Pass the grouped invoices
#         'active_tab': 'billing',
#     }
#     return render(request, 'billing/invoice_list.html', context)




# Other views (invoice_detail, patient_invoice_list, etc.) remain the same

@login_required
def invoice_list(request):
    # Fetch all invoices initially, ordered correctly
    invoice_list_qs = Invoice.objects.all().order_by('-invoice_date', 'consultation__started_at')
    paginator = Paginator(invoice_list_qs, 10)  # Show 10 invoices per page
    page_number = request.GET.get('page')

    try:
        page_obj = paginator.get_page(page_number)
    except PageNotAnInteger:
        # If page is not an integer, deliver first page.
        page_obj = paginator.page(1)
    except EmptyPage:
        # If page is out of range (e.g. 9999), deliver last page of results.
        page_obj = paginator.page(paginator.num_pages)

    # --- Group invoices AND calculate sums for each date on the CURRENT PAGE ---
    invoices_by_date_with_sums = OrderedDict()
    # Group by date using the invoices from the current page object
    for invoice_date, group_iterator in groupby(page_obj.object_list, key=lambda invoice: invoice.invoice_date):
        # Convert iterator to list to reuse it
        invoice_group = list(group_iterator)

        # Calculate sums for this group
        total_amount_group = sum(inv.total_amount for inv in invoice_group) # Sum total amount for the group
        total_paid = sum(inv.amount_paid or Decimal(0) for inv in invoice_group)
        # unpaid_amount is a property, so it calculates for each inv
        total_unpaid = sum(inv.unpaid_amount for inv in invoice_group)
        total_discount = sum(inv.discount_amount or Decimal(0) for inv in invoice_group)

        # Store both the list of invoices and the calculated sums
        invoices_by_date_with_sums[invoice_date] = {
            'invoices': invoice_group,
            'sums': {
                'amount': total_amount_group, # Store total amount sum
                'paid': total_paid,
                'unpaid': total_unpaid,
                'discount': total_discount,
            }
        }

    # --- REMOVED Grand Totals Calculation ---

    context = {
        'page_obj': page_obj,  # Pass the paginated page object
        # Pass the structure containing invoices and sums per date
        'invoices_by_date_with_sums': invoices_by_date_with_sums,
        # --- REMOVED grand_totals from context ---
        'active_tab': 'billing',
    }
    return render(request, 'billing/invoice_list.html', context)



# ... other views (unpaid_invoice_list, revenue_report) remain the same
def parse_amount(text, current):
    """Montant saisi, ou la valeur actuelle si le champ est vide."""
    text = (text or '').strip().replace(',', '.')
    if not text:
        return current
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise ValueError(text)
    if not amount.is_finite() or amount < 0 or amount.as_tuple().exponent < -2:
        raise ValueError(text)
    return amount


@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)

    if request.method == 'POST':
        if 'status' in request.POST:
            new_status = request.POST['status']
            if new_status not in dict(Invoice.STATUS_CHOICES):
                messages.error(request, "Statut de facture inconnu.")
                return redirect('billing:invoice_detail', pk=pk)
            if new_status == 'paid':
                invoice.amount_paid = max(Decimal(0), invoice.total_amount - invoice.discount_amount)
            invoice.status = new_status
            invoice.save()
            messages.success(request, 'Invoice status updated successfully!')
        elif 'amount_paid' in request.POST:
            try:
                amount_paid = parse_amount(request.POST.get('amount_paid'), invoice.amount_paid)
                discount_amount = parse_amount(request.POST.get('discount_amount'), invoice.discount_amount)
            except ValueError:
                messages.error(request, "Montant invalide : saisissez un nombre positif, avec 2 décimales au plus.")
                return redirect('billing:invoice_detail', pk=pk)

            amounts_changed = (amount_paid, discount_amount) != (invoice.amount_paid, invoice.discount_amount)
            if amounts_changed:
                if amount_paid + discount_amount > invoice.total_amount:
                    messages.error(
                        request,
                        f"Paiement ({amount_paid}) et remise ({discount_amount}) dépassent "
                        f"le total de la facture ({invoice.total_amount}). Rien n'a été enregistré."
                    )
                    return redirect('billing:invoice_detail', pk=pk)
                invoice.amount_paid = amount_paid
                invoice.discount_amount = discount_amount
                if invoice.unpaid_amount == 0:
                    invoice.status = 'paid'
                else:
                    invoice.status = 'partially_paid' if amount_paid > 0 else 'pending'
            if request.POST.get('notes'):
                invoice.notes = request.POST['notes']
            invoice.save()
            messages.success(request, 'Payment/Discount recorded successfully!')

        return redirect('billing:invoice_detail', pk=pk)

    return render(request, 'billing/invoice_detail.html', {'invoice': invoice, 'active_tab': 'billing'})


@login_required
def patient_invoice_list(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    invoices = Invoice.objects.filter(patient=patient).order_by('-invoice_date')
    paginator = Paginator(invoices, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    return render(request, 'billing/patient_invoice_list.html', {'page_obj': page_obj, 'patient': patient, 'active_tab': 'billing'})

@login_required
def unpaid_invoice_list(request):
    unpaid = Q(invoices__status__in=['pending', 'partially_paid'])
    patients = Patient.objects.annotate(
        total_unpaid=Sum(
            F('invoices__total_amount') - F('invoices__amount_paid') - F('invoices__discount_amount'),
            filter=unpaid
        ),
        last_unpaid_date=Max('invoices__invoice_date', filter=unpaid),
    ).filter(last_unpaid_date__isnull=False).order_by('-last_unpaid_date', 'pk').prefetch_related(
        Prefetch(
            'invoices',
            queryset=Invoice.objects.filter(status__in=['pending', 'partially_paid']).order_by('-invoice_date', '-pk'),
            to_attr='unpaid_invoices',
        )
    )

    paginator = Paginator(patients, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    return render(request, 'billing/unpaid_invoice_list.html', {'page_obj': page_obj, 'active_tab': 'billing'})


@login_required
def revenue_report(request):
    today = timezone.now().date()
    current_year = today.year
    current_month = today.month

    # --- Determine date ranges ---
    first_day_current_month = today.replace(day=1)
    _, num_days_in_month = calendar.monthrange(current_year, current_month) # Still needed for monthly range
    # We don't strictly need last_day_current_month for daily if only going up to today
    # last_day_current_month = today.replace(day=num_days_in_month)

    # --- Fetch Actual Revenue Data (Paid/Partially Paid) ---
    # Fetch data only up to TODAY for the current month
    invoices_current_month_paid = Invoice.objects.filter(
        invoice_date__gte=first_day_current_month,
        invoice_date__lte=today, # <<<--- CHANGED: Filter up to today
        invoice_date__isnull=False,
        status__in=['paid', 'partially_paid']
    ).values('invoice_date').annotate(
        daily_total=Sum(Coalesce(F('amount_paid'), Value(0), output_field=DecimalField()))
    ).order_by('invoice_date')

    # --- Process Daily Data (Current Month - Up to Today) ---
    # Create a dictionary for actual revenue keyed by date
    actual_daily_revenue = {item['invoice_date']: item['daily_total'] for item in invoices_current_month_paid}

    # Create the list for days from 1st up to TODAY, initialized with zero revenue
    days_up_to_today_list = []
    # <<<--- CHANGED: Loop only up to today's day number --->>>
    for day_num in range(1, today.day + 1):
        current_date = datetime_date(current_year, current_month, day_num)
        revenue = actual_daily_revenue.get(current_date, Decimal(0)) # Get actual or default to 0
        days_up_to_today_list.append({'date': current_date, 'total_revenue': revenue})

    # Prepare data for template (list sorted desc, chart data asc)
    # Use the list containing days only up to today
    daily_revenue_list = sorted(days_up_to_today_list, key=lambda item: item['date'], reverse=True)
    daily_chart_labels = [str(item['date'].day) for item in days_up_to_today_list] # Use day number for label
    daily_chart_values = [float(item['total_revenue']) for item in days_up_to_today_list]


    # --- Process Weekly Data (Current Month - Calculation based on data up to today) ---
    # Fetch relevant invoices for the month UP TO TODAY again
    invoices_current_month_raw_to_today = Invoice.objects.filter(
        invoice_date__gte=first_day_current_month,
        invoice_date__lte=today, # <<<--- CHANGED: Filter up to today
        invoice_date__isnull=False,
        status__in=['paid', 'partially_paid']
    ).values('invoice_date', 'amount_paid').order_by('invoice_date')

    # Aggregate weekly revenue in Python
    actual_weekly_revenue = defaultdict(Decimal)
    weeks_processed = set() # Keep track of unique week start dates processed
    for inv in invoices_current_month_raw_to_today:
        revenue = (inv['amount_paid'] or Decimal(0))
        start_of_week = inv['invoice_date'] - timedelta(days=inv['invoice_date'].weekday())
        actual_weekly_revenue[start_of_week] += revenue
        weeks_processed.add(start_of_week) # Track weeks with actual data

    # Create the full list for weeks intersecting the month UP TO TODAY
    all_weeks_list = []
    temp_date = first_day_current_month
    processed_display_weeks = set()
    while temp_date <= today: # <<<--- CHANGED: Loop only up to today
        start_of_week = temp_date - timedelta(days=temp_date.weekday())
        # Ensure week starts within reasonable bounds (e.g., starts in the current month or just before)
        # And avoid adding duplicates
        if start_of_week >= first_day_current_month - timedelta(days=6) and start_of_week not in processed_display_weeks:
             revenue = actual_weekly_revenue.get(start_of_week, Decimal(0))
             all_weeks_list.append({'week': start_of_week, 'total_revenue': revenue})
             processed_display_weeks.add(start_of_week)
        temp_date += timedelta(days=1)


    # Prepare data for template
    weekly_revenue_list = sorted(all_weeks_list, key=lambda item: item['week'], reverse=True)
    # Sort for chart based on the filtered list
    weekly_revenue_list_sorted_asc = sorted(all_weeks_list, key=lambda item: item['week'])
    weekly_chart_labels = [item['week'].strftime("%Y-%m-%d") for item in weekly_revenue_list_sorted_asc]
    weekly_chart_values = [float(item['total_revenue']) for item in weekly_revenue_list_sorted_asc]


    # --- Monthly Data (List & Chart - Current Year - Up to Current Month) ---
    # (This logic already implicitly handles showing months up to the current one)
    monthly_revenue_list = []
    monthly_chart_labels = []
    monthly_chart_values = []
    try:
        # Fetch actual monthly revenue
        monthly_revenue_qs = Invoice.objects.filter(
            invoice_date__year=current_year,
            invoice_date__lte=today, # Filter invoices up to today for calculation
            invoice_date__isnull=False,
            status__in=['paid', 'partially_paid']
        ).annotate(
            month_date=TruncMonth('invoice_date')
        ).values('month_date').annotate(
            monthly_total=Sum(Coalesce(F('amount_paid'), Value(0), output_field=DecimalField()))
        ).order_by('month_date')

        actual_monthly_revenue = {item['month_date']: item['monthly_total'] for item in monthly_revenue_qs}

        # Generate all months for the year UP TO CURRENT MONTH
        all_months_list = []
        for month_num in range(1, 13):
             current_month_start = datetime_date(current_year, month_num, 1)
             # Only include months up to the current month
             if current_month_start <= today.replace(day=1): # Compare with start of current month
                 revenue = actual_monthly_revenue.get(current_month_start, Decimal(0))
                 all_months_list.append({'month': current_month_start, 'total_revenue': revenue})

        # Prepare for template
        monthly_revenue_list = sorted(all_months_list, key=lambda item: item['month'], reverse=True)
        monthly_chart_labels = [item['month'].strftime("%B") for item in all_months_list] # Use the generated list
        monthly_chart_values = [float(item['total_revenue']) for item in all_months_list]

    except OperationalError:
         messages.warning(request, "Database aggregation for monthly revenue failed.")
         monthly_revenue_list = []
         monthly_chart_labels = []
         monthly_chart_values = []
    except Exception as e:
        messages.error(request, f"Error calculating monthly revenue: {e}")


    context = {
        'daily_revenue_list': daily_revenue_list,
        'weekly_revenue_list': weekly_revenue_list,
        'monthly_revenue_list': monthly_revenue_list,
        'daily_chart_labels': daily_chart_labels,
        'daily_chart_values': daily_chart_values,
        'weekly_chart_labels': weekly_chart_labels,
        'weekly_chart_values': weekly_chart_values,
        'monthly_chart_labels': monthly_chart_labels,
        'monthly_chart_values': monthly_chart_values,
        'current_month_name': today.strftime("%B %Y"),
        'active_tab': 'billing'
    }

    return render(request, 'billing/revenue_report.html', context)
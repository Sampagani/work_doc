"""Revenus, dépenses et bénéfice. Un revenu est compté le jour où il est encaissé."""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from medical_records.models import Consultation

from .models import Expense, InvoiceItem, Payment
from .services import _by_method

ZERO = Decimal(0)


def received(first, last):
    """Paiements comptés entre ces deux jours, remboursements déduits."""
    return Payment.objects.filter(cancelled_at=None, paid_on__range=(first, last))


def total(queryset):
    return queryset.aggregate(total=Sum('amount'))['total'] or ZERO


def month_start(day, months_back=0):
    index = day.year * 12 + day.month - 1 - months_back
    return date(index // 12, index % 12 + 1, 1)


def period_report(first, last):
    payments = received(first, last)
    expenses = Expense.objects.filter(cancelled_at=None, spent_on__range=(first, last))
    categories = dict(Expense.CATEGORY_CHOICES)
    by_doctor = [
        (f"Dr. {row['invoice__consultation__doctor__last_name'] or row['invoice__consultation__doctor__username']}", row['total'])
        for row in payments.order_by().values(
            'invoice__consultation__doctor', 'invoice__consultation__doctor__last_name',
            'invoice__consultation__doctor__username').annotate(total=Sum('amount')).order_by('-total')]
    by_act = InvoiceItem.objects.filter(
        invoice__invoice_date__range=(first, last)).exclude(invoice__status='cancelled').order_by().values(
        'medical_act__name').annotate(count=Count('pk'), total=Sum('price')).order_by('-total', 'medical_act__name')
    income, spent = total(payments), total(expenses)
    return {
        'income': income, 'spent': spent, 'profit': income - spent,
        'by_doctor': by_doctor,
        'by_act': [(row['medical_act__name'], row['count'], row['total']) for row in by_act],
        'by_method': _by_method(payments.order_by('method').values('method').annotate(total=Sum('amount'))),
        'by_category': [(categories[row['category']], row['total']) for row in expenses.order_by().values(
            'category').annotate(total=Sum('amount')).order_by('-total')],
    }


def revenue_series():
    """Listes du plus ancien au plus récent : jours et semaines du mois en cours, mois de l'année."""
    today = timezone.localdate()
    month, year = today.replace(day=1), today.replace(month=1, day=1)
    per_day = dict(received(month, today).order_by().values_list('paid_on').annotate(Sum('amount')))
    days = [{'date': month + timedelta(days=n), 'total_revenue': per_day.get(month + timedelta(days=n), ZERO)}
            for n in range(today.day)]
    weeks = {}
    for day in days:
        week = day['date'] - timedelta(days=day['date'].weekday())
        weeks[week] = weeks.get(week, ZERO) + day['total_revenue']
    per_month = dict(received(year, today).annotate(month=TruncMonth('paid_on')).order_by().values_list(
        'month').annotate(Sum('amount')))
    months = [date(today.year, number, 1) for number in range(1, today.month + 1)]
    return (days, [{'week': week, 'total_revenue': amount} for week, amount in weeks.items()],
            [{'month': item, 'total_revenue': per_month.get(item, ZERO)} for item in months])


def home_figures():
    """Recette et consultations du jour et du mois, comparées au mois précédent à la même date."""
    today = timezone.localdate()
    start, previous = month_start(today), month_start(today, 1)
    previous_end = start - timedelta(days=1)
    same_day = min(previous + timedelta(days=today.day - 1), previous_end)

    def visits(first, last):
        return Consultation.objects.filter(started_at__date__range=(first, last)).exclude(status='cancelled').count()

    income, before = total(received(start, today)), total(received(previous, same_day))
    return {
        'today_income': total(received(today, today)), 'month_income': income,
        'previous_income': before, 'previous_full_income': total(received(previous, previous_end)),
        'change': round((income - before) * 100 / before) if before > 0 else None,
        'today_visits': visits(today, today), 'month_visits': visits(start, today),
        'previous_visits': visits(previous, same_day), 'same_day': same_day,
    }

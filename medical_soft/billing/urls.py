# billing/urls.py
from django.urls import path
from . import views

app_name = 'billing'

urlpatterns = [
    path('', views.invoice_list, name='invoice_list'),
    path('export/', views.invoice_export, name='invoice_export'),
    path('<int:pk>/', views.invoice_detail, name='invoice_detail'),
    path('<int:pk>/print/', views.invoice_print, name='invoice_print'),
    path('payments/<int:payment_id>/print/', views.receipt_print, name='receipt_print'),
    path('payments/<int:payment_id>/cancel/', views.payment_cancel, name='payment_cancel'),
    path('patient/<int:patient_id>/', views.patient_invoice_list, name='patient_invoice_list'),
    path('patient/<int:patient_id>/print/', views.patient_statement_print, name='patient_statement_print'),
    path('patient/<int:patient_id>/reminder/', views.debt_reminder_add, name='debt_reminder_add'),
    path('unpaid/', views.unpaid_invoice_list, name='unpaid_invoice_list'),
    path('cash/', views.cash_day, name='cash_day'),
    path('expenses/', views.expense_list, name='expense_list'),
    path('expenses/add/', views.expense_add, name='expense_add'),
    path('expenses/<int:expense_id>/cancel/', views.expense_cancel, name='expense_cancel'),
    path('revenue/', views.revenue_report, name='revenue_report'),
]

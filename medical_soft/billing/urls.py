# billing/urls.py
from django.urls import path
from . import views

app_name = 'billing'

urlpatterns = [
    path('', views.invoice_list, name='invoice_list'),
    path('<int:pk>/', views.invoice_detail, name='invoice_detail'),
    path('patient/<int:patient_id>/', views.patient_invoice_list, name='patient_invoice_list'),
    path('unpaid/', views.unpaid_invoice_list, name='unpaid_invoice_list'),  # New URL
     path('revenue/', views.revenue_report, name='revenue_report'), 
]
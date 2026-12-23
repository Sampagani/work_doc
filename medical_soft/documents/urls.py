from django.urls import path

from . import views

app_name = 'documents'

urlpatterns = [
    path('patient/<int:patient_id>/', views.patient_document_list, name='patient_documents'),
    path('patient/<int:patient_id>/summary/print/', views.summary_print, name='summary_print'),
    path('patient/<int:patient_id>/consents/', views.consent_list, name='consent_list'),
    path('consent/<int:consent_id>/print/', views.consent_print, name='consent_print'),
    path('consent/<int:consent_id>/decision/', views.consent_decide, name='consent_decide'),
    path('consent/<int:consent_id>/withdraw/', views.consent_withdraw, name='consent_withdraw'),
    path('print/<str:kind>/<int:record_id>/', views.print_issue, name='print_issue'),
    path('copy/<int:print_id>/', views.print_copy, name='print_copy'),
    path('verify/', views.verify, name='verify_form'),
    path('verify/<str:code>/', views.verify, name='verify'),
]

# medical_records/urls.py
from django.urls import path
from . import views

app_name = 'medical_records'

urlpatterns = [
    path('patients/', views.patient_list, name='patient_list'),
    path('patients/add/', views.patient_add, name='patient_add'),
    path('patients/<int:pk>/', views.patient_detail, name='patient_detail'),
    path('patients/<int:pk>/edit/', views.patient_edit, name='patient_edit'),
    path('patients/<int:pk>/delete/', views.patient_delete, name='patient_delete'),
    path('patients/<int:pk>/archive/', views.patient_archive, name='patient_archive'),
    path('patients/<int:pk>/restore/', views.patient_restore, name='patient_restore'),
    path('patients/<int:patient_pk>/allergies/add/', views.allergy_add, name='allergy_add'),
    path('patients/<int:patient_pk>/allergies/none/', views.declare_no_allergies, name='declare_no_allergies'),
    path('allergies/<int:pk>/delete/', views.allergy_delete, name='allergy_delete'),
    path('patients/<int:pk>/add_to_waiting/', views.add_to_waiting_list, name='add_to_waiting_list'),
    path('patients/<int:pk>/remove_from_waiting/', views.remove_from_waiting_list, name='remove_from_waiting_list'),
    path('patients/<int:pk>/start_consultation/', views.start_consultation, name='start_consultation'),

    # Medical History URLs
    path('patients/<int:patient_pk>/medical_history/add/', views.medical_history_add, name='medical_history_add'),
    path('patients/<int:patient_pk>/medical_history/', views.medical_history_detail, name='medical_history_detail'),
    path('patients/<int:patient_pk>/medical_history/edit/', views.medical_history_edit, name='medical_history_edit'),


    # Consultation URL
    path('consultation/<int:consultation_id>/', views.ConsultationView.as_view(), name='consultation_page'),
    path('consultation/<int:consultation_id>/history/', views.consultation_history, name='consultation_history'),
     path('consultation/<int:pk>/delete/', views.consultation_delete, name='consultation_delete'),
    # Medicine search
    path('api/medicines/search', views.search_medicines, name='search_medicines'),

    path('save_medical_history/<int:pk>/', views.save_medical_history, name='save_medical_history'),

    # *** NEW: Patient Report URL ***
    path('patient/<int:patient_id>/report/', views.patient_report_view, name='patient_report'),
]
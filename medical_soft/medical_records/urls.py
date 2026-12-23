# medical_records/urls.py
from django.urls import path
from . import record_views, views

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
    path('patients/export/', views.patient_export, name='patient_export'),
    path('patients/<int:pk>/priority/', views.waiting_priority, name='waiting_priority'),
    path('patients/<int:pk>/remove_from_waiting/', views.remove_from_waiting_list, name='remove_from_waiting_list'),
    path('patients/<int:pk>/start_consultation/', views.start_consultation, name='start_consultation'),

    # Dossier structuré
    path('patients/<int:patient_pk>/timeline/', record_views.patient_timeline, name='patient_timeline'),
    path('patients/<int:patient_pk>/compare/', record_views.compare_consultations, name='compare_consultations'),
    path('patients/<int:patient_pk>/problems/add/', record_views.problem_add, name='problem_add'),
    path('problems/<int:pk>/edit/', record_views.problem_edit, name='problem_edit'),
    path('problems/<int:pk>/delete/', record_views.problem_delete, name='problem_delete'),
    path('patients/<int:patient_pk>/vaccinations/add/', record_views.vaccination_add, name='vaccination_add'),
    path('vaccinations/<int:pk>/edit/', record_views.vaccination_edit, name='vaccination_edit'),
    path('vaccinations/<int:pk>/delete/', record_views.vaccination_delete, name='vaccination_delete'),
    path('consultation/<int:consultation_id>/draft/', record_views.consultation_draft, name='consultation_draft'),
    path('consultation/<int:consultation_id>/addendum/', record_views.addendum_add, name='addendum_add'),
    path('api/diagnosis-codes/', record_views.search_diagnosis_codes, name='search_diagnosis_codes'),
    path('consultation-templates/', record_views.template_list, name='consultation_template_list'),
    path('consultation-templates/add/', record_views.template_edit, name='consultation_template_add'),
    path('consultation-templates/<int:template_id>/edit/', record_views.template_edit, name='consultation_template_edit'),
    path('consultation-templates/<int:template_id>/delete/', record_views.template_delete, name='consultation_template_delete'),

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

from django.urls import path
from . import views

app_name = 'orientations'

urlpatterns = [
    # Orientation Letter URLs
    path('letter/create/<int:consultation_id>/', views.orientation_letter_create, name='orientation_letter_create'),
    path('letter/<int:pk>/', views.orientation_letter_detail, name='orientation_letter_detail'),
    path('letter/<int:pk>/update/', views.orientation_letter_update, name='orientation_letter_update'),
    path('letter/<int:pk>/delete/', views.orientation_letter_delete, name='orientation_letter_delete'),
    path('letter/<int:pk>/print/', views.orientation_letter_print, name='orientation_letter_print'),
    path('patient/<int:patient_id>/letters/', views.patient_orientation_letters, name='patient_orientation_letters'),

    # Medical Certificate URLs
    path('certificate/create/<int:consultation_id>/', views.medical_certificate_create, name='medical_certificate_create'),
    path('certificate/<int:pk>/', views.medical_certificate_detail, name='medical_certificate_detail'),
    path('certificate/<int:pk>/update/', views.medical_certificate_update, name='medical_certificate_update'),
    path('certificate/<int:pk>/delete/', views.medical_certificate_delete, name='medical_certificate_delete'),
    path('certificate/<int:pk>/print/', views.medical_certificate_print, name='medical_certificate_print'),
    # *** NEW URL PATTERN ***
    path('patient/<int:patient_id>/certificates/', views.patient_medical_certificates, name='patient_medical_certificates'),
]
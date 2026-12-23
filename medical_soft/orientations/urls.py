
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
    path('letter/<int:pk>/reply/', views.letter_reply, name='letter_reply'),
    path('letter/<int:pk>/expect-reply/', views.letter_toggle_reply, name='letter_toggle_reply'),
    path('replies/', views.waiting_replies, name='waiting_replies'),
    path('colleagues/', views.colleague_list, name='colleague_list'),
    path('colleagues/add/', views.colleague_edit, name='colleague_add'),
    path('colleagues/<int:colleague_id>/', views.colleague_edit, name='colleague_edit'),
    path('patient/<int:patient_id>/letters/', views.patient_orientation_letters, name='patient_orientation_letters'),

    # Medical Certificate URLs
    path('certificate/create/<int:consultation_id>/', views.medical_certificate_create, name='medical_certificate_create'),
    path('certificate/<int:pk>/', views.medical_certificate_detail, name='medical_certificate_detail'),
    path('certificate/<int:pk>/update/', views.medical_certificate_update, name='medical_certificate_update'),
    path('certificate/<int:pk>/cancel/', views.medical_certificate_cancel, name='medical_certificate_cancel'),
    path('certificate/<int:pk>/print/', views.medical_certificate_print, name='medical_certificate_print'),
    path('certificate-templates/', views.certificate_template_list, name='certificate_template_list'),
    path('certificate-templates/add/', views.certificate_template_edit, name='certificate_template_add'),
    path('certificate-templates/<int:template_id>/', views.certificate_template_edit, name='certificate_template_edit'),
    path('patient/<int:patient_id>/certificates/', views.patient_medical_certificates, name='patient_medical_certificates'),
]
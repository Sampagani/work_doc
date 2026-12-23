# appointments/urls.py
from django.urls import path
from . import views

app_name = 'appointments'

urlpatterns = [
    path('', views.appointment_list, name='appointment_list'),
    path('add/', views.appointment_add, name='appointment_add'),
    path('<int:pk>/', views.appointment_detail, name='appointment_detail'),
    path('<int:pk>/edit/', views.appointment_edit, name='appointment_edit'),
    path('<int:pk>/delete/', views.appointment_delete, name='appointment_delete'),
    path('<int:pk>/status/<str:status>/', views.appointment_status_update, name='appointment_status_update'),
    path('<int:pk>/move/', views.appointment_move, name='appointment_move'),
    path('<int:pk>/cancel-next/', views.series_cancel, name='series_cancel'),
    path('<int:pk>/reminder/', views.missed_reminder_add, name='missed_reminder_add'),
    path('free-slots/', views.free_slots, name='free_slots'),
    path('setup/', views.setup, name='setup'),
    path('doctor/<int:user_id>/', views.doctor_schedule, name='doctor_schedule'),
    path('leave/<int:leave_id>/delete/', views.leave_delete, name='leave_delete'),
    path('missed/', views.missed_appointments_list, name='missed_appointments_list'),
    path('search_patients/', views.search_patients, name='search_patients'), # Add this line

]
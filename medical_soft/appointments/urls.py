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
    path('missed/', views.missed_appointments_list, name='missed_appointments_list'),
    path('search_patients/', views.search_patients, name='search_patients'), # Add this line

]
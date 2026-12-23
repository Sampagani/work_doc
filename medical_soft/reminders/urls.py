from django.urls import path

from . import views

app_name = 'reminders'

urlpatterns = [
    path('', views.reminder_list, name='list'),
    path('settings/', views.reminder_settings, name='settings'),
    path('send-all/', views.reminder_send_all, name='send_all'),
    path('<int:pk>/send/', views.reminder_send, name='send'),
    path('<int:pk>/whatsapp/', views.reminder_whatsapp, name='whatsapp'),
    path('<int:pk>/called/', views.reminder_called, name='called'),
]

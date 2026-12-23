from django.urls import path

from . import views

app_name = 'system'

urlpatterns = [
    path('backups/', views.backups, name='backups'),
    path('backups/now/', views.backup_now, name='backup_now'),
    path('backups/key/create/', views.key_create, name='key_create'),
    path('backups/key/show/', views.key_show, name='key_show'),
    path('backups/key/confirm/', views.key_confirm, name='key_confirm'),
    path('backups/<int:backup_id>/test/', views.backup_test, name='backup_test'),
    path('backups/<int:backup_id>/download/', views.backup_download, name='backup_download'),
]

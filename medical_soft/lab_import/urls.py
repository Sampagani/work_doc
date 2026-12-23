from django.urls import path

from . import views

app_name = 'lab_import'

urlpatterns = [
    path('', views.message_list, name='list'),
    path('<int:message_id>/', views.message_detail, name='detail'),
    path('<int:message_id>/reject/', views.message_reject, name='reject'),
    path('<int:message_id>/reopen/', views.message_reopen, name='reopen'),
    path('codes/', views.codes, name='codes'),
    path('codes/<int:code_id>/delete/', views.code_delete, name='code_delete'),
]

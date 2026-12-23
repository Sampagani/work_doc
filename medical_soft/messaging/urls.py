# MEDICAL_SOFT/messaging/urls.py
from django.urls import path
from . import views

app_name = 'messaging'

urlpatterns = [
    path('', views.inbox_view, name='inbox'),
    path('unread/', views.unread_count, name='unread_count'),
    path('conversation/<int:pk>/', views.conversation_detail_view, name='conversation_detail'),
    path('conversation/<int:pk>/new/', views.new_messages, name='new_messages'),
    path('start/', views.start_conversation_view, name='start_conversation'),
    path('ajax/search-users/', views.ajax_search_users_for_messaging, name='ajax_search_users'),
    path('tasks/', views.task_list, name='task_list'),
    path('tasks/<int:task_id>/toggle/', views.task_toggle, name='task_toggle'),
    path('tasks/<int:task_id>/delete/', views.task_delete, name='task_delete'),
]

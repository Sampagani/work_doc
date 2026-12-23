# MEDICAL_SOFT/messaging/urls.py
from django.urls import path
from . import views

app_name = 'messaging'

urlpatterns = [
    path('', views.inbox_view, name='inbox'),
    path('conversation/<int:pk>/', views.conversation_detail_view, name='conversation_detail'),
    path('start/', views.start_conversation_view, name='start_conversation'),
    path('ajax/search-users/', views.ajax_search_users_for_messaging, name='ajax_search_users'),
]
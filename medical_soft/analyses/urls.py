from django.urls import path

from . import views

app_name = 'analyses'

urlpatterns = [
    path('create/<int:consultation_id>/', views.analyses_test_create, name='analyses_test_create'),
    path('<int:pk>/', views.analyses_test_detail, name='analyses_test_detail'),
    path('<int:pk>/print/', views.print_analyses_test, name='print_analyses_test'),
    path('<int:pk>/update_results/', views.analyses_test_update_results, name='analyses_test_update_results'),
    path('<int:pk>/read/', views.analyses_test_read, name='analyses_test_read'),
    path('<int:pk>/delete/', views.analyses_test_delete, name='analyses_test_delete'),
    path('document/<int:document_id>/delete/', views.document_delete, name='document_delete'),
    path('consultation/<int:consultation_id>/', views.patient_analyses_list, name='patient_analyses_list'),
    path('unread/', views.unread_list, name='unread_list'),
]

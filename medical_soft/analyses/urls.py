# analyses/urls.py
from django.urls import path
from . import views

app_name = 'analyses'

urlpatterns = [
    path('create/<int:consultation_id>/', views.analyses_test_create, name='analyses_test_create'),
    path('<int:pk>/', views.analyses_test_detail, name='analyses_test_detail'),
    path('<int:pk>/print/', views.print_analyses_test, name='print_analyses_test'),
    path('<int:pk>/update_results/', views.analyses_test_update_results, name='analyses_test_update_results'),
    # *** ADD DELETE URL ***
    path('<int:pk>/delete/', views.analyses_test_delete, name='analyses_test_delete'),
    path('consultation/<int:consultation_id>/', views.patient_analyses_list, name='patient_analyses_list'),
]
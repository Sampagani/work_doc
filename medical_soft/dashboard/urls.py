# dashboard/urls.py
from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('settings/', views.clinic_settings, name='clinic_settings'),
    path('settings/letterhead/', views.letterhead, name='letterhead'),
    path('medicines/', views.MedicineListView.as_view(), name='medicine_list'),
    path('medicines/create/', views.MedicineCreateView.as_view(), name='medicine_create'),
    path('medicines/update/<int:pk>/', views.MedicineUpdateView.as_view(), name='medicine_update'),
    path('medicines/delete/<int:pk>/', views.MedicineDeleteView.as_view(), name='medicine_delete'),
    path('medicines/withdraw/<int:pk>/', views.medicine_withdraw, name='medicine_withdraw'),
    path('medicines/import/', views.medicine_import, name='medicine_import'),
    path('safety-rules/', views.safety_rules, name='safety_rules'),
    path('medicaltests/install/', views.install_common_tests_view, name='install_common_tests'),
    path('medicaltests/', views.MedicalTestListView.as_view(), name='medicaltest_list'),
    path('medicaltests/create/', views.MedicalTestCreateView.as_view(), name='medicaltest_create'),
    path('medicaltests/update/<int:pk>/', views.MedicalTestUpdateView.as_view(), name='medicaltest_update'),
    path('medicaltests/delete/<int:pk>/', views.MedicalTestDeleteView.as_view(), name='medicaltest_delete'),
    
    # MedicalAct URLs
    path('medicalacts/', views.MedicalActListView.as_view(), name='medicalact_list'),
    path('medicalacts/create/', views.MedicalActCreateView.as_view(), name='medicalact_create'),
    path('medicalacts/update/<int:pk>/', views.MedicalActUpdateView.as_view(), name='medicalact_update'),
    path('medicalacts/delete/<int:pk>/', views.MedicalActDeleteView.as_view(), name='medicalact_delete'),
]
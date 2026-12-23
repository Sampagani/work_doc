# prescriptions/urls.py
from django.urls import path
from . import views

app_name = 'prescriptions'

urlpatterns = [
    path('create/', views.create_prescription, name='create_prescription'),
    path('create/special/', views.special_prescription_form, name='special_prescription_form'),
    path('create/special/submit/', views.create_or_update_special_prescription, name='create_or_update_special_prescription'),
    path('delete-item/<int:item_id>/', views.delete_prescription_item, name='delete_prescription_item'),
    path('special/edit/<int:consultation_id>/', views.special_prescription_form_delete_item, name='special_prescription_form_delete_item'),
    path('<int:pk>/', views.prescription_detail, name='prescription_detail'),
    path('<int:pk>/print/', views.print_prescription_html, name='print_prescription_html'),
    path('api/medicines/search/', views.search_medicines, name='search_medicines'),
    path('list/<int:consultation_id>/', views.prescription_list, name='prescription_list'),
    path('<int:pk>/delete/', views.prescription_delete, name='prescription_delete'),
]


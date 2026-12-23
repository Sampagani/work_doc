from django.urls import path

from . import views

app_name = 'riskcalculation'

urlpatterns = [
    path('score2/<int:consultation_id>/', views.calculate_score2_view, name='calculate_score2'),
    path('score2_op/<int:consultation_id>/', views.calculate_score2_op_view, name='calculate_score2_op'),
    path('score2_diabetes/<int:consultation_id>/', views.calculate_score2_diabetes_view, name='calculate_score2_diabetes'),
    path('cha2ds2_vasc/<int:consultation_id>/', views.cha2ds2_vasc_view, name='cha2ds2_vasc'),
    path('has_bled/<int:consultation_id>/', views.has_bled_view, name='has_bled'),
    path('egfr/<int:consultation_id>/', views.egfr_view, name='egfr'),
    path('delete/<int:assessment_id>/', views.assessment_delete, name='assessment_delete'),
]

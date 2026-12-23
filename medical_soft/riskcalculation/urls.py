# riskcalculation/urls.py
from django.urls import path
from . import views

app_name = 'riskcalculation'

urlpatterns = [
    path('score2/<int:consultation_id>/', views.calculate_score2_view, name='calculate_score2'),
    path('score2_op/<int:consultation_id>/', views.calculate_score2_op_view, name='calculate_score2_op'),
    path('score2_diabetes/<int:consultation_id>/', views.calculate_score2_diabetes_view, name='calculate_score2_diabetes'),
]
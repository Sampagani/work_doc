# accounts/urls.py
from django.urls import path
from . import views
# from django.contrib.auth import views as auth_views # Keep if needed elsewhere

app_name = 'accounts'

urlpatterns = [
    path('signup/', views.signup, name='signup'),
    path('login/', views.custom_login, name='login'),

    # --- NEW User Profile CRUD URLs ---
    path('profiles/', views.UserProfileListView.as_view(), name='profile_list'),
    path('profile/<int:pk>/', views.UserProfileDetailView.as_view(), name='profile_detail'),
    path('profile/<int:pk>/edit/', views.UserProfileUpdateView.as_view(), name='profile_edit'),
    path('profile/<int:pk>/active/', views.profile_set_active, name='profile_set_active'),
    path('password/', views.ChangePasswordView.as_view(), name='password_change'),
    path('keep-alive/', views.keep_alive, name='keep_alive'),
    path('profile/<int:pk>/delete/', views.UserProfileDeleteView.as_view(), name='profile_delete'),
]
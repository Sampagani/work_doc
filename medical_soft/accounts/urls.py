# accounts/urls.py
from django.urls import path
from . import two_factor_views, views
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
    path('two-factor/', two_factor_views.two_factor_setup, name='two_factor_setup'),
    path('two-factor/check/', two_factor_views.two_factor_check, name='two_factor_check'),
    path('two-factor/codes/', two_factor_views.two_factor_codes, name='two_factor_codes'),
    path('two-factor/disable/', two_factor_views.two_factor_disable, name='two_factor_disable'),
    path('profile/<int:pk>/two-factor/reset/', two_factor_views.two_factor_reset, name='two_factor_reset'),
    path('profile/<int:pk>/delete/', views.UserProfileDeleteView.as_view(), name='profile_delete'),
]
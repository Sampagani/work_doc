# config/urls.py
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth.decorators import login_required
from . import views # Import views from config
from progressive_web_app import views as pwa
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    # path('accounts/', include('django.contrib.auth.urls')), # Removed default login URL
    path('', views.home, name='home'), # Add home page
    path('logout/', auth_views.LogoutView.as_view(next_page='accounts:login'), name='logout'),
    path('medical/', include('medical_records.urls', namespace='medical_records')),
    path('appointments/', include('appointments.urls', namespace='appointments')),
    path('prescriptions/', include('prescriptions.urls', namespace='prescriptions')),
    path('analyses/', include('analyses.urls', namespace='analyses')),
    path('dashboard/', include('dashboard.urls')),  # Add this line
    path('billing/', include('billing.urls', namespace='billing')),
    path('orientations/', include('orientations.urls', namespace='orientations')),  # Add this line
    path('riskcalculation/', include('riskcalculation.urls', namespace='riskcalculation')), # NEW
    path('documents/', include('documents.urls', namespace='documents')),
    path('messaging/', include('messaging.urls', namespace='messaging')),
    path('system/', include('system.urls', namespace='system')),
    path('reminders/', include('reminders.urls', namespace='reminders')),
    path('lab/', include('lab_import.urls', namespace='lab_import')),

    # Application installable. Le script doit être à la racine pour couvrir toutes les pages.
    path('manifest.webmanifest', pwa.manifest, name='manifest'),
    path('sw.js', pwa.service_worker, name='service_worker'),
    path('offline/', pwa.offline, name='offline'),

    # Fichiers des patients : jamais servis sans connexion (ne pas exposer /media/ via le serveur web).
    re_path(r'^media/(?P<path>.*)$', login_required(views.patient_file), {'document_root': settings.MEDIA_ROOT}, name='media'),

]


if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
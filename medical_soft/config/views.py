# config/views.py
import posixpath

from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.views.static import serve

from accounts.permissions import is_admin, is_care_staff
from dashboard.home import home_context
from django.contrib.auth.decorators import login_required

def home(request):
    """
    Renders the home page.
    """
    if request.user.is_authenticated:
        return render(request, 'home.html', home_context(request.user))
    else:
        return render(request, 'home.html', {'show_auth_links': True})


# Photos des comptes et des patients, affichées aussi sur les factures, et logo du cabinet.
PHOTO_FOLDERS = ('patient_images/', 'profile_images/', 'cabinet/')
SAFE_TYPES = {'application/pdf', 'image/jpeg', 'image/png', 'image/gif', 'image/webp'}


def patient_file(request, path, document_root):
    """Sert un fichier envoyé, après contrôle du rôle."""
    path = posixpath.normpath(path)
    if not (path.startswith(PHOTO_FOLDERS) or is_care_staff(request.user) or is_admin(request.user)):
        raise PermissionDenied
    response = serve(request, path, document_root=document_root)
    if response.headers.get('Content-Type') not in SAFE_TYPES:
        # Un ancien fichier d'un autre type est téléchargé, jamais exécuté dans l'application.
        response.headers['Content-Disposition'] = 'attachment'
    return response

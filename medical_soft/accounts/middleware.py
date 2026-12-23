"""Contrôle d'accès global (tout est refusé par défaut) et journal d'accès aux dossiers."""
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .audit import describe_request, write_entry
from .permissions import can_open

# « verify » décide elle-même : elle n'est publique que si l'application est en ligne.
PUBLIC_VIEWS = {'home', 'logout', 'accounts:login', 'documents:verify', 'documents:verify_form'}


class AccessLogMiddleware:
    """Note qui a ouvert, modifié ou imprimé quel dossier.

    Placé avant le contrôle d'accès, il note aussi les accès refusés.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        write_entry(request, response)
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        # Avant la vue : après une suppression, le patient ne serait plus retrouvable.
        if request.user.is_authenticated:
            request.audit = describe_request(request, view_kwargs)
        return None


class StaffAccessMiddleware:
    """Ouvre chaque page aux seuls rôles autorisés (voir accounts/permissions.py).

    Une nouvelle vue est donc protégée même si l'on oublie @login_required.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = request.resolver_match
        if match.view_name in PUBLIC_VIEWS or match.app_name == 'admin':
            return None  # l'admin Django applique son propre contrôle
        if request.path_info.startswith(settings.STATIC_URL):
            return None
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not can_open(request.user, match.view_name, match.app_name):
            raise PermissionDenied
        return None

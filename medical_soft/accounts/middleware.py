"""Contrôle d'accès global (tout est refusé par défaut) et journal d'accès aux dossiers."""
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from .audit import describe_request, write_entry
from .permissions import can_open
from .two_factor import active_device, is_required, is_verified

# « verify » décide elle-même : elle n'est publique que si l'application est en ligne.
PUBLIC_VIEWS = {'home', 'logout', 'accounts:login', 'documents:verify', 'documents:verify_form',
                'manifest', 'service_worker', 'offline'}
# Pages sans donnée du cabinet, ouvertes avant la deuxième étape de la connexion.
BEFORE_TWO_FACTOR = {'logout', 'accounts:login', 'manifest', 'service_worker', 'offline'}


class TwoFactorMiddleware:
    """Après le mot de passe, demande le code du téléphone. Vaut aussi pour /admin/."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        name = request.resolver_match.view_name
        if (not request.user.is_authenticated or name in BEFORE_TWO_FACTOR
                or request.path_info.startswith(settings.STATIC_URL)):
            return None
        device = active_device(request.user)
        if device:
            if is_verified(request, device) or name == 'accounts:two_factor_check':
                return None
            return redirect_to_login(self._next(request), reverse('accounts:two_factor_check'))
        if is_required(request.user) and name != 'accounts:two_factor_setup':
            return redirect('accounts:two_factor_setup')
        return None

    @staticmethod
    def _next(request):
        return request.get_full_path() if request.method == 'GET' else '/'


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

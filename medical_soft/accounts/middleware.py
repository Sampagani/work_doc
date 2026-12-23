"""Contrôle d'accès global : tout est refusé par défaut."""
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

PUBLIC_VIEWS = {'home', 'logout', 'accounts:login'}
STAFF_USER_TYPES = {'doctor', 'secretary'}


def is_clinic_staff(user):
    return user.is_authenticated and (
        user.user_type in STAFF_USER_TYPES or user.is_staff or user.is_superuser
    )


class StaffAccessMiddleware:
    """Réserve chaque page aux médecins, secrétaires et administrateurs.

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
        if not is_clinic_staff(request.user):
            raise PermissionDenied
        return None

"""Blocage temporaire de la connexion après plusieurs échecs."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver
from django.utils import timezone


def _identity(request, username):
    address = request.META.get('REMOTE_ADDR', '') if request is not None else ''
    return (username or '').strip().lower()[:150], address


def recent_failures(username, address=None):
    from .models import LoginFailure
    since = timezone.now() - timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
    failures = LoginFailure.objects.filter(username=username, failed_at__gt=since)
    return failures if address is None else failures.filter(ip_address=address)


def is_locked(request, username):
    """Bloque le poste qui échoue ; et le compte entier si les essais viennent de partout."""
    username, address = _identity(request, username)
    limit = settings.LOGIN_MAX_FAILURES
    return (recent_failures(username, address).count() >= limit
            or recent_failures(username).count() >= limit * 4)


class LockoutBackend(ModelBackend):
    """Connexion Django habituelle, refusée tant que le blocage dure (page de connexion et /admin)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and is_locked(request, username):
            raise PermissionDenied  # Django n'essaie alors aucun autre mode de connexion.
        return super().authenticate(request, username=username, password=password, **kwargs)


@receiver(user_login_failed)
def remember_failure(sender, credentials, request=None, **kwargs):
    from .models import LoginFailure
    username, address = _identity(request, credentials.get('username'))
    if not username or is_locked(request, username):
        return  # Un essai pendant le blocage ne le prolonge pas.
    LoginFailure.objects.filter(failed_at__lt=timezone.now() - timedelta(days=1)).delete()
    LoginFailure.objects.create(username=username, ip_address=address)


@receiver(user_logged_in)
def forget_failures(sender, request, user, **kwargs):
    from .models import LoginFailure
    username, address = _identity(request, user.get_username())
    recent_failures(username, address).delete()

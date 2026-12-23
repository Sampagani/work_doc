from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import two_factor
from .audit import note_export
from .lockout import is_locked
from .models import LoginFailure, TwoFactor, UserProfile
from .permissions import is_admin


def _attempts(request):
    """Compteur d'échecs séparé : se reconnecter avec le mot de passe ne le remet pas à zéro."""
    return f'2fa {request.user.pk}'


def _refuse(request):
    LoginFailure.objects.create(username=_attempts(request), ip_address=request.META.get('REMOTE_ADDR', ''))


@never_cache
def two_factor_check(request):
    """Deuxième étape de la connexion."""
    device = two_factor.active_device(request.user)
    next_url = request.POST.get('next') or request.GET.get('next', '')
    if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
        next_url = '/'
    if device is None or two_factor.is_verified(request, device):
        return redirect(next_url)
    error = ''
    if request.method == 'POST':
        if is_locked(request, _attempts(request)):
            error = "Trop de codes faux. Attendez quelques minutes avant de recommencer."
        elif two_factor.check(device, request.POST.get('code')):
            LoginFailure.objects.filter(username=_attempts(request)).delete()
            two_factor.mark_verified(request, device)
            response = redirect(next_url)
            if 'remember' in request.POST:
                two_factor.remember_computer(response, device)
            left = len(TwoFactor.objects.get(pk=device.pk).recovery_codes)
            if left < 3:
                messages.warning(request, f"Il vous reste {left} code(s) de secours. Créez-en d'autres dans votre profil.")
            return response
        else:
            _refuse(request)
            error = "Code incorrect ou déjà utilisé."
    return render(request, 'accounts/two_factor_check.html', {'next': next_url, 'error': error})


@never_cache
def two_factor_setup(request):
    """Associe un téléphone au compte. La clé n'est active qu'après un premier code juste."""
    if two_factor.active_device(request.user):
        return render(request, 'accounts/two_factor_manage.html', {
            'device': two_factor.active_device(request.user), 'required': two_factor.is_required(request.user)})
    device, _ = TwoFactor.objects.get_or_create(user=request.user, defaults={'secret': two_factor.new_secret()})
    error = ''
    if request.method == 'POST':
        step = two_factor.matching_step(device.secret, request.POST.get('code'))
        if step:
            codes = two_factor.new_recovery_codes()
            device.recovery_codes = [two_factor.recovery_hash(code) for code in codes]
            device.confirmed_at, device.last_step = timezone.now(), step
            device.save()
            two_factor.mark_verified(request, device)
            return render(request, 'accounts/two_factor_codes.html', {'codes': codes})
        error = "Code incorrect. Vérifiez aussi que l'heure du téléphone et celle du serveur sont justes."
    return render(request, 'accounts/two_factor_setup.html', {
        'qr': mark_safe(two_factor.qr_svg(two_factor.setup_uri(request.user, device.secret))),
        'secret': ' '.join(device.secret[i:i + 4] for i in range(0, 32, 4)), 'error': error,
        'required': two_factor.is_required(request.user)})


@never_cache
@require_POST
def two_factor_codes(request):
    """Nouveaux codes de secours : les anciens ne servent plus."""
    device = two_factor.active_device(request.user)
    if device is None or not request.user.check_password(request.POST.get('password', '')):
        messages.error(request, "Mot de passe incorrect.")
        return redirect('accounts:two_factor_setup')
    codes = two_factor.new_recovery_codes()
    device.recovery_codes = [two_factor.recovery_hash(code) for code in codes]
    device.save()
    return render(request, 'accounts/two_factor_codes.html', {'codes': codes})


@require_POST
def two_factor_disable(request):
    if not request.user.check_password(request.POST.get('password', '')):
        messages.error(request, "Mot de passe incorrect.")
    elif two_factor.is_required(request.user):
        messages.error(request, "La double authentification est obligatoire pour votre compte.")
    else:
        TwoFactor.objects.filter(user=request.user).delete()
        messages.success(request, "Double authentification désactivée.")
    return redirect('accounts:two_factor_setup')


@require_POST
def two_factor_reset(request, pk):
    """Téléphone perdu : un administrateur la retire, et la personne en associe un nouveau."""
    if not is_admin(request.user) or pk == request.user.pk:
        raise PermissionDenied
    profile = get_object_or_404(UserProfile, pk=pk)
    if profile.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    TwoFactor.objects.filter(user=profile).delete()
    note_export(request, f'double authentification réinitialisée ({profile.username})')
    messages.success(request, f"{profile.username} peut associer un nouveau téléphone.")
    return redirect('accounts:profile_detail', pk=pk)

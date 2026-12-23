"""Double authentification : code à 6 chiffres d'une application du téléphone (TOTP, RFC 6238)."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from django.conf import settings
from django.core import signing

from .permissions import PRESCRIBERS, is_admin

STEP = 30
SESSION_KEY = 'two_factor'
COOKIE = 'poste_connu'
COOKIE_DAYS = 30
RECOVERY_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret, step):
    digest = hmac.new(base64.b32decode(secret), struct.pack('>Q', step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7fffffff) % 1000000:06d}"


def matching_step(secret, code, after=0, now=None):
    """Numéro de la période du code, ou None. Une minute d'écart d'horloge est acceptée, un code déjà servi non."""
    code = ''.join(char for char in code or '' if char.isascii() and char.isdigit())
    current = int((time.time() if now is None else now) // STEP)
    for step in (current, current - 1, current + 1):
        if len(code) == 6 and step > after and hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def new_recovery_codes():
    return [''.join(secrets.choice(RECOVERY_ALPHABET) for _ in range(12)) for _ in range(8)]


def recovery_hash(code):
    code = ''.join(char for char in (code or '').upper() if char.isalnum())
    return hashlib.sha256(code.encode()).hexdigest()


def setup_uri(user, secret):
    issuer = quote(settings.PWA_APP_NAME)
    return f"otpauth://totp/{issuer}:{quote(user.get_username())}?secret={secret}&issuer={issuer}"


def qr_svg(text):
    """QR code dessiné ici : la clé ne part vers aucun service extérieur."""
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    code = QRCode(None, QRErrorCorrectLevel.M)
    code.addData(text)
    code.make()
    size = code.getModuleCount()
    path = ''.join(f'M{x + 4} {y + 4}h1v1h-1z' for y in range(size) for x in range(size) if code.isDark(y, x))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size + 8} {size + 8}" width="220" height="220" '
            f'role="img" aria-label="QR code à scanner"><rect width="100%" height="100%" fill="#fff"/>'
            f'<path d="{path}" shape-rendering="crispEdges"/></svg>')


# --- État d'un compte ---

def active_device(user):
    from .models import TwoFactor
    return TwoFactor.objects.filter(user=user, confirmed_at__isnull=False).first()


def is_concerned(user):
    return user.user_type in PRESCRIBERS or is_admin(user)


def is_required(user):
    from dashboard.models import ClinicSettings
    return is_concerned(user) and ClinicSettings.load().require_two_factor


def _fingerprint(device):
    """Change avec la clé : réinitialiser la double authentification oublie aussi les postes connus."""
    return f"{device.user_id}:{hashlib.sha256(device.secret.encode()).hexdigest()[:20]}"


def is_verified(request, device):
    if request.session.get(SESSION_KEY) == _fingerprint(device):
        return True
    try:
        known = signing.loads(request.COOKIES.get(COOKIE, ''), salt=COOKIE, max_age=COOKIE_DAYS * 86400)
    except signing.BadSignature:
        return False
    return known == _fingerprint(device)


def mark_verified(request, device):
    request.session[SESSION_KEY] = _fingerprint(device)


def remember_computer(response, device):
    response.set_cookie(
        COOKIE, signing.dumps(_fingerprint(device), salt=COOKIE), max_age=COOKIE_DAYS * 86400,
        httponly=True, secure=settings.SESSION_COOKIE_SECURE, samesite='Lax')


def check(device, code):
    """Code du téléphone ou code de secours. Chacun ne sert qu'une fois, même envoyé deux fois en même temps."""
    from django.db import transaction
    from .models import TwoFactor
    with transaction.atomic():
        device = TwoFactor.objects.select_for_update().get(pk=device.pk)
        step = matching_step(device.secret, code, device.last_step)
        if step:
            device.last_step = step
        elif recovery_hash(code) in device.recovery_codes:
            device.recovery_codes = [item for item in device.recovery_codes if item != recovery_hash(code)]
        else:
            return False
        device.save()
        return True

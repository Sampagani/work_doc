from django.utils.functional import SimpleLazyObject

from .models import ClinicSettings


def clinic(request):
    """Réglages du cabinet, lus seulement par les pages qui les utilisent."""
    return {'clinic': SimpleLazyObject(ClinicSettings.load)}

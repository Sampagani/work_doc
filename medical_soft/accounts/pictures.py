"""Contrôle des images du cachet et de la signature."""
import os

from django.core.exceptions import ValidationError

MAX_PICTURE_MB = 3


def validate_picture(file):
    if getattr(file, '_committed', False):
        return  # déjà enregistrée
    if os.path.splitext(file.name)[1].lower() not in ('.png', '.jpg', '.jpeg'):
        raise ValidationError("Choisissez une image PNG ou JPEG.")
    if file.size > MAX_PICTURE_MB * 1024 * 1024:
        raise ValidationError(f"Image trop lourde : {MAX_PICTURE_MB} Mo au maximum.")

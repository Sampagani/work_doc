"""Contrôle des fichiers médicaux envoyés : PDF, JPEG ou PNG, et taille limitée."""
import os

from django.conf import settings
from django.core.exceptions import ValidationError

# Le début du fichier prouve son vrai type : l'extension seule peut mentir.
SIGNATURES = {
    '.pdf': b'%PDF-',
    '.jpg': b'\xff\xd8\xff',
    '.jpeg': b'\xff\xd8\xff',
    '.png': b'\x89PNG\r\n\x1a\n',
}


def validate_medical_file(file):
    name = os.path.basename(file.name)
    if getattr(file, '_committed', False):
        return  # Fichier déjà enregistré, pas un nouvel envoi.
    signature = SIGNATURES.get(os.path.splitext(name)[1].lower())
    if signature is None:
        raise ValidationError(f"« {name} » refusé : seuls les fichiers PDF, JPEG et PNG sont acceptés.")
    if file.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"« {name} » refusé : le fichier dépasse {settings.MAX_UPLOAD_MB} Mo.")
    file.seek(0)
    start = file.read(1024)
    file.seek(0)
    # Certains appareils écrivent quelques octets avant l'en-tête d'un PDF.
    valid = signature in start if signature == b'%PDF-' else start.startswith(signature)
    if not valid:
        raise ValidationError(f"« {name} » refusé : son contenu n'est pas un vrai fichier PDF, JPEG ou PNG.")

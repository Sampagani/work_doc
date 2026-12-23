"""Recherche de patients, la même sur toutes les pages."""
import re
from datetime import datetime

from django.db.models import Q

from .allergies import normalize
from .models import Patient


def _as_date(word):
    for pattern in ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(word, pattern).date()
        except ValueError:
            pass
    return None


def patient_search(text):
    """Nom, prénom, téléphone, date de naissance ou n° de dossier. Chaque mot doit correspondre."""
    text = re.sub(r'(?:n\s*°|#)\s*(\d+)', r'#\1', text or '', flags=re.I)
    matches = Q()
    for word in text.split():
        born = _as_date(word)
        if born:
            matches &= Q(date_of_birth=born)
        elif re.fullmatch(r'#\d{1,18}', word):
            matches &= Q(pk=int(word[1:]))
        else:
            found = (Q(first_name__icontains=word) | Q(last_name__icontains=word)
                     | Q(phone_number__icontains=word))
            if re.fullmatch(r'[0-9]{1,18}', word):
                found |= Q(pk=int(word))
            matches &= found
    return matches


def same_person(first_name, last_name, date_of_birth):
    """Patients déjà enregistrés sous ce nom et cette date de naissance, archivés compris.

    Accents, majuscules et ordre du nom et du prénom ne comptent pas.
    """
    wanted = sorted([normalize(first_name) or first_name, normalize(last_name) or last_name])
    return [
        patient for patient in Patient.objects.filter(date_of_birth=date_of_birth).order_by('pk')
        if sorted([normalize(patient.first_name) or patient.first_name,
                   normalize(patient.last_name) or patient.last_name]) == wanted
    ]

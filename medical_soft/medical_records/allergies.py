"""Rapproche les allergies d'un patient des médicaments prescrits.

La comparaison porte sur les mots (Nom, DCI et classes du médicament). Elle ne connaît ni les
allergies croisées ni les fautes de frappe : une absence d'alerte n'est pas une garantie.
"""
import re
import unicodedata

# « Aucune » écrit dans l'ancien champ libre.
NO_ALLERGY_TEXTS = {'aucun', 'aucune', 'aucune allergie', 'aucune allergie connue', 'non', 'neant',
                    'ras', 'pas d allergie', 'pas d allergies', 'rien', 'no', 'none', 'nkda', 'n a'}

# Mots trop courants pour désigner une substance.
IGNORED_WORDS = {
    'acide', 'allergie', 'allergies', 'allergique', 'aucun', 'aucune', 'autre', 'autres', 'base',
    'bromhydrate', 'calcium', 'chlorhydrate', 'chlorure', 'classe', 'connue', 'comprime', 'comprimes',
    'dans', 'depuis', 'famille', 'forme', 'gelule', 'grave', 'injectable', 'magnesium', 'medicament',
    'medicaments', 'patient', 'poudre', 'potassium', 'produit', 'produits', 'reaction', 'sels', 'severe',
    'sirop', 'sodium', 'solution', 'sous', 'suite', 'sulfate', 'tous', 'toute', 'toutes', 'type', 'avec',
}


def normalize(text):
    """« Pénicilline G » → « penicilline g »"""
    text = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z0-9]+', text))


def _words(text):
    words = set()
    for word in normalize(text).split():
        if len(word) >= 3 and not word.isdigit() and word not in IGNORED_WORDS:
            words.add(word[:-1] if len(word) > 4 and word.endswith('s') else word)
    return words


def free_text_allergies(patient):
    """Allergies de l'ancien champ libre, sauf si le texte dit qu'il n'y en a pas."""
    history = getattr(patient, 'medical_history', None)
    text = ((history and history.allergies) or '').strip()
    return '' if normalize(text) in NO_ALLERGY_TEXTS else text


def known_allergies(patient):
    """Libellés de toutes les allergies : liste structurée et ancien champ libre."""
    labels = [allergy.substance for allergy in patient.allergy_list.all()]
    labels += [part.strip() for part in re.split(r'[,;/\n+]| et ', free_text_allergies(patient)) if part.strip()]
    return labels


def _matches(word, text):
    if len(word) >= 5:
        return word in text  # retrouve « penicilline » dans « benzylpenicilline »
    return any(part.startswith(word) if len(word) == 4 else part == word for part in text.split())


def find_conflicts(patient, medicines):
    """[(médicament, allergie), …] pour les médicaments qui évoquent une allergie connue."""
    allergies = [(label, _words(label)) for label in known_allergies(patient)]
    conflicts = []
    for medicine in medicines:
        text = ' '.join(normalize(value) for value in (
            medicine.Nom, medicine.Dci, medicine.Classe_therapeutique, medicine.Classe_pharmacologique))
        for label, words in allergies:
            if any(_matches(word, text) for word in words):
                conflicts.append((medicine, label))
    return conflicts

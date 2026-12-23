"""Textes des certificats : mots remplacés ({patient}, {jours}…) et modèles d'origine."""
import re

# mot : (libellé, champ du certificat à remplir, obligatoire)
PLACEHOLDERS = {
    'patient': ('nom et prénom', None, False),
    'age': ("âge à la date du certificat", None, False),
    'naissance': ('date de naissance', None, False),
    'medecin': ('nom du médecin', None, False),
    'date': ('date du certificat', None, False),
    'diagnostic': ('diagnostic', 'diagnosis', False),
    'notes': ('notes', 'notes', False),
    'debut': ('date de début ou de reprise', 'sick_leave_start_date', True),
    'fin': ('date de fin', 'sick_leave_end_date', True),
    'jours': ('nombre de jours, calculé', 'sick_leave_end_date', True),
    'motif': ("motif de l'arrêt", 'sick_leave_reason', False),
    'maladie': ('maladie chronique', 'chronic_illness_pathology', True),
    'traitements': ('traitements', 'chronic_illness_treatments', False),
}
WORD = re.compile(r'{\s*([^{}\s]*)\s*}')

SWORN = "Je soussigné(e), Dr {medecin}, "
# type : (nom, titre imprimé, texte, centré)
DEFAULTS = {
    'general': (
        'Certificat médical général', 'CERTIFICAT MÉDICAL',
        SWORN + "certifie avoir examiné ce jour {patient}, {age}.\n"
        "Diagnostic : {diagnostic}\n{notes}\n"
        "Ce certificat est délivré à la demande de l'intéressé(e) pour servir et valoir ce que de droit.", False),
    'sick_leave': (
        'Arrêt de travail', 'CERTIFICAT MÉDICAL',
        SWORN + "certifie que l'état du (de la) susnommé(e) nécessite un arrêt de travail de {jours} jour(s) "
        "à partir du {debut}.\nDont certificat.", True),
    'chronic_illness': (
        'Maladie chronique', 'CERTIFICAT MÉDICAL',
        SWORN + "certifie que le (la) susnommé(e) présente une (des) maladie(s) chronique(s) à type de :\n"
        "{maladie}\nTraitement en cours : {traitements}\nDont certificat.", True),
    'good_heart': (
        'Bonne santé cardiaque', 'CERTIFICAT MÉDICAL',
        SWORN + "certifie que le (la) susnommé(e) ne présente aucune pathologie cardiaque décelable.\n"
        "Dont certificat.", True),
    'no_contraindication': (
        'Absence de contre-indication', 'CERTIFICAT MÉDICAL',
        SWORN + "certifie que le (la) susnommé(e) ne présente aucune contre-indication à l'acte chirurgical "
        "sous anesthésie locale ou générale.\nDont certificat.", True),
    'return_work': (
        'Reprise du travail', 'CERTIFICAT DE REPRISE DE TRAVAIL',
        SWORN + "certifie que l'état de santé du (de la) susnommé(e) lui permet de reprendre le travail "
        "à partir du {debut}.\nDont certificat.", True),
}


def words_of(text):
    return list(dict.fromkeys(WORD.findall(text or '')))


def fields_of(text):
    """Champs à remplir pour ce texte. Une durée demande les deux dates, et garde le motif pour le dossier."""
    fields = [PLACEHOLDERS[word][1] for word in words_of(text) if word in PLACEHOLDERS and PLACEHOLDERS[word][1]]
    if 'sick_leave_end_date' in fields:
        fields = ['sick_leave_start_date', *fields, 'sick_leave_reason']
    return list(dict.fromkeys(fields))


def required_fields(text):
    fields = {PLACEHOLDERS[word][1] for word in words_of(text) if word in PLACEHOLDERS and PLACEHOLDERS[word][2]}
    return fields | ({'sick_leave_start_date'} if 'sick_leave_end_date' in fields else set())


def values_of(certificate, day):
    from documents.engine import age_text, doctor_name  # le moteur lit aussi ce module
    patient = certificate.patient

    def french(value):
        return f"{value:%d/%m/%Y}" if value else ''

    return {
        'patient': f"{patient.last_name.upper()} {patient.first_name}",
        'age': age_text(patient, day),
        'naissance': french(patient.date_of_birth),
        'medecin': doctor_name(certificate.doctor),
        'date': french(day),
        'diagnostic': certificate.diagnosis,
        'notes': certificate.notes,
        'debut': french(certificate.sick_leave_start_date),
        'fin': french(certificate.sick_leave_end_date),
        'jours': certificate.number_of_day,
        'motif': certificate.sick_leave_reason,
        'maladie': certificate.chronic_illness_pathology,
        'traitements': certificate.chronic_illness_treatments,
    }


def fill(text, values):
    """Remplace les mots. Une ligne dont un mot n'a pas de valeur n'est pas écrite."""
    lines = []
    for line in (text or '').replace('\r\n', '\n').split('\n'):
        if all(str(values.get(word) or '').strip() for word in words_of(line)):
            # Une seule passe : un mot entre accolades tapé dans les notes reste tel quel.
            lines.append(WORD.sub(lambda match: str(values[match.group(1)]).strip(), line))
    return '\n'.join(lines).strip()

"""Contenu de chaque document imprimé. L'aperçu à l'écran et le PDF partent de la même description."""
import base64
from dataclasses import dataclass, field
from datetime import date
from io import BytesIO

from django.apps import apps
from django.urls import reverse
from django.utils import timezone

from accounts.permissions import can_prescribe
from analyses.models import AnalysesTest, MedicalTestResult
from analyses.services import kidney_function, result_day
from medical_records.allergies import free_text_allergies
from medical_records.models import ECG, Consultation, Patient
from prescriptions.services import current_treatment

MODELS = {
    'prescription': 'prescriptions.Prescription',
    'analysis': 'analyses.AnalysesTest',
    'letter': 'orientations.OrientationLetter',
    'certificate': 'orientations.MedicalCertificate',
    'summary': 'medical_records.Patient',
    'consent': 'documents.Consent',
}
SUMMARY_SECTIONS = [
    ('allergies', 'Allergies'), ('problems', 'Maladies suivies'), ('history', 'Antécédents'),
    ('treatment', 'Traitement en cours'), ('vitals', 'Dernières constantes'), ('analyses', 'Derniers résultats'),
    ('ecg', 'Dernier ECG'), ('visits', 'Dernières consultations'), ('vaccines', 'Vaccins'),
]


class NotPrintable(Exception):
    """Document qui ne doit pas sortir : le message est montré à l'utilisateur."""


@dataclass
class Block:
    kind: str  # text, heading, item, table, picture
    text: str = ''
    label: str = ''
    align: str = 'left'
    bold: bool = False
    cells: list = field(default_factory=list)
    file: object = None


@dataclass
class Document:
    kind: str
    record: object
    patient: Patient
    title: str
    day: date
    blocks: list
    doctor: object = None
    subtitle: str = ''
    signature_label: str = 'Cachet et signature'
    patient_signature: bool = False
    can_hide_name: bool = False
    back_url: str = ''

    @property
    def record_id(self):
        return self.record.pk

    @property
    def patient_name(self):
        return f"{self.patient.last_name.upper()} {self.patient.first_name}"

    @property
    def age(self):
        return age_text(self.patient, self.day)

    @property
    def doctor_name(self):
        return f"Dr {doctor_name(self.doctor)}" if self.doctor else ''

    @property
    def profile(self):
        return getattr(self.doctor, 'doctor_profile', None) if self.doctor else None

    def signature_files(self, user):
        """[cachet, signature] si cet utilisateur a le droit de les imprimer, sinon []."""
        profile = self.profile
        if not profile or not (user.pk == self.doctor.pk or profile.staff_may_sign):
            return []
        return [image for image in (profile.stamp_image, profile.signature_image) if image]

    def signature_pictures(self, user):
        """Images intégrées à la page : leur adresse reste réservée au médecin."""
        pictures = []
        for image in self.signature_files(user):
            content = small_picture(image)
            if content:
                pictures.append('data:image/png;base64,' + base64.b64encode(content.getvalue()).decode())
        return pictures


def doctor_name(user):
    return user.get_full_name() or user.username


def age_text(patient, day):
    """« 45 ans », ou en mois avant 2 ans."""
    born = patient.date_of_birth
    if not born:
        return ''
    months = (day.year - born.year) * 12 + day.month - born.month - (day.day < born.day)
    if months < 0:
        return ''
    return f"{months // 12} ans" if months >= 24 else f"{months} mois"


def small_picture(file, size=900):
    """Image allégée et redressée, en PNG. None si le fichier manque ou n'est pas lisible."""
    from PIL import Image, ImageOps
    try:
        with file.open('rb') as source:
            picture = ImageOps.exif_transpose(Image.open(source))
            picture = picture.convert('RGBA' if 'A' in picture.getbands() or 'transparency' in picture.info else 'RGB')
            picture.thumbnail((size, size))
            content = BytesIO()
            picture.save(content, 'PNG')
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    content.seek(0)
    return content


def _signatory(record):
    """Le médecin qui signe : l'auteur, ou celui de la consultation si un secrétariat a préparé le document."""
    return record.doctor if can_prescribe(record.doctor) else record.consultation.doctor


def _text(label, value, **options):
    value = str(value or '').replace('\r\n', '\n').strip()
    return [Block('text', value, label, **options)] if value else []


def _local_day(moment):
    return timezone.localtime(moment).date()


# --- Morceaux repris du dossier ---

def treatment_lines(patient):
    lines = []
    for entry in current_treatment(patient):
        line = entry['line']
        lines.append(' '.join(filter(None, (
            f"{line.medicine.Nom} :", line.posology, f"({line.instructions})" if line.instructions else ''))))
    return lines


def latest_results(patient, limit=30):
    """Dernier résultat de chaque analyse depuis un an : [[analyse, résultat, normale, date], …]"""
    results = MedicalTestResult.objects.filter(analyses_test__patient=patient).exclude(
        test_result__isnull=True).exclude(test_result='').select_related('medical_test', 'analyses_test')
    rows, seen, oldest = [], set(), timezone.localdate().replace(day=1).toordinal() - 365
    for result in sorted(results, key=lambda r: (result_day(r), r.pk), reverse=True):
        if result.medical_test_id in seen or result_day(result).toordinal() < oldest:
            continue
        seen.add(result.medical_test_id)
        flag = '' if result.flag in ('', 'normal') else f" ({result.get_flag_display().lower()})"
        rows.append([result.medical_test.name_fr or result.medical_test.name_en or '-', f"{result.display}{flag}",
                     result.normal_text or '-', f"{result_day(result):%d/%m/%Y}"])
    return rows[:limit]


def latest_ecg(patient):
    return ECG.objects.filter(consultation__patient=patient).order_by('-created_at', '-pk').first()


def ecg_text(ecg):
    return '. '.join(filter(None, (ecg.summary, ecg.notes))) or 'sans interprétation enregistrée'


def attachments_for(letter):
    """Copie les éléments cochés dans la lettre."""
    attached = {}
    if letter.with_treatment:
        attached['treatment'] = treatment_lines(letter.patient)
    if letter.with_analyses:
        attached['analyses'] = latest_results(letter.patient)
    if letter.with_ecg:
        ecg = latest_ecg(letter.patient)
        if ecg:
            attached['ecg'] = {'id': ecg.pk, 'day': f"{_local_day(ecg.created_at):%d/%m/%Y}", 'text': ecg_text(ecg)}
    return attached


# --- Un constructeur par type de document ---

def build_prescription(record, sections):
    if record.cancelled_at:
        raise NotPrintable("Cette ordonnance est annulée : elle ne peut plus être imprimée.")
    blocks = []
    for number, line in enumerate(record.items.select_related('medicine').order_by('pk'), start=1):
        duration = line.duration if line.intakes or line.frequency != '---' else ''
        blocks.append(Block('item', f"{number}/ {line.medicine.Nom}", cells=[
            line.posology, line.instructions, f"Qps : {duration}" if duration else '']))
    if not blocks:
        raise NotPrintable("Cette ordonnance est vide : ajoutez un médicament avant de l'imprimer.")
    return Document('prescription', record, record.patient, 'ORDONNANCE', _local_day(record.created_at), blocks,
                    doctor=record.doctor, can_hide_name=True,
                    back_url=reverse('prescriptions:prescription_detail', args=[record.pk]))


def build_analysis(record, sections):
    title = record.get_kind_display().upper() + (' - URGENT' if record.urgent else '')
    blocks = [Block('text', f"{number}/ {result.medical_test.name_fr or result.medical_test.name_en or '-'}", bold=True)
              for number, result in enumerate(record.test_results.select_related('medical_test'), start=1)]
    blocks += _text('Renseignements cliniques', record.clinical_info) + _text('Précisions', record.notes)
    blocks.append(Block('text', f"Demande n° A{record.pk}, à rappeler avec les résultats."))
    return Document('analysis', record, record.patient, title, _local_day(record.created_at), blocks,
                    doctor=_signatory(record), back_url=reverse('analyses:analyses_test_detail', args=[record.pk]))


def build_letter(record, sections):
    age = f"{record.patient_age} ans" if record.patient_age is not None else age_text(record.patient, record.referral_date)
    name = f"{record.patient.last_name.upper()} {record.patient.first_name}"
    blocks = _text('À', record.recipient)
    blocks += [Block('text', 'Cher confrère, chère consœur,'),
               Block('text', f"Je vous adresse {name}, {age}, pour : {record.object_of_orientation}")]
    blocks += _text('Motif', record.motif) + _text('Antécédents', record.atcds)
    attached = record.attached or {}
    if 'treatment' in attached:
        blocks += _text('Traitement en cours', '\n'.join(attached['treatment']) or 'aucun traitement enregistré')
    if attached.get('analyses'):
        blocks += [Block('heading', "Derniers résultats d'analyses"),
                   Block('table', cells=[['Analyse', 'Résultat', 'Normale', 'Date'], *attached['analyses']])]
    pictures = []
    if 'ecg' in attached:
        ecg = ECG.objects.filter(pk=attached['ecg']['id'], consultation__patient=record.patient).first()
        note = ''
        if ecg and ecg.ecg_pdf:
            if ecg.ecg_pdf.name.lower().endswith('.pdf'):
                note = " (tracé PDF à joindre à part)"
            else:
                pictures = [Block('picture', f"ECG du {attached['ecg']['day']}, {name}", file=ecg.ecg_pdf)]
                note = " (tracé joint)"
        blocks += _text(f"ECG du {attached['ecg']['day']}{note}", attached['ecg']['text'])
    blocks.append(Block('text', "Je vous remercie de bien vouloir le (la) prendre en charge et de m'informer "
                                "des résultats de votre évaluation."))
    return Document('letter', record, record.patient, "LETTRE D'ORIENTATION", record.referral_date, blocks + pictures,
                    doctor=_signatory(record), back_url=reverse('orientations:orientation_letter_detail', args=[record.pk]))


def build_certificate(record, sections):
    if record.cancelled_at:
        raise NotPrintable("Ce certificat est annulé : il ne peut plus être imprimé.")
    title, text, centered = record.printed
    blocks = [Block('text', line, align='center' if centered else 'left', bold=centered)
              for line in text.split('\n') if line.strip()]
    return Document('certificate', record, record.patient, title, record.certificate_date, blocks,
                    doctor=record.doctor, subtitle=f"N° {record.number}",
                    back_url=reverse('orientations:medical_certificate_detail', args=[record.pk]))


def build_consent(record, sections):
    blocks = [Block('text', part) for part in record.text.replace('\r\n', '\n').split('\n') if part.strip()]
    if record.decision:
        blocks += _text('Décision', f"{record.state_label}, le {record.day:%d/%m/%Y}")
    else:
        blocks.append(Block('text', "☐ J'accepte        ☐ Je refuse"))
        blocks.append(Block('text', "Date : ____ / ____ / ________"))
    return Document('consent', record, record.patient, 'CONSENTEMENT DU PATIENT', _local_day(record.created_at), blocks,
                    subtitle=record.get_subject_display(), signature_label='Signature du patient ou de son représentant',
                    patient_signature=True, back_url=reverse('documents:consent_list', args=[record.patient_id]))


def build_summary(patient, sections):
    chosen = [name for name, _ in SUMMARY_SECTIONS] if sections is None else sections
    history = getattr(patient, 'medical_history', None)
    blocks = []

    def section(name, content):
        if name in chosen and content:
            blocks.append(Block('heading', dict(SUMMARY_SECTIONS)[name]))
            blocks.extend(content)

    identity = [f"{patient.get_gender_display()}, né(e) le {patient.date_of_birth:%d/%m/%Y}" if patient.date_of_birth else '',
                f"Groupe sanguin : {patient.blood_group}" if patient.blood_group else '',
                f"Tél. : {patient.phone_number}" if patient.phone_number else '', f"Dossier n° {patient.pk}"]
    blocks += _text('', ' · '.join(filter(None, identity)))

    allergies = [f"{allergy.substance}{f' : {allergy.reaction}' if allergy.reaction else ''} "
                 f"({allergy.get_severity_display().lower()})" for allergy in patient.allergy_list.all()]
    allergies += [free_text_allergies(patient)] if free_text_allergies(patient) else []
    # L'absence d'information n'est jamais écrite comme une absence d'allergie.
    section('allergies', _text('', '\n'.join(allergies) or (
        'Aucune allergie connue.' if patient.no_known_allergies else 'Non renseigné : à demander au patient.')))
    section('problems', _text('', '\n'.join(
        f"{problem.label}{f' ({problem.code})' if problem.code else ''}, {problem.get_status_display().lower()}"
        f"{f', depuis {problem.started_display}' if problem.started_display else ''}"
        for problem in patient.problems.all())))
    if history:
        section('history', [block for label, name in (
            ('Maladies graves', 'serious_conditions'), ('Maladies passées', 'past_illnesses'),
            ('Chirurgies', 'surgeries'), ('Antécédents familiaux', 'family_history'),
        ) for block in _text(label, getattr(history, name))])
    section('treatment', _text('', '\n'.join(treatment_lines(patient)) or 'Aucun traitement enregistré dans l\'application.'))

    visits = Consultation.objects.filter(patient=patient, status__in=('completed', 'in_progress')).select_related(
        'doctor').prefetch_related('coded_diagnoses').order_by('-started_at')
    fields = [('Tension', 'blood_pressure', ''), ('Fréquence cardiaque', 'heart_rate', '/min'), ('SpO2', 'spo2', ' %'),
              ('Température', 'temperature', ' °C'), ('Poids', 'weight', ' kg'), ('Glycémie', 'glycemia', ' g/L')]
    for visit in visits[:20]:
        vitals = [f"{label} : {str(getattr(visit, name)).replace('.', ',')}{unit}" for label, name, unit in fields if getattr(visit, name)]
        if vitals:
            section('vitals', _text(f"Le {_local_day(visit.started_at):%d/%m/%Y}", ' · '.join(vitals)))
            break
    kidney = kidney_function(patient)
    results = latest_results(patient)
    section('analyses', ([Block('table', cells=[['Analyse', 'Résultat', 'Normale', 'Date'], *results])] if results else [])
            + (_text('DFG', f"{kidney['value']} mL/min/1,73 m² ({kidney['stage']}), le {kidney['day']:%d/%m/%Y}") if kidney else []))
    ecg = latest_ecg(patient)
    section('ecg', _text(f"Le {_local_day(ecg.created_at):%d/%m/%Y}", ecg_text(ecg)) if ecg else [])
    rows = []
    for visit in visits[:5]:
        codes = ', '.join(str(diagnosis) for diagnosis in visit.coded_diagnoses.all())
        rows += _text(f"{_local_day(visit.started_at):%d/%m/%Y}, Dr {doctor_name(visit.doctor)}", ' · '.join(
            filter(None, (visit.chief_complaint, codes or visit.diagnosis))) or 'sans diagnostic noté')
    section('visits', rows)
    section('vaccines', _text('', '\n'.join(
        f"{shot.vaccine}{f', {shot.dose}' if shot.dose else ''} : {shot.given_on:%d/%m/%Y}"
        for shot in patient.vaccination_list.order_by('-given_on'))))
    blocks.append(Block('text', "Résumé tiré du dossier informatisé à la date indiquée. Il peut être incomplet."))
    return Document('summary', patient, patient, 'RÉSUMÉ DU DOSSIER MÉDICAL', timezone.localdate(), blocks,
                    back_url=reverse('medical_records:patient_detail', args=[patient.pk]))


BUILDERS = {
    'prescription': build_prescription, 'analysis': build_analysis, 'letter': build_letter,
    'certificate': build_certificate, 'consent': build_consent, 'summary': build_summary,
}


def find_record(kind, record_id):
    """L'enregistrement imprimé, ou None s'il a été supprimé."""
    return apps.get_model(MODELS[kind])._default_manager.filter(pk=record_id).first()


def build(kind, record, user, sections=None):
    document = BUILDERS[kind](record, sections)
    if kind == 'summary' and can_prescribe(user):
        document.doctor = user  # le résumé est signé par le médecin qui le remet
    return document

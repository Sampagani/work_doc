"""Impression numérotée, liste des documents d'un patient, textes de consentement."""
from django.db import transaction
from django.utils import timezone

from analyses.models import LabDocument
from medical_records.models import ECG, ConsultationFile

from .models import DocumentPrint, IssuedDocument

CONSENT_TEXTS = {
    'data': (
        "J'accepte que mes données de santé soient enregistrées dans le dossier informatisé du cabinet, "
        "pour mon suivi médical.\n"
        "J'ai été informé(e) que seules les personnes autorisées du cabinet y ont accès, que je peux demander à voir "
        "ces données et à les faire corriger, et que je peux retirer mon accord à tout moment."),
    'sharing': (
        "J'accepte que le cabinet transmette les informations médicales utiles à mes soins au médecin ou à "
        "l'établissement vers lequel je suis adressé(e)."),
    'reminder': (
        "J'accepte que le cabinet me rappelle mes rendez-vous par téléphone, SMS ou WhatsApp, au numéro donné. "
        "Le message ne contient aucune information médicale."),
    'procedure': (
        "Le médecin m'a expliqué l'acte ou l'examen suivant : ____________________\n"
        "J'ai compris son but, son déroulement, ses risques et les autres solutions possibles. "
        "J'ai pu poser mes questions."),
    'other': '',
}


def issue(document, user, options):
    """Enregistre une impression et lui donne son numéro d'exemplaire."""
    with transaction.atomic():
        issued, _ = IssuedDocument.objects.get_or_create(
            kind=document.kind, record_id=document.record_id, defaults={'patient': document.patient})
        last = issued.prints.order_by('-copy_number').first()
        return DocumentPrint.objects.create(
            document=issued, printed_by=user, options=options, copy_number=last.copy_number + 1 if last else 1)


def mention_for(copy, record):
    """« DUPLICATA » sur un certificat déjà sorti."""
    if copy.document.kind != 'certificate' or (copy.copy_number == 1 and not record.printed_before):
        return ''
    return f"DUPLICATA, imprimé le {timezone.localtime(copy.printed_at):%d/%m/%Y}"


# --- Écran « Documents » ---

DOCUMENT_KINDS = [
    ('prescription', 'Ordonnances', 'fa-prescription-bottle-alt'), ('certificate', 'Certificats', 'fa-certificate'),
    ('letter', 'Lettres', 'fa-share-alt'), ('analysis', 'Demandes', 'fa-vial'),
    ('file', 'Fichiers', 'fa-paperclip'), ('consent', 'Consentements', 'fa-file-signature'),
]


def patient_documents(patient, kind='', words=()):
    """Tous les documents du patient, du plus récent au plus ancien."""
    icons = {name: icon for name, _, icon in DOCUMENT_KINDS}
    rows = []

    def add(name, at, title, detail='', author=None, state='', view=None, printing=None, url='', pk=None):
        rows.append({
            'kind': name, 'icon': icons[name], 'at': at, 'title': title, 'detail': detail,
            'author': author.display_name if author else '', 'state': state,
            'view': view, 'printing': printing, 'url': url, 'pk': pk})

    if kind in ('', 'prescription'):
        for item in patient.prescriptions.select_related('doctor').prefetch_related('items__medicine'):
            add('prescription', item.created_at, 'Ordonnance spéciale' if item.type else 'Ordonnance',
                ', '.join(line.medicine.Nom or '-' for line in item.items.all()), item.doctor,
                'Annulée' if item.cancelled_at else '', 'prescriptions:prescription_detail',
                None if item.cancelled_at else 'prescriptions:print_prescription_html', pk=item.pk)
    if kind in ('', 'certificate'):
        for item in patient.medical_certificates.select_related('doctor'):
            add('certificate', item.created_at, f"{item.label}, n° {item.number}", '', item.doctor,
                'Annulé' if item.cancelled_at else '', 'orientations:medical_certificate_detail',
                None if item.cancelled_at else 'orientations:medical_certificate_print', pk=item.pk)
    if kind in ('', 'letter'):
        for item in patient.orientation_letters.select_related('doctor'):
            state = {'waiting': 'Réponse attendue', 'received': 'Réponse reçue'}.get(item.reply_state, '')
            add('letter', item.created_at, "Lettre d'orientation",
                ' · '.join(filter(None, (item.recipient, item.object_of_orientation))), item.doctor, state,
                'orientations:orientation_letter_detail', 'orientations:orientation_letter_print', pk=item.pk)
            if item.reply_file:
                add('file', item.updated_at, 'Réponse du confrère', item.recipient, url=item.reply_file.url)
    if kind in ('', 'analysis'):
        for item in patient.analyses_tests.select_related('doctor').prefetch_related('test_results__medical_test', 'documents'):
            add('analysis', item.created_at, item.title,
                ', '.join(result.medical_test.name_fr or '-' for result in item.test_results.all()), item.doctor,
                item.status_label, 'analyses:analyses_test_detail', 'analyses:print_analyses_test', pk=item.pk)
    if kind in ('', 'file'):
        for item in ConsultationFile.objects.filter(consultation__patient=patient):
            add('file', item.uploaded_at, 'Fichier', item.description or item.file.name.split('/')[-1], url=item.file.url)
        for item in LabDocument.objects.filter(analyses_test__patient=patient).select_related('uploaded_by'):
            add('file', item.uploaded_at, 'Compte rendu', item.name, item.uploaded_by, url=item.file.url)
        for item in ECG.objects.filter(consultation__patient=patient).exclude(ecg_pdf='').exclude(ecg_pdf=None):
            add('file', item.created_at, 'ECG', item.notes or '', url=item.ecg_pdf.url)
        if kind == 'file':
            for item in patient.orientation_letters.exclude(reply_file=''):
                add('file', item.updated_at, 'Réponse du confrère', item.recipient, url=item.reply_file.url)
    if kind in ('', 'consent'):
        for item in patient.consents.select_related('created_by'):
            add('consent', item.created_at, 'Consentement', item.get_subject_display(), item.created_by, item.state_label,
                printing='documents:consent_print', url=item.signed_file.url if item.signed_file else '', pk=item.pk)
    if words:
        from medical_records.allergies import normalize
        rows = [row for row in rows if all(word in normalize(' '.join(
            (row['title'], row['detail'], row['author'], row['state']))) for word in words)]
    return sorted(rows, key=lambda row: row['at'], reverse=True)

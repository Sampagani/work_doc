"""Aperçu, impression, vérification et liste des documents ; consentements des patients."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import can_prescribe, is_admin, is_care_staff
from dashboard.models import ClinicSettings
from medical_records.allergies import normalize
from medical_records.models import Consultation, Patient

from . import pdf
from .engine import MODELS, SUMMARY_SECTIONS, NotPrintable, build, find_record
from .forms import ConsentDecisionForm, ConsentForm
from .letterhead import letterhead
from .models import Consent, DocumentPrint, IssuedDocument
from .services import CONSENT_TEXTS, DOCUMENT_KINDS, issue, mention_for, patient_documents


# --- Impression ---

def print_options(data, clinic):
    """Choix de la page d'impression. Une case décochée n'est pas envoyée : « set » dit que le formulaire l'a été."""
    chosen = 'set' in data

    def box(name, default):
        return name in data if chosen else default

    paper = data.get('paper')
    return {
        'paper': paper if paper in ('A4', 'A5') else clinic.paper_format,
        'header': box('header', clinic.print_header),
        'footer': box('footer', clinic.print_footer),
        'duplex': box('duplex', True),
        'signature': box('signature', True),
        'show_date': box('show_date', True),
        'show_name': box('show_name', True),
        'sections': [name for name, _ in SUMMARY_SECTIONS if name in data.getlist('sections')] if chosen
        else [name for name, _ in SUMMARY_SECTIONS],
    }


def _build(request, kind, record, options):
    document = build(kind, record, request.user, options['sections'])
    if not document.can_hide_name:
        options['show_name'] = True
    if kind == 'certificate':
        options['show_date'] = True
    if kind != 'prescription':
        options['duplex'] = False
    return document


def _page(request, document, options, clinic, **context):
    return render(request, 'documents/document_page.html', {
        'document': document, 'options': options, 'clinic': clinic,
        'head': letterhead(clinic, document.doctor, header=options['header'], footer=options.get('footer', False)),
        'footer_exists': bool(clinic.footer_text or clinic.footer_image),
        'pictures': document.signature_pictures(request.user) if options['signature'] else [],
        'summary_sections': SUMMARY_SECTIONS if document.kind == 'summary' else [], **context})


def print_page(request, kind, record):
    """Aperçu et choix avant l'impression. Appelée par les pages « Imprimer » de chaque application."""
    clinic = ClinicSettings.load()
    options = print_options(request.GET, clinic)
    try:
        document = _build(request, kind, record, options)
    except NotPrintable as error:
        messages.error(request, str(error))
        return redirect(BACK_VIEWS[kind], record.pk)
    issued = IssuedDocument.objects.filter(kind=kind, record_id=record.pk).first()
    return _page(request, document, options, clinic, preview=True, issued=issued,
                 prints=issued.prints.select_related('printed_by').order_by('-copy_number')[:5] if issued else [],
                 will_be_duplicate=kind == 'certificate' and (record.printed_before or bool(issued)),
                 can_sign=bool(document.signature_files(request.user)))


BACK_VIEWS = {
    'prescription': 'prescriptions:prescription_detail',
    'certificate': 'orientations:medical_certificate_detail',
}


@login_required
@require_POST
def print_issue(request, kind, record_id):
    """Donne un numéro d'exemplaire, puis ouvre le PDF ou la page à imprimer."""
    record = find_record(kind, record_id) if kind in MODELS else None
    if record is None:
        raise Http404
    options = print_options(request.POST, ClinicSettings.load())
    try:
        document = _build(request, kind, record, options)
    except NotPrintable as error:
        messages.error(request, str(error))
        return redirect(BACK_VIEWS[kind], record_id)
    copy = issue(document, request.user, options)
    url = reverse('documents:print_copy', args=[copy.pk])
    if 'html' in request.POST:
        return redirect(f"{url}?html=1")
    # « auto » : si l'ordonnance dépasse une page, le recto part à l'impression sans autre clic.
    return redirect(f"{url}?auto=1" if options['duplex'] else url)


@login_required
def print_copy(request, print_id):
    """Un exemplaire déjà numéroté : le rouvrir ne crée pas de duplicata."""
    copy = get_object_or_404(DocumentPrint.objects.select_related('document'), pk=print_id)
    issued = copy.document
    record = find_record(issued.kind, issued.record_id)
    if record is None:
        raise Http404
    clinic, options = ClinicSettings.load(), copy.options
    try:
        document = _build(request, issued.kind, record, options)
    except NotPrintable as error:
        messages.error(request, str(error))
        return redirect(BACK_VIEWS[issued.kind], record.pk)
    mention = mention_for(copy, record)
    verify_url = clinic.public_url.rstrip('/') + reverse('documents:verify', args=[issued.code]) if clinic.public_url else ''
    warning = ''
    if 'html' not in request.GET:
        try:
            page = int(request.GET['page']) if request.GET.get('page', '').isdecimal() else None
            content, total = pdf.render(document, options, clinic, request.user, issued.code, mention, verify_url, page)
        except pdf.PdfUnavailable as error:
            warning = f"{error} Imprimez cette page depuis le navigateur."
            if options.get('duplex'):
                warning += " Si elle prend deux feuilles, choisissez le recto verso dans la fenêtre d'impression."
        else:
            if page is not None and not 1 <= page <= total:
                raise Http404
            if options.get('duplex') and total > 1 and page is None and 'all' not in request.GET:
                return render(request, 'documents/duplex.html', {
                    'document': document, 'copy': copy, 'pages': range(1, total + 1)})
            response = HttpResponse(content, content_type='application/pdf')
            response['Content-Disposition'] = f'inline; filename="{issued.kind}-{issued.record_id}.pdf"'
            response['Cache-Control'] = 'no-store'
            return response
    return _page(request, document, options, clinic, copy=copy, code=issued.code, mention=mention, warning=warning)


# --- Vérification ---

def verify(request, code=''):
    """Un document vient-il de ce cabinet ? Page publique, mais seulement si l'application est en ligne."""
    clinic, staff = ClinicSettings.load(), is_care_staff(request.user) or is_admin(request.user)
    if not staff and not clinic.public_url:
        if request.user.is_authenticated:
            raise Http404
        return redirect_to_login(request.get_full_path())
    code = ''.join(sign for sign in (request.GET.get('code') or code).upper() if sign.isalnum())
    context = {'clinic': clinic, 'staff': staff, 'code': '-'.join(code[i:i + 4] for i in range(0, len(code), 4))[:20]}
    issued = IssuedDocument.objects.select_related('patient').filter(code=context['code']).first() if code else None
    if issued:
        record = find_record(issued.kind, issued.record_id)
        context.update(issued=issued, **_verified(issued, record))
    response = render(request, 'documents/verify.html', context)
    response['Cache-Control'] = 'no-store'
    response['X-Robots-Tag'] = 'noindex'
    return response


def _verified(issued, record):
    """Le strict nécessaire pour comparer avec le papier : ni diagnostic ni nom de médicament."""
    patient = issued.patient
    initials = f"{patient.last_name[:1].upper()}. {patient.first_name[:1].upper()}."
    if record is None:
        return {'state': 'deleted', 'initials': initials, 'details': []}
    details = []
    if issued.kind == 'prescription':
        details.append(('Nombre de médicaments', record.items.count()))
    if issued.kind == 'certificate':
        details.append(('Numéro', record.number))
        if record.number_of_day:
            details.append(('Durée', f"{record.number_of_day} jour(s) à partir du {record.sick_leave_start_date:%d/%m/%Y}"))
    day = getattr(record, 'certificate_date', None) or getattr(record, 'referral_date', None)
    if day is None:
        day = timezone.localtime(issued.created_at if issued.kind == 'summary' else record.created_at).date()
    doctor = getattr(record, 'doctor', None)
    return {
        'state': 'cancelled' if getattr(record, 'cancelled_at', None) else 'valid',
        'initials': initials, 'day': day, 'details': details,
        'doctor': f"Dr {doctor.display_name}" if doctor and can_prescribe(doctor) else ''}


# --- Écran « Documents » ---

@login_required
def patient_document_list(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    kind, query = request.GET.get('kind', ''), request.GET.get('q', '').strip()
    if kind not in {name for name, _, _ in DOCUMENT_KINDS}:
        kind = ''
    rows = patient_documents(patient, kind, normalize(query).split())
    consultations = Consultation.objects.filter(patient=patient).order_by('-started_at')
    return render(request, 'documents/document_list.html', {
        'patient': patient, 'page_obj': Paginator(rows, 25).get_page(request.GET.get('page')),
        'kinds': DOCUMENT_KINDS, 'kind': kind, 'query': query,
        'consultation': consultations.first(), 'active_tab': 'documents', 'record_tab': 'documents'})


@login_required
def summary_print(request, patient_id):
    return print_page(request, 'summary', get_object_or_404(Patient, pk=patient_id))


# --- Consentements ---

@login_required
def consent_list(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    texts = {**CONSENT_TEXTS, 'data': ClinicSettings.load().consent_text or CONSENT_TEXTS['data']}
    form = ConsentForm(request.POST or None, initial={'subject': 'data', 'text': texts['data']})
    if request.method == 'POST':
        if form.is_valid():
            form.instance.patient, form.instance.created_by = patient, request.user
            consent = form.save()
            messages.success(request, "Consentement préparé. Imprimez-le, puis notez la décision du patient.")
            return redirect('documents:consent_print', consent_id=consent.pk)
        messages.error(request, "Corrigez les erreurs ci-dessous.")
    return render(request, 'documents/consent_list.html', {
        'patient': patient, 'form': form, 'texts': texts, 'today': timezone.localdate(),
        'consents': patient.consents.select_related('created_by', 'decided_by', 'withdrawn_by')})


@login_required
def consent_print(request, consent_id):
    return print_page(request, 'consent', get_object_or_404(Consent, pk=consent_id))


@login_required
def consent_decide(request, consent_id):
    consent = get_object_or_404(Consent.objects.select_related('patient'), pk=consent_id)
    if consent.decision:
        messages.error(request, "La décision est déjà enregistrée. Pour en changer, retirez-la puis préparez un nouveau texte.")
        return redirect('documents:consent_list', patient_id=consent.patient_id)
    form = ConsentDecisionForm(request.POST or None, request.FILES or None, instance=consent)
    if request.method == 'POST' and form.is_valid():
        form.instance.decided_by = request.user
        form.save()
        messages.success(request, "Décision du patient enregistrée.")
        return redirect('documents:consent_list', patient_id=consent.patient_id)
    return render(request, 'documents/consent_decide.html', {'consent': consent, 'patient': consent.patient, 'form': form})


@login_required
@require_POST
def consent_withdraw(request, consent_id):
    """Retire un accord, sans effacer ce qui a été signé. Un texte sans réponse est simplement supprimé."""
    consent = get_object_or_404(Consent, pk=consent_id)
    if not consent.decision:
        IssuedDocument.objects.filter(kind='consent', record_id=consent.pk).delete()
        consent.delete()
        messages.success(request, "Texte sans réponse supprimé.")
    elif not consent.withdrawn_on:
        consent.withdrawn_on, consent.withdrawn_by = timezone.localdate(), request.user
        consent.save()
        messages.success(request, "Consentement retiré. Il reste visible dans l'historique.")
    return redirect('documents:consent_list', patient_id=consent.patient_id)

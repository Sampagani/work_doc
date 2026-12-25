"""Lettres d'orientation, réponses des confrères, certificats et leurs modèles."""
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from documents.engine import attachments_for, latest_ecg
from documents.views import print_page
from medical_records.models import Consultation

from .certificate_text import PLACEHOLDERS, fields_of
from .forms import (
    CertificateTemplateForm, ColleagueForm, LetterReplyForm, MedicalCertificateForm, OrientationLetterForm)
from .models import CertificateTemplate, Colleague, MedicalCertificate, OrientationLetter


def calculate_age(birthdate):
    today = date.today()
    age = today.year - birthdate.year - ((today.month, today.day) < (birthdate.month, birthdate.day))
    return age

def _documents(patient_id, kind):
    return redirect(f"{reverse('documents:patient_documents', args=[patient_id])}?kind={kind}")


def _save_letter(form):
    """Garde une copie du destinataire et des éléments joints."""
    letter = form.save(commit=False)
    colleague = letter.colleague
    if 'colleague' in form.changed_data or not letter.pk:
        letter.recipient = '\n'.join(filter(None, (str(colleague), colleague.address))) if colleague else ''
    letter.attached = attachments_for(letter)
    letter.save()
    return letter


# Orientation Letter Views
@login_required
def orientation_letter_create(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    patient = consultation.patient
    medical_history = getattr(patient, 'medical_history', None)
    chief_complaint = consultation.chief_complaint

    atcds = ""
    if medical_history:
        atcds += f"Maladies passées : {medical_history.past_illnesses or '-'}\n"
        atcds += f"Chirurgies : {medical_history.surgeries or '-'}\n"
        atcds += f"Allergies : {medical_history.allergies or '-'}\n"
    if chief_complaint:
        atcds += f"Motif de consultation : {chief_complaint or '-'}\n"

    if request.method == 'POST':
        form = OrientationLetterForm(request.POST)
        if form.is_valid():
            letter = form.instance
            letter.doctor = request.user
            letter.patient = patient
            letter.consultation = consultation
            letter.patient_age = calculate_age(patient.date_of_birth)
            _save_letter(form)
            messages.success(request, "Lettre enregistrée.")
            return redirect('orientations:orientation_letter_print', pk=letter.pk)
        else:
            messages.error(request, "Corrigez les erreurs ci-dessous.")
    else:
        form = OrientationLetterForm(initial={
            'patient_age': calculate_age(patient.date_of_birth),
            'atcds': atcds,
            'with_treatment': True,
            'reply_expected': True,
        })

    return render(request, 'orientations/orientation_letter_form.html', {
        'form': form,
        'colleague_form': ColleagueForm(auto_id='colleague_%s'),
        'consultation': consultation,
        'patient': patient,
        'form_type': 'Create',
        'has_ecg': latest_ecg(patient) is not None,
        'active_tab': 'orientation' # For sidebar active state
    })

@login_required
def orientation_letter_update(request, pk):
    letter = get_object_or_404(OrientationLetter, pk=pk)
    consultation = letter.consultation
    patient = letter.patient

    if request.method == 'POST':
        form = OrientationLetterForm(request.POST, instance=letter)
        if form.is_valid():
            _save_letter(form)
            messages.success(request, "Lettre modifiée.")
            return redirect('orientations:orientation_letter_print', pk=letter.pk)
        else:
            messages.error(request, "Corrigez les erreurs ci-dessous.")
    else:
        form = OrientationLetterForm(instance=letter)

    return render(request, 'orientations/orientation_letter_form.html', {
        'form': form,
        'colleague_form': ColleagueForm(auto_id='colleague_%s'),
        'letter': letter,
        'consultation': consultation,
        'patient': patient, # Ensure patient is passed for sidebar, though consultation.patient also works
        'form_type': 'Update',
        'has_ecg': latest_ecg(patient) is not None,
        'active_tab': 'orientation' # For sidebar active state
    })


@login_required
def orientation_letter_detail(request, pk):
    letter = get_object_or_404(OrientationLetter, pk=pk)
    consultation = letter.consultation
    patient = letter.patient
    return render(request, 'orientations/orientation_letter_detail.html', {
        'letter': letter,
        'consultation': consultation, # For sidebar
        'patient': patient, # For sidebar
        'reply_form': LetterReplyForm(instance=letter, initial={'replied_on': letter.replied_on or timezone.localdate()}),
        'active_tab': 'documents'
    })


@login_required
def orientation_letter_delete(request, pk):
    letter = get_object_or_404(OrientationLetter, pk=pk)
    patient_id = letter.patient.pk
    # Pass consultation for the back button in confirm delete template
    consultation = letter.consultation
    if request.method == 'POST':
        file = letter.reply_file
        letter.delete()
        if file:
            file.storage.delete(file.name)
        messages.success(request, "Lettre supprimée.")
        return _documents(patient_id, 'letter')

    return render(request, 'orientations/orientation_letter_confirm_delete.html', {
        'letter': letter,
        'consultation': consultation, # For back button to consultation page
        'active_tab': 'documents'
        })


@login_required
def orientation_letter_print(request, pk):
    return print_page(request, 'letter', get_object_or_404(OrientationLetter, pk=pk))


@login_required
@require_POST
def letter_reply(request, pk):
    """Note la réponse du confrère, avec son courrier s'il y en a un."""
    letter = get_object_or_404(OrientationLetter, pk=pk)
    form = LetterReplyForm(request.POST, request.FILES, instance=letter)
    if form.is_valid():
        form.instance.reply_by = request.user
        form.save()
        messages.success(request, "Réponse du confrère enregistrée.")
        return redirect('orientations:orientation_letter_detail', pk=pk)
    letter.refresh_from_db()
    messages.error(request, "Réponse non enregistrée. " + ' '.join(
        error for errors in form.errors.values() for error in errors))
    return redirect('orientations:orientation_letter_detail', pk=pk)


@login_required
@require_POST
def letter_toggle_reply(request, pk):
    """Attendre une réponse, ou ne plus l'attendre."""
    letter = get_object_or_404(OrientationLetter, pk=pk)
    letter.reply_expected = not letter.reply_expected
    letter.save()
    return redirect('orientations:orientation_letter_detail', pk=pk)


@login_required
def waiting_replies(request):
    letters = OrientationLetter.objects.filter(
        reply_expected=True, replied_on=None, patient__archived_at=None).select_related(
        'patient', 'doctor', 'colleague').order_by('referral_date', 'pk')
    return render(request, 'orientations/waiting_replies.html', {
        'page_obj': Paginator(letters, 25).get_page(request.GET.get('page'))})


@login_required
def patient_orientation_letters(request, patient_id):
    return _documents(patient_id, 'letter')


# --- Carnet de confrères ---

@login_required
def colleague_list(request):
    return render(request, 'orientations/colleague_list.html', {'colleagues': Colleague.objects.order_by('-active', 'speciality', 'name')})


@login_required
def colleague_edit(request, colleague_id=None):
    colleague = get_object_or_404(Colleague, pk=colleague_id) if colleague_id else None
    form = ColleagueForm(request.POST or None, instance=colleague)
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        # Ajout depuis une lettre, sans quitter le texte en cours.
        if not form.is_valid():
            return JsonResponse({'errors': [f'{form.fields[name].label or name} : {error}' if name in form.fields else error
                                            for name, errors in form.errors.items() for error in errors]})
        saved = form.save()
        return JsonResponse({'id': saved.pk, 'name': str(saved)})
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Confrère enregistré.")
        return redirect('orientations:colleague_list')
    return render(request, 'orientations/simple_form.html', {
        'form': form, 'title': 'Modifier un confrère' if colleague else 'Nouveau confrère',
        'back': reverse('orientations:colleague_list')})


# --- Modèles de certificats ---

@login_required
def certificate_template_list(request):
    return render(request, 'orientations/certificate_template_list.html', {'templates': CertificateTemplate.objects.all()})


@login_required
def certificate_template_edit(request, template_id=None):
    template = get_object_or_404(CertificateTemplate, pk=template_id) if template_id else None
    form = CertificateTemplateForm(request.POST or None, instance=template)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Modèle enregistré. Les certificats déjà écrits ne changent pas.")
        return redirect('orientations:certificate_template_list')
    return render(request, 'orientations/simple_form.html', {
        'form': form, 'title': 'Modifier un modèle de certificat' if template else 'Nouveau modèle de certificat',
        'back': reverse('orientations:certificate_template_list'),
        'placeholders': [(f'{{{word}}}', label) for word, (label, _, _) in PLACEHOLDERS.items()]})


def _certificate_page(request, form, consultation, **context):
    templates = form.fields['template'].queryset
    return render(request, 'orientations/medical_certificate_form.html', {
        'form': form, 'consultation': consultation, 'patient': consultation.patient,
        'template_fields': {str(template.pk): fields_of(template.body) for template in templates},
        'active_tab': 'certificate', **context})


@login_required
def medical_certificate_create(request, consultation_id):
    consultation = get_object_or_404(Consultation.objects.select_related('patient'), id=consultation_id)
    form = MedicalCertificateForm(request.POST or None, instance=MedicalCertificate(
        doctor=request.user, patient=consultation.patient, consultation=consultation))
    if request.method == 'POST':
        if form.is_valid():
            certificate = form.save()
            messages.success(request, f"Certificat n° {certificate.number} enregistré.")
            return redirect('orientations:medical_certificate_print', pk=certificate.pk)
        messages.error(request, "Corrigez les erreurs ci-dessous.")
    return _certificate_page(request, form, consultation, form_type='Create')


@login_required
def medical_certificate_detail(request, pk):
    certificate = get_object_or_404(MedicalCertificate.objects.select_related('patient', 'doctor', 'consultation'), pk=pk)
    title, text, centered = certificate.printed
    return render(request, 'orientations/medical_certificate_detail.html', {
        'certificate': certificate, 'title': title, 'text': text, 'centered': centered,
        'locked': certificate.is_issued or bool(certificate.cancelled_at),
        'consultation': certificate.consultation, 'active_tab': 'documents'})


@login_required
def medical_certificate_update(request, pk):
    certificate = get_object_or_404(MedicalCertificate.objects.select_related('consultation__patient'), pk=pk)
    if certificate.cancelled_at or certificate.is_issued:
        messages.error(request, "Ce certificat est déjà imprimé ou annulé : il ne se modifie plus. "
                                "Annulez-le et écrivez-en un nouveau.")
        return redirect('orientations:medical_certificate_detail', pk=pk)
    form = MedicalCertificateForm(request.POST or None, instance=certificate)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, "Certificat modifié.")
            return redirect('orientations:medical_certificate_print', pk=pk)
        messages.error(request, "Corrigez les erreurs ci-dessous.")
    return _certificate_page(request, form, certificate.consultation, form_type='Update', certificate=certificate)


@login_required
@require_POST
def medical_certificate_cancel(request, pk):
    """Annule sans effacer : la numérotation reste complète."""
    certificate = get_object_or_404(MedicalCertificate, pk=pk)
    reason = request.POST.get('reason', '').strip()
    if certificate.doctor_id != request.user.pk and not request.user.is_staff:
        messages.error(request, "Seul le médecin qui a écrit ce certificat, ou un médecin administrateur, peut l'annuler.")
    elif certificate.cancelled_at:
        messages.info(request, "Ce certificat est déjà annulé.")
    elif not reason:
        messages.error(request, "Indiquez le motif de l'annulation.")
    else:
        certificate.cancelled_at, certificate.cancelled_by = timezone.now(), request.user
        certificate.cancel_reason = reason[:255]
        certificate.save()
        messages.success(request, "Certificat annulé. Il reste visible dans le dossier.")
    return redirect('orientations:medical_certificate_detail', pk=pk)


@login_required
def medical_certificate_print(request, pk):
    return print_page(request, 'certificate', get_object_or_404(MedicalCertificate, pk=pk))


@login_required
def patient_medical_certificates(request, patient_id):
    return _documents(patient_id, 'certificate')

# prescriptions/views.py
from datetime import date, datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.forms import formset_factory
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from analyses.services import kidney_function
from medical_records.allergies import find_conflicts
from medical_records.models import Consultation, Medicine

from .forms import PrescriptionForm, PrescriptionItemForm, SaveTemplateForm
from .models import Prescription, PrescriptionItem, PrescriptionTemplate
from .safety import base_status, find_alerts, without_dci
from .services import (
    PrescriptionConflict, compare_prescriptions, first_end, last_special_prescription, line_initial, prescription_day,
    renew_prescription, set_treatment_end, template_from_prescription, templates_for)

PrescriptionItemFormSet = formset_factory(PrescriptionItemForm, extra=0)


def _confirmed_by(user):
    return f"Confirmé par {user.get_full_name() or user.username} le {timezone.localtime():%d/%m/%Y à %H:%M}."


def check_allergies(request, patient, medicines):
    """(alerte ou None, texte à garder si elle est déjà confirmée, sinon '').

    La confirmation ne vaut que pour les alertes affichées : un médicament ajouté ensuite redemande
    une confirmation.
    """
    conflicts = find_conflicts(patient, medicines)
    if not conflicts:
        return None, ''
    pairs = [f"{medicine.pk}:{allergy}" for medicine, allergy in conflicts]
    text = ''
    if set(pairs) <= set(request.POST.getlist('confirmed_allergy')):
        text = ' ; '.join(f"{medicine.Nom} (allergie : {allergy})" for medicine, allergy in conflicts)
        text = f"{text}. {_confirmed_by(request.user)}"
    return {'conflicts': conflicts, 'pairs': pairs}, text


def check_safety(request, patient, medicines, is_special):
    """Même principe pour les interactions et contre-indications qui demandent une confirmation."""
    alerts = [alert for alert in find_alerts(patient, medicines, is_special) if alert['blocking']]
    if not alerts:
        return None, ''
    text = ''
    if {alert['key'] for alert in alerts} <= set(request.POST.getlist('confirmed_safety')):
        text = ' ; '.join(f"{alert['text']} ({alert['label'].lower()} : {alert['message']})" for alert in alerts)
        text = f"{text}. {_confirmed_by(request.user)}"
    return alerts, text


def warn_after_save(request, prescription):
    """Ce qui ne bloque pas mais que le médecin doit savoir."""
    medicines = [line.medicine for line in prescription.items.select_related('medicine')]
    for medicine in medicines:
        if medicine.withdrawn_at:
            messages.warning(request, f"{medicine.Nom} est noté comme retiré du marché : vérifiez avant de le donner.")
    for alert in find_alerts(prescription.patient, medicines, prescription.type):
        if not alert['blocking']:
            messages.warning(request, f"Précaution, {alert['text']} : {alert['message']}")
    unknown = without_dci(medicines)
    if unknown and base_status():
        messages.warning(request, "Sans DCI dans le catalogue, donc non vérifié : "
                         + ', '.join(medicine.Nom or '-' for medicine in unknown) + '.')


def keep_medicine_names(item_formset):
    """Réaffiche le nom des médicaments quand le formulaire revient avec une erreur."""
    ids = [form['medicine'].value() for form in item_formset]
    names = {str(m.pk): m.Nom for m in Medicine.objects.filter(pk__in=[i for i in ids if str(i).isdigit()])}
    for form in item_formset:
        # Le nom vient toujours du catalogue, jamais du texte envoyé par la page.
        form.data = form.data.copy()
        form.data[form.add_prefix('medicine_search')] = names.get(str(form['medicine'].value()), '')


@login_required
def special_prescription_form_delete_item(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    last_special = last_special_prescription(consultation.patient)

    if last_special:
        prescription_items = last_special.items.select_related('medicine')
    else:
        prescription_items = []

    return render(request, 'prescriptions/prescription_type_form_dell_item.html', {
        'consultation': consultation,
        'prescription_items': prescription_items,
        'locked': bool(last_special and last_special.consultation.is_locked),
        'active_tab': 'special_prescription',
    })

@login_required
def delete_prescription_item(request, item_id):
    # Ensure this is a POST request for security
    if request.method == 'POST':
        item = get_object_or_404(PrescriptionItem, id=item_id, prescription__cancelled_at__isnull=True)
        consultation_id = item.prescription.consultation_id
        if item.prescription.consultation.is_locked:
            messages.error(request, "Cette ordonnance vient d'une consultation terminée : elle ne se modifie plus. "
                                    "Faites une nouvelle ordonnance.")
        else:
            prescription = item.prescription
            item.delete()
            set_treatment_end(prescription)
            messages.success(request, 'Médicament retiré.')
        # Redirect back to the edit form or return a success status for HTMX
        # For now, redirecting back to the form where deletion happens
        # Consider using HTMX response headers if using HTMX for deletion confirmation
        return redirect('prescriptions:special_prescription_form_delete_item', consultation_id=consultation_id)
    else:
        # Handle GET requests appropriately (e.g., show confirmation page or return error)
        return HttpResponse("Action refusée.", status=405)


def _copy_source(request, consultation):
    """Ordonnance à reprendre (?copy=…), si elle est à ce patient et n'est pas annulée."""
    pk = request.GET.get('copy', '')
    return Prescription.objects.filter(
        pk=pk, patient=consultation.patient, cancelled_at__isnull=True).first() if pk.isdigit() else None


def _baseline(prescription):
    """Ordonnance de départ, pour surligner dans la page ce qui a changé."""
    return [
        {name: '' if value is None else str(value) for name, value in line_initial(line).items()}
        for line in prescription.items.select_related('medicine')] if prescription else []


def _editor(request, consultation, template, *, current=None, source=None, special=False):
    """Formulaire commun aux ordonnances simples et spéciales.

    « current » est l'ordonnance à modifier (jamais celle d'une consultation terminée),
    « source » celle dont on reprend les lignes. Renvoie (ordonnance enregistrée ou None, page).
    """
    allergy_alert = safety_alerts = None
    if request.method == 'POST':
        form = PrescriptionForm(request.POST)
        item_formset = PrescriptionItemFormSet(request.POST, prefix='form')
        form_valid = form.is_valid()
        if item_formset.is_valid() and form_valid:
            lines = [f for f in item_formset if f.cleaned_data and f.cleaned_data.get('medicine')]
            if lines:
                medicines = [f.cleaned_data['medicine'] for f in lines]
                is_special = special or 'type' in request.POST
                allergy_alert, allergy_text = check_allergies(request, consultation.patient, medicines)
                safety_alerts, safety_text = check_safety(request, consultation.patient, medicines, is_special)
                if (allergy_text or not allergy_alert) and (safety_text or not safety_alerts):
                    prescription = _save_prescription(
                        request.user, consultation, current, lines, is_special, allergy_text, safety_text,
                        form.cleaned_data['treatment_until'])
                    warn_after_save(request, prescription)
                    return prescription, None
                # Toutes les alertes restent affichées : confirmer l'une n'efface pas l'autre.
                if allergy_alert:
                    messages.error(
                        request, "Ordonnance non enregistrée : elle contient un médicament lié à une allergie.")
                if safety_alerts:
                    messages.error(
                        request, "Ordonnance non enregistrée : interaction ou contre-indication à confirmer.")
            else:
                messages.error(request, 'Ajoutez au moins un médicament.')
        else:
            for errors in form.errors.values():
                messages.error(request, ' '.join(errors))
            for number, line in enumerate(item_formset, start=1):
                for field, errors in line.errors.items():
                    label = '' if field == '__all__' else f"{line.fields[field].label or field} : "
                    messages.error(request, f"Médicament {number}, {label}{' '.join(errors)}")
        keep_medicine_names(item_formset)
    else:
        origin = source or current
        lines = list(origin.items.select_related('medicine')) if origin else []
        until = None
        if current and current.treatment_until != first_end(lines, prescription_day(current)):
            until = current.treatment_until  # date choisie à la main, à garder
        form = PrescriptionForm(initial={'treatment_until': until})
        item_formset = PrescriptionItemFormSet(prefix='form', initial=[
            {**line_initial(line), 'id': line.pk if origin == current else None} for line in lines])

    baseline = source or (last_special_prescription(consultation.patient, before=current) if special else None)
    templates = templates_for(request.user)
    return None, render(request, template, {
        'form': form,
        'item_formset': item_formset,
        'consultation': consultation,
        'allergy_alert': allergy_alert,
        'safety_alerts': safety_alerts,
        'safety_base': base_status(),
        'kidney': kidney_function(consultation.patient),
        'type_special': 'type' in request.POST,
        'special': special,
        'baseline': _baseline(baseline),
        'baseline_date': baseline.created_at if baseline else None,
        'templates': templates,
        'templates_data': {
            str(item.pk): [
                {name: '' if value is None else str(value) for name, value in line_initial(line).items()}
                for line in item.items.all()] for item in templates},
        'active_tab': 'special_prescription' if special else 'prescription',
    })


@transaction.atomic
def _save_prescription(user, consultation, prescription, lines, is_special, allergy_text, safety_text,
                       treatment_until):
    if prescription is None:
        prescription = Prescription(patient=consultation.patient, consultation=consultation, type=is_special)
    prescription.doctor = user
    prescription.allergy_confirmation = allergy_text
    prescription.safety_confirmation = safety_text
    prescription.save()
    existing = {line.pk: line for line in prescription.items.all()}
    for form in lines:
        # Une ligne reprise d'une autre ordonnance est toujours recopiée, jamais déplacée.
        line = existing.pop(form.cleaned_data.get('id'), None) or PrescriptionItem(prescription=prescription)
        for name in PrescriptionItem.COPIED_FIELDS:
            setattr(line, name, form.cleaned_data[name])
        line.save()
    prescription.items.filter(pk__in=existing).delete()
    set_treatment_end(prescription, treatment_until)
    return prescription


@login_required
def create_prescription(request):
    consultation = get_object_or_404(Consultation, id=request.GET.get('consultation_id'))
    prescription, page = _editor(
        request, consultation, 'prescriptions/prescriptions_form.html', source=_copy_source(request, consultation))
    if prescription is None:
        return page
    messages.success(request, 'Ordonnance enregistrée.')
    return redirect('medical_records:consultation_page', consultation_id=consultation.pk)

@login_required
def search_medicines(request):
    query = request.GET.get('q', '')
    if query:
        medicines = Medicine.objects.filter(withdrawn_at=None).filter(Q(Nom__istartswith=query) | Q(Dci__istartswith=query))[:10] # Increased limit
        results = [{'id': med.id, 'Nom': med.Nom, 'Dci': med.Dci, 'Dosage': med.Dosage, 'Forme': med.Fome_galenique} for med in medicines]
    else:
        results = []
    return JsonResponse(results, safe=False)

def _editable_special_prescription(consultation):
    """L'ordonnance spéciale de cette consultation, si elle est encore ouverte. Une autre n'est jamais modifiée."""
    if consultation.is_locked:
        return None
    return Prescription.objects.filter(consultation=consultation, type=True, cancelled_at__isnull=True).first()


@login_required
def special_prescription_form(request):
    consultation = get_object_or_404(Consultation, id=request.GET.get('consultation_id'))
    current = _editable_special_prescription(consultation)
    source = _copy_source(request, consultation)
    if not current and not source:
        source = last_special_prescription(consultation.patient)
    return _editor(request, consultation, 'prescriptions/prescription_type_form.html',
                   current=current, source=source, special=True)[1]


@login_required
def create_or_update_special_prescription(request):
    consultation = get_object_or_404(Consultation, id=request.GET.get('consultation_id'))
    if request.method != 'POST':
        return redirect(f"{reverse('prescriptions:special_prescription_form')}?consultation_id={consultation.pk}")
    prescription, page = _editor(
        request, consultation, 'prescriptions/prescription_type_form.html',
        current=_editable_special_prescription(consultation), special=True)
    if prescription is None:
        return page
    messages.success(request, 'Ordonnance spéciale enregistrée.')
    return redirect('prescriptions:print_prescription_html', pk=prescription.pk)


@login_required
@require_POST
def prescription_renew(request, pk):
    """Renouvelle à l'identique dans la consultation en cours, puis montre ce qui a changé."""
    prescription = get_object_or_404(Prescription, pk=pk)
    consultation = prescription.patient.patient_consultations.filter(status='in_progress').first()
    if prescription.cancelled_at:
        messages.error(request, "Une ordonnance annulée ne se renouvelle pas.")
        return redirect('prescriptions:prescription_detail', pk=pk)
    if consultation is None:
        messages.error(request, "Commencez une consultation pour renouveler cette ordonnance.")
        return redirect('medical_records:patient_detail', pk=prescription.patient_id)
    if prescription.type and _editable_special_prescription(consultation):
        messages.info(request, "Cette consultation a déjà une ordonnance spéciale : modifiez-la ici.")
        return redirect(f"{reverse('prescriptions:special_prescription_form')}?consultation_id={consultation.pk}")
    try:
        renewed = renew_prescription(prescription, consultation, request.user)
    except PrescriptionConflict:
        messages.error(request, "Renouvellement arrêté : allergie, interaction ou contre-indication à confirmer. "
                                "Vérifiez l'ordonnance avant de l'enregistrer.")
        name = 'special_prescription_form' if prescription.type else 'create_prescription'
        return redirect(f"{reverse('prescriptions:' + name)}?consultation_id={consultation.pk}&copy={pk}")
    warn_after_save(request, renewed)
    messages.success(request, "Ordonnance renouvelée.")
    return redirect('prescriptions:prescription_detail', pk=renewed.pk)


@login_required
def template_list(request):
    return render(request, 'prescriptions/template_list.html', {'templates': templates_for(request.user)})


@login_required
@require_POST
def template_save(request, pk):
    """Enregistre une ordonnance comme modèle, sans rien garder du patient."""
    prescription = get_object_or_404(Prescription, pk=pk)
    form = SaveTemplateForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Donnez un nom au modèle.")
    else:
        template = template_from_prescription(
            prescription, form.cleaned_data['name'], form.cleaned_data['condition'], request.user)
        template.favorite_of.add(request.user)
        messages.success(request, f"Modèle enregistré dans vos favoris : {template}.")
    return redirect('prescriptions:prescription_detail', pk=pk)


@login_required
@require_POST
def template_delete(request, template_id):
    template = get_object_or_404(PrescriptionTemplate, pk=template_id)
    if template.created_by_id == request.user.pk or request.user.is_staff:
        template.delete()
        messages.success(request, f"Modèle supprimé : {template}.")
    else:
        messages.error(request, "Seul son auteur, ou un médecin administrateur, peut supprimer ce modèle.")
    return redirect('prescriptions:template_list')


@login_required
@require_POST
def template_favorite(request, template_id):
    template = get_object_or_404(PrescriptionTemplate, pk=template_id)
    if template.favorite_of.filter(pk=request.user.pk).exists():
        template.favorite_of.remove(request.user)
    else:
        template.favorite_of.add(request.user)
    return redirect('prescriptions:template_list')


@login_required
def prescription_list(request, consultation_id):
    """Toutes les ordonnances du patient, avec recherche par médicament."""
    consultation = get_object_or_404(Consultation.objects.select_related('patient'), id=consultation_id)
    prescriptions = Prescription.objects.filter(patient=consultation.patient).select_related(
        'doctor').prefetch_related('items__medicine').order_by('-created_at', '-pk')
    query, kind = request.GET.get('q', '').strip(), request.GET.get('type', '')
    for word in query.split():
        matching = PrescriptionItem.objects.filter(
            Q(medicine__Nom__icontains=word) | Q(medicine__Dci__icontains=word))
        prescriptions = prescriptions.filter(pk__in=matching.values('prescription_id'))
    if kind in ('special', 'normal'):
        prescriptions = prescriptions.filter(type=kind == 'special')
    page_obj = Paginator(prescriptions, 20).get_page(request.GET.get('page'))
    return render(request, 'prescriptions/prescriptions_list.html', {
        'prescriptions': page_obj, 'page_obj': page_obj, 'consultation': consultation,
        'query': query, 'kind': kind, 'filtered': bool(query or kind),
        # Refaire une ordonnance l'écrit dans la consultation en cours, s'il y en a une.
        'target': consultation.patient.patient_consultations.filter(status='in_progress').first() or consultation,
        'active_tab': 'prescription_list'})

@login_required
def prescription_detail(request, pk):
    prescription = get_object_or_404(Prescription, pk=pk)
    previous = last_special_prescription(prescription.patient, before=prescription) if prescription.type else None
    return render(request, 'prescriptions/prescription_detail.html', {
        'prescription': prescription,
        'consultation': prescription.consultation,
        'previous': previous,
        'changes': compare_prescriptions(previous, prescription) if previous else [],
        'open_consultation': prescription.patient.patient_consultations.filter(status='in_progress').first(),
        'conditions': PrescriptionTemplate.objects.exclude(
            condition='').order_by('condition').values_list('condition', flat=True).distinct(),
    })


ITEMS_PER_PAGE_RECTO = 10 # Define how many items on the first page (recto)

@login_required
def print_prescription_html(request, pk):
    prescription = get_object_or_404(Prescription, pk=pk)
    if prescription.cancelled_at:
        messages.error(request, "Cette ordonnance est annulée : elle ne peut plus être imprimée.")
        return redirect('prescriptions:prescription_detail', pk=pk)
    
    show_date_str = request.GET.get('show_date', 'true').lower()
    show_patient_name_str = request.GET.get('show_patient_name', 'true').lower()
    show_date = show_date_str == 'true'
    show_patient_name = show_patient_name_str == 'true'

    all_medications_raw = prescription.items.all() # Assuming 'items' is the related_name
    total_medications = all_medications_raw.count()

    medications_page1_data = []
    medications_page2_data = []
    
    for i, item in enumerate(all_medications_raw):
        med_data = {
            'name': item.medicine.Nom, # Make sure Medicine model has 'Nom'
            'posology': item.posology,
            'quantity': item.duration if item.intakes or item.frequency != '---' else '',
            'instructions': item.instructions,
            'original_index': i + 1 # For continuous numbering
        }
        # Correct logic: if i is 0 through 9 (10 items), it goes to page 1
        if i < ITEMS_PER_PAGE_RECTO: 
            medications_page1_data.append(med_data)
        else:
            medications_page2_data.append(med_data)

    has_verso_page = total_medications > ITEMS_PER_PAGE_RECTO
    

    context = {
        'prescription_id': prescription.prescription_id,
        'date': datetime.now().strftime("%d/%m/%Y") if show_date else None,
        'show_date': show_date,
        'show_patient_name': show_patient_name,
        'patient_last_name': prescription.patient.last_name if show_patient_name else None,
        'patient_first_name': prescription.patient.first_name if show_patient_name else None,
        'patient_id': prescription.patient.id, 
        'patient_age': calculate_age(prescription.patient.date_of_birth),
        
        'medications_page1': medications_page1_data,
        'medications_page2': medications_page2_data,
        'has_verso_page': has_verso_page, # Python boolean True or False
        'items_per_page_recto': ITEMS_PER_PAGE_RECTO,

        'consultation_id': prescription.consultation.id,
    }
    return render(request, 'prescriptions/prescription_print_a5.html', context)

@login_required
def prescription_cancel(request, pk):
    """Annule une ordonnance avec un motif. Elle reste dans le dossier, mais ne s'imprime plus."""
    prescription = get_object_or_404(Prescription, pk=pk)
    back = redirect('prescriptions:prescription_list', consultation_id=prescription.consultation_id)

    if not (request.user == prescription.doctor or request.user.is_staff):
        messages.error(request, "Seul le médecin qui a écrit cette ordonnance, ou un médecin administrateur, peut l'annuler.")
        return back
    if prescription.cancelled_at:
        messages.info(request, "Cette ordonnance est déjà annulée.")
        return back

    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()
        if reason:
            prescription.cancelled_at = timezone.now()
            prescription.cancelled_by = request.user
            prescription.cancel_reason = reason[:255]
            prescription.save()
            messages.success(request, "Ordonnance annulée. Elle reste visible dans le dossier.")
            return back
        messages.error(request, "Indiquez le motif de l'annulation.")
    return render(request, 'prescriptions/prescription_cancel.html', {
        'prescription': prescription,
        'consultation': prescription.consultation,
        'active_tab': 'prescription_list',
    })

def calculate_age(birthdate):
    if birthdate:
        today = date.today()
        try:
            # Ensure birthdate is a date object
            if isinstance(birthdate, datetime):
                birthdate = birthdate.date()
            return today.year - birthdate.year - ((today.month, today.day) < (birthdate.month, birthdate.day))
        except TypeError:
            return None # Handle potential comparison errors if birthdate is not valid
    return None
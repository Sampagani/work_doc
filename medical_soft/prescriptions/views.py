# prescriptions/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import PrescriptionForm, PrescriptionItemForm, DynamicPrescriptionItemForm
from .models import Prescription, PrescriptionItem
from medical_records.allergies import find_conflicts
from medical_records.models import Consultation, Medicine
from django.http import JsonResponse, HttpResponse # Added HttpResponse
from django.db.models import Q
from django.forms import formset_factory
from datetime import datetime, date
from django.conf import settings
from docxtpl import DocxTemplate
import os
import tempfile
from io import BytesIO
from django.template.loader import render_to_string
from django.urls import reverse # Import reverse
from django.http import HttpResponseForbidden # Add this import
from django.utils import timezone


def check_allergies(request, patient, item_formset):
    """Cherche les médicaments qui évoquent une allergie du patient.

    Renvoie (alerte à confirmer ou None, texte de l'alerte déjà confirmée). La confirmation ne vaut
    que pour les alertes affichées : un médicament ajouté ensuite redemande une confirmation.
    """
    medicines = [form.cleaned_data['medicine'] for form in item_formset
                 if form.cleaned_data and form.cleaned_data.get('medicine')]
    conflicts = find_conflicts(patient, medicines)
    if not conflicts:
        return None, ''
    pairs = [f"{medicine.pk}:{allergy}" for medicine, allergy in conflicts]
    if set(pairs) <= set(request.POST.getlist('confirmed_allergy')):
        text = ' ; '.join(f"{medicine.Nom} (allergie : {allergy})" for medicine, allergy in conflicts)
        return None, f"{text}. Confirmé par {request.user.get_full_name() or request.user.username} " \
                     f"le {timezone.localtime():%d/%m/%Y à %H:%M}."
    messages.error(request, "Ordonnance non enregistrée : elle contient un médicament lié à une allergie.")
    return {'conflicts': conflicts, 'pairs': pairs}, ''


def keep_medicine_names(item_formset):
    """Réaffiche le nom des médicaments quand le formulaire revient avec une erreur."""
    ids = [form['medicine'].value() for form in item_formset]
    names = {str(m.pk): m.Nom for m in Medicine.objects.filter(pk__in=[i for i in ids if str(i).isdigit()])}
    for form in item_formset:
        form.initial = {**form.initial, 'medicine_search': names.get(str(form['medicine'].value()), '')}


@login_required
def special_prescription_form_delete_item(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    last_special_prescription = Prescription.objects.filter(
        patient=consultation.patient, type=True, cancelled_at__isnull=True).order_by('-created_at').first()

    if last_special_prescription:
        prescription_items = PrescriptionItem.objects.filter(prescription=last_special_prescription)
    else:
        prescription_items = []

    return render(request, 'prescriptions/prescription_type_form_dell_item.html', {
        'consultation': consultation,
        'prescription_items': prescription_items,
        'active_tab': 'special_prescription',
    })

@login_required
def delete_prescription_item(request, item_id):
    # Ensure this is a POST request for security
    if request.method == 'POST':
        item = get_object_or_404(PrescriptionItem, id=item_id, prescription__cancelled_at__isnull=True)
        consultation_id = item.prescription.consultation.id # Get consultation_id before deleting
        item.delete()
        messages.success(request, 'Prescription item deleted successfully!')
        # Redirect back to the edit form or return a success status for HTMX
        # For now, redirecting back to the form where deletion happens
        # Consider using HTMX response headers if using HTMX for deletion confirmation
        return redirect('prescriptions:special_prescription_form_delete_item', consultation_id=consultation_id)
    else:
        # Handle GET requests appropriately (e.g., show confirmation page or return error)
        return HttpResponse("Invalid request method.", status=405)


@login_required
def create_prescription(request):
    consultation_id = request.GET.get('consultation_id')
    consultation = get_object_or_404(Consultation, id=consultation_id)
    PrescriptionItemFormSet = formset_factory(PrescriptionItemForm, extra=0, can_delete=True)
    allergy_alert = None

    if request.method == 'POST':
        prescription_form = PrescriptionForm(request.POST)
        item_formset = PrescriptionItemFormSet(request.POST, prefix='form') # Added prefix

        if item_formset.is_valid():
            # Check if at least one medicine is added
            has_medicine = False
            for form in item_formset:
                # Check if the form has data and a medicine is selected
                if form.cleaned_data and form.cleaned_data.get('medicine'):
                    has_medicine = True
                    break

            if not has_medicine:
                messages.error(request, 'Please add at least one medicine to the prescription.')
            else:
                allergy_alert, allergy_confirmation = check_allergies(request, consultation.patient, item_formset)
            if has_medicine and not allergy_alert:
                # No need to validate prescription_form if it has no fields defined in Meta
                # Directly create the prescription object
                prescription = Prescription(
                    doctor=request.user,
                    patient=consultation.patient,
                    consultation=consultation,
                    type='type' in request.POST, # Check if 'type' checkbox is checked
                    allergy_confirmation=allergy_confirmation,
                )
                prescription.save() # Save the prescription first to get an ID

                # Save valid items from the formset
                for form in item_formset:
                    if form.cleaned_data and form.cleaned_data.get('medicine'):
                        item = form.save(commit=False)
                        item.prescription = prescription
                        item.save()

                messages.success(request, 'Prescription created successfully!')
                # Redirect to the consultation page after creating a regular prescription
                return redirect('medical_records:consultation_page', consultation_id=consultation_id)

        else:
            # Display formset errors if invalid
            for i, form in enumerate(item_formset):
                 if form.errors:
                     for field, error_list in form.errors.items():
                         for error in error_list:
                             messages.error(request, f"Medicine {i+1} - {field}: {error}")
            messages.error(request, 'Please correct the errors in the medicine form.')
        keep_medicine_names(item_formset)

    else:
        prescription_form = PrescriptionForm()
        item_formset = PrescriptionItemFormSet(prefix='form') # Added prefix

    return render(request, 'prescriptions/prescriptions_form.html', {
        'form': prescription_form,
        'item_formset': item_formset,
        'consultation': consultation,
        'allergy_alert': allergy_alert,
        'type_special': 'type' in request.POST,
        'active_tab': 'prescription',
    })

@login_required
def search_medicines(request):
    query = request.GET.get('q', '')
    if query:
        medicines = Medicine.objects.filter(Q(Nom__istartswith=query) | Q(Dci__istartswith=query))[:10] # Increased limit
        results = [{'id': med.id, 'Nom': med.Nom, 'Dci': med.Dci} for med in medicines]
    else:
        results = []
    return JsonResponse(results, safe=False)

@login_required
def special_prescription_form(request):
    consultation_id = request.GET.get('consultation_id')
    consultation = get_object_or_404(Consultation, id=consultation_id)
    # Use prefix for the formset
    PrescriptionItemFormSet = formset_factory(PrescriptionItemForm, extra=0, can_delete=False) # No deletion needed here

    prescription_form = PrescriptionForm() # No instance needed for GET on this form
    last_special_prescription = Prescription.objects.filter(
        patient=consultation.patient, type=True, cancelled_at__isnull=True).order_by('-created_at').first()

    initial_data = []
    if last_special_prescription:
        prescription_items = PrescriptionItem.objects.filter(prescription=last_special_prescription)
        for item in prescription_items:
            initial_data.append({
                'id': item.id, # Pass ID for potential updates
                'medicine': item.medicine,
                'dosage': item.dosage,
                'form': item.form,
                'frequency': item.frequency,
                'quantity': item.quantity,
                'instructions': item.instructions,
                'medicine_search': item.medicine.Nom # Pass the medicine name for display
            })

    item_formset = PrescriptionItemFormSet(initial=initial_data, prefix='form') # Use prefix and initial data

    return render(request, 'prescriptions/prescription_type_form.html', {
        'form': prescription_form,
        'item_formset': item_formset,
        'consultation': consultation,
        'active_tab': 'special_prescription',
    })


@login_required
def create_or_update_special_prescription(request):
    consultation_id = request.GET.get('consultation_id')
    consultation = get_object_or_404(Consultation, id=consultation_id)
    PrescriptionItemFormSet = formset_factory(PrescriptionItemForm, extra=0, can_delete=False)

    # Check if the CURRENT consultation already has a special prescription
    current_special_prescription = Prescription.objects.filter(
        consultation=consultation, type=True, cancelled_at__isnull=True
    ).first()

    # For pre-filling the form, we'll look at the last special prescription for this patient
    last_special_prescription = None
    if not current_special_prescription:
        last_special_prescription = Prescription.objects.filter(
            patient=consultation.patient, type=True, cancelled_at__isnull=True
        ).order_by('-created_at').first()

    if request.method == 'POST':
        item_formset = PrescriptionItemFormSet(request.POST, prefix='form')

        if item_formset.is_valid():
            has_medicine = any(form.cleaned_data.get('medicine') for form in item_formset if form.cleaned_data)
            allergy_alert, allergy_confirmation = None, ''
            if has_medicine:
                allergy_alert, allergy_confirmation = check_allergies(request, consultation.patient, item_formset)
            else:
                messages.error(request, 'Please add at least one medicine to the prescription.')
            if not has_medicine or allergy_alert:
                keep_medicine_names(item_formset)
                return render(request, 'prescriptions/prescription_type_form.html', {
                    'form': PrescriptionForm(),
                    'item_formset': item_formset,
                    'consultation': consultation,
                    'allergy_alert': allergy_alert,
                    'active_tab': 'special_prescription',
                })

            # Use the current consultation's special prescription if it exists,
            # otherwise create a new one (never modify a prescription from another consultation)
            if current_special_prescription:
                prescription = current_special_prescription
                prescription.doctor = request.user
                prescription.allergy_confirmation = allergy_confirmation
                prescription.save()
            else:
                prescription = Prescription.objects.create(
                    doctor=request.user,
                    patient=consultation.patient,
                    consultation=consultation,
                    type=True,
                    allergy_confirmation=allergy_confirmation,
                )

            existing_item_ids = set(PrescriptionItem.objects.filter(prescription=prescription).values_list('id', flat=True))
            current_item_ids = set()

            for form in item_formset:
                if form.cleaned_data and form.cleaned_data.get('medicine'):
                    item_id = form.cleaned_data.get('id')
                    medicine = form.cleaned_data['medicine']
                    dosage = form.cleaned_data['dosage']
                    item_form_type = form.cleaned_data['form']
                    frequency = form.cleaned_data['frequency']
                    quantity = form.cleaned_data['quantity']
                    instructions = form.cleaned_data['instructions']

                    if item_id and item_id in existing_item_ids:
                        item = PrescriptionItem.objects.get(id=item_id, prescription=prescription)
                        item.medicine = medicine
                        item.dosage = dosage
                        item.form = item_form_type
                        item.frequency = frequency
                        item.quantity = quantity
                        item.instructions = instructions
                        item.save()
                        current_item_ids.add(item.id)
                    else:
                        item = PrescriptionItem.objects.create(
                            prescription=prescription,
                            medicine=medicine,
                            dosage=dosage,
                            form=item_form_type,
                            frequency=frequency,
                            quantity=quantity,
                            instructions=instructions
                        )
                        current_item_ids.add(item.id)

            ids_to_delete = existing_item_ids - current_item_ids
            if ids_to_delete:
                PrescriptionItem.objects.filter(id__in=ids_to_delete, prescription=prescription).delete()

            messages.success(request, 'Special prescription updated successfully!')

            return redirect('prescriptions:print_prescription_html', pk=prescription.pk)

        else:
            # Collect and display formset errors
            for i, form in enumerate(item_formset):
                if form.errors:
                    for field, error_list in form.errors.items():
                         # Skip DELETE field errors unless you want to show them
                         if field != 'DELETE':
                            messages.error(request, f"Medicine {i+1} - {field}")
            messages.error(request, 'Please correct the errors below.')
            keep_medicine_names(item_formset)
            prescription_form = PrescriptionForm()
            return render(request, 'prescriptions/prescription_type_form.html', {
                'form': prescription_form,
                'item_formset': item_formset,
                'consultation': consultation,
                'active_tab': 'special_prescription',
            })

    else: # GET Request
        # Redirecting to the dedicated form view for GET requests
        return redirect(reverse('prescriptions:special_prescription_form') + f'?consultation_id={consultation_id}')

@login_required
def prescription_list(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    # Fetch both regular and special prescriptions for the patient
    prescriptions = Prescription.objects.filter(patient=consultation.patient).order_by('-created_at')[:10] # Increased limit
    return render(request, 'prescriptions/prescriptions_list.html', {'prescriptions': prescriptions, 'consultation': consultation, 'active_tab': 'prescription_list'})

@login_required
def prescription_detail(request, pk):
    prescription = get_object_or_404(Prescription, pk=pk)
    # Ensure the detail page has access to the consultation for navigation
    consultation = prescription.consultation
    return render(request, 'prescriptions/prescription_detail.html', {'prescription': prescription, 'consultation': consultation})


# @login_required
# def print_prescription_html(request, pk):
#     """Render HTML view optimized for A5 printing"""
#     prescription = get_object_or_404(Prescription, pk=pk)
#     # Get query parameters, default to 'true' if not provided or invalid
#     show_date_str = request.GET.get('show_date', 'true').lower()
#     show_patient_name_str = request.GET.get('show_patient_name', 'true').lower()

#     show_date = show_date_str == 'true'
#     show_patient_name = show_patient_name_str == 'true'

#     context = {
#         'prescription_id': prescription.prescription_id,
#         'date': datetime.now().strftime("%d/%m/%Y") if show_date else None,
#         'show_date': show_date, # Pass boolean to template
#         'show_patient_name': show_patient_name, # Pass boolean to template
#         'patient_last_name': prescription.patient.last_name if show_patient_name else None,
#         'patient_first_name': prescription.patient.first_name if show_patient_name else None,
#         'patient_id': prescription.patient.id,
#         'patient_age': calculate_age(prescription.patient.date_of_birth),
#         'medications': [
#             {
#                 'name': item.medicine.Nom,
#                 'dosage': item.dosage,
#                 'form': dict(PrescriptionItem.MEDICINE_FORM_CHOICES).get(item.form, item.form),
#                 'frequency': dict(PrescriptionItem.FREQUENCY_CHOICES).get(item.frequency, item.frequency),
#                 'quantity': dict(PrescriptionItem.DURATION_UNIT_CHOICES).get(item.quantity, item.quantity),
#                 'instructions': item.instructions
#             }
#             for item in prescription.items.all()
#         ],
#         # *** ADD consultation_id to context ***
#         'consultation_id': prescription.consultation.id,
#     }

#     return render(request, 'prescriptions/prescription_print_a5.html', context)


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
            'dosage': item.dosage,
            'form': dict(PrescriptionItem.MEDICINE_FORM_CHOICES).get(item.form, item.form),
            'frequency': dict(PrescriptionItem.FREQUENCY_CHOICES).get(item.frequency, item.frequency),
            'quantity': dict(PrescriptionItem.DURATION_UNIT_CHOICES).get(item.quantity, item.quantity),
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
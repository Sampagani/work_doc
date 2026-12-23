from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import MedicalCertificate, OrientationLetter
from .forms import MedicalCertificateForm, OrientationLetterForm
from django.core.paginator import Paginator
from medical_records.models import Consultation, Patient
from django.conf import settings
from django.contrib import messages
from datetime import date


def calculate_age(birthdate):
    today = date.today()
    age = today.year - birthdate.year - ((today.month, today.day) < (birthdate.month, birthdate.day))
    return age

# Orientation Letter Views
@login_required
def orientation_letter_create(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    patient = consultation.patient
    medical_history = getattr(patient, 'medical_history', None)
    chief_complaint = consultation.chief_complaint

    atcds = ""
    if medical_history:
        atcds += f"Past Illnesses: {medical_history.past_illnesses or 'N/A'}\n"
        atcds += f"Surgeries: {medical_history.surgeries or 'N/A'}\n"
        atcds += f"Allergies: {medical_history.allergies or 'N/A'}\n"
    if chief_complaint:
        atcds += f"Chief Complaint: {chief_complaint or 'N/A'}\n"

    if request.method == 'POST':
        form = OrientationLetterForm(request.POST)
        if form.is_valid():
            letter = form.save(commit=False)
            letter.doctor = request.user
            letter.patient = patient
            letter.consultation = consultation
            letter.patient_age = calculate_age(patient.date_of_birth)
            letter.save()
            messages.success(request, "Referral letter created successfully!")
            return redirect('orientations:orientation_letter_print', pk=letter.pk)
        else:
            messages.error(request, "Please correct the errors in the form.")
    else:
        form = OrientationLetterForm(initial={
            'patient_age': calculate_age(patient.date_of_birth),
            'atcds': atcds,
        })

    return render(request, 'orientations/orientation_letter_form.html', {
        'form': form,
        'consultation': consultation,
        'patient': patient,
        'form_type': 'Create',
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
            form.save()
            messages.success(request, "Referral letter updated successfully!")
            return redirect('orientations:orientation_letter_print', pk=letter.pk)
        else:
            messages.error(request, "Please correct the errors in the form.")
    else:
        form = OrientationLetterForm(instance=letter)

    return render(request, 'orientations/orientation_letter_form.html', {
        'form': form,
        'letter': letter,
        'consultation': consultation,
        'patient': patient, # Ensure patient is passed for sidebar, though consultation.patient also works
        'form_type': 'Update',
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
        'active_tab': 'orientation_letters_list' # Match the list view's active tab
    })


@login_required
def orientation_letter_delete(request, pk):
    letter = get_object_or_404(OrientationLetter, pk=pk)
    patient_id = letter.patient.pk
    # Pass consultation for the back button in confirm delete template
    consultation = letter.consultation
    if request.method == 'POST':
        letter.delete()
        messages.success(request, "Referral letter deleted successfully!")
        return redirect('orientations:patient_orientation_letters', patient_id=patient_id)

    return render(request, 'orientations/orientation_letter_confirm_delete.html', {
        'letter': letter,
        'consultation': consultation, # For back button to consultation page
        'active_tab': 'orientation_letters_list'
        })


@login_required
def orientation_letter_print(request, pk):
    letter = get_object_or_404(OrientationLetter, pk=pk)
    chief_complaint = letter.consultation.chief_complaint

    context = {
        'letter': letter,
        'chief_complaint': chief_complaint,
        'hospital_name': settings.HOSPITAL_NAME,
        'hospital_address': settings.HOSPITAL_ADDRESS,
        'hospital_contact': settings.HOSPITAL_CONTACT,
        'consultation_id': letter.consultation.id, # For back button
        # 'active_tab': 'orientation', # Not strictly needed for print view
    }
    return render(request, 'orientations/orientation_letter_print.html', context)


@login_required
def patient_orientation_letters(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    # Get the latest consultation for this patient to provide context to the sidebar
    consultation = Consultation.objects.filter(patient=patient).order_by('-started_at').first()
    letters = OrientationLetter.objects.filter(patient=patient).order_by('-referral_date','-created_at')
    return render(request, 'orientations/patient_orientation_letters.html', {
        'patient': patient,
        'letters': letters,
        'consultation': consultation, # Pass for sidebar context
        'active_tab': 'orientation_letters_list'
    })


@login_required
def medical_certificate_create(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    patient = consultation.patient

    if request.method == 'POST':
        form = MedicalCertificateForm(request.POST)
        if form.is_valid():
            certificate = form.save(commit=False)
            certificate.doctor = request.user
            certificate.patient = patient
            certificate.consultation = consultation
            certificate.save()
            messages.success(request, "Medical certificate created successfully!")
            return redirect('orientations:patient_medical_certificates', patient_id=patient.pk)
        else:
            messages.error(request, "Please correct the errors in the form.")
    else:
        form = MedicalCertificateForm()

    return render(request, 'orientations/medical_certificate_form.html', {
        'form': form,
        'consultation': consultation,
        'patient': patient,
        'form_type': 'Create',
        'active_tab': 'certificate' # For sidebar active state
    })


@login_required
def medical_certificate_detail(request, pk):
    certificate = get_object_or_404(MedicalCertificate, pk=pk)
    consultation = certificate.consultation
    return render(request, 'orientations/medical_certificate_detail.html', {
        'certificate': certificate,
        'consultation': consultation, # For sidebar
        'active_tab': 'certificate_list' # Match the list view's active tab
        })

@login_required
def medical_certificate_update(request, pk):
    certificate = get_object_or_404(MedicalCertificate, pk=pk)
    consultation = certificate.consultation
    patient = consultation.patient
    if request.method == 'POST':
        form = MedicalCertificateForm(request.POST, instance=certificate)
        if form.is_valid():
            form.save()
            messages.success(request, "Medical certificate updated successfully!")
            return redirect('orientations:patient_medical_certificates', patient_id=patient.pk)
        else:
            messages.error(request, "Please correct the errors in the form.")
    else:
        form = MedicalCertificateForm(instance=certificate)

    return render(request, 'orientations/medical_certificate_form.html', {
        'form': form,
        'certificate': certificate,
        'consultation': consultation, # For sidebar
        'patient': patient, # For sidebar
        'form_type': 'Update',
        'active_tab': 'certificate' # For sidebar active state
    })

@login_required
def medical_certificate_delete(request, pk):
    certificate = get_object_or_404(MedicalCertificate, pk=pk)
    patient = certificate.patient
    # Pass consultation for the back button in confirm delete template
    consultation = certificate.consultation
    if request.method == 'POST':
        certificate.delete()
        messages.success(request, "Medical certificate deleted successfully!")
        return redirect('orientations:patient_medical_certificates', patient_id=patient.pk)

    return render(request, 'orientations/medical_certificate_confirm_delete.html', {
        'certificate': certificate,
        'consultation': consultation, # For back button
        'active_tab': 'certificate_list'
        })

@login_required
def medical_certificate_print(request, pk):
    certificate = get_object_or_404(MedicalCertificate, pk=pk)
    patient = certificate.patient
    patient_age = calculate_age(patient.date_of_birth)

    template_map = {
        'general': 'orientations/print/certificate_print_general.html',
        'sick_leave': 'orientations/print/certificate_print_sick_leave.html',
        'chronic_illness': 'orientations/print/certificate_print_chronic_illness.html',
        'good_heart': 'orientations/print/certificate_print_good_heart.html',
        'no_contraindication': 'orientations/print/certificate_print_no_contraindication.html',
        'return_work': 'orientations/print/certificate_print_return_work.html',
    }
    template_name = template_map.get(certificate.certificate_type, 'orientations/print/certificate_print_default.html')

    context = {
        'certificate': certificate,
        'patient_first_name': patient.first_name,
        'patient_last_name': patient.last_name,
        'patient_age': patient_age,
        'date': certificate.certificate_date,
        'show_date': True,
        'show_patient_name': True,
        'hospital_name': settings.HOSPITAL_NAME,
        'hospital_address': settings.HOSPITAL_ADDRESS,
        'hospital_contact': settings.HOSPITAL_CONTACT,
        'consultation_id': certificate.consultation.id, # For back button
        # 'active_tab': 'certificate', # Not strictly needed for print view
    }
    return render(request, template_name, context)

@login_required
def patient_medical_certificates(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    # Get the latest consultation for this patient to provide context to the sidebar
    consultation = Consultation.objects.filter(patient=patient).order_by('-started_at').first()
    certificates_list = MedicalCertificate.objects.filter(patient=patient).order_by('-certificate_date','-created_at')

    paginator = Paginator(certificates_list, 15)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'orientations/patient_medical_certificates.html', {
        'patient': patient,
        'certificates': page_obj,
        'consultation': consultation, # Pass for sidebar context
        'active_tab': 'certificate_list'
    })
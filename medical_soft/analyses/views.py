# analyses/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import AnalysesTest, MedicalTest, MedicalTestResult
from .forms import AnalysesTestForm, AnalysesTestResultsForm, MedicalTestResultForm
from medical_records.models import Consultation
from django.http import HttpResponse
from django.template.loader import render_to_string
# from weasyprint import HTML
from django.conf import settings
import os
import json
from django.forms import formset_factory


@login_required
def analyses_test_create(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    medical_tests = MedicalTest.objects.all().order_by('-en_premier', 'name_fr')

    if request.method == 'POST':
        form = AnalysesTestForm(request.POST)
        if form.is_valid():
            analyses_test = form.save(commit=False)
            analyses_test.doctor = request.user
            analyses_test.patient = consultation.patient
            analyses_test.consultation = consultation
            analyses_test.save()
            
            selected_tests = form.cleaned_data['medical_tests']
            for test in selected_tests:
                MedicalTestResult.objects.create(analyses_test=analyses_test, medical_test=test)
            
            messages.success(request, 'Analyses test created successfully!')
            return redirect('analyses:analyses_test_detail', pk=analyses_test.pk)
        else:
             messages.error(request, 'Please correct the errors below.')
    else:
        form = AnalysesTestForm()
    return render(request, 'analyses/analyses_test_form.html', {
        'form': form,
        'consultation': consultation,
        'form_type': 'Add',
        'active_tab': 'analyses',
        'medical_tests': medical_tests, # Pass all tests
    })

@login_required
def analyses_test_detail(request, pk):
    analyses_test = get_object_or_404(AnalysesTest, pk=pk)
    # *** ADDED consultation to context ***
    consultation = analyses_test.consultation 
    return render(request, 'analyses/analyses_test_detail.html', {
        'analyses_test': analyses_test,
        'consultation': consultation, # Pass the consultation object for the sidebar
        'active_tab': 'analyses_detail', # For sidebar active state
        'show_print_button': True
    })


@login_required
def print_analyses_test(request, pk):
    analyses_test = get_object_or_404(AnalysesTest, pk=pk)
    show_date = request.GET.get('show_date', 'true') == 'true'
    
    context = {
        'analyses_test': analyses_test,
        'show_date': show_date,
        'date': analyses_test.created_at.strftime("%d/%m/%Y"),
        'doctor_name': f"{analyses_test.doctor.first_name} {analyses_test.doctor.last_name}",
        'patient_last_name': analyses_test.patient.last_name,
        'patient_first_name': analyses_test.patient.first_name,
        'age': analyses_test.patient.age,
        'patient_id': analyses_test.patient.id,
        'test_results': analyses_test.test_results.all(),
        'hospital_name': settings.HOSPITAL_NAME,
        'hospital_address': settings.HOSPITAL_ADDRESS,
        'hospital_contact': settings.HOSPITAL_CONTACT
    }
    
    return render(request, 'analyses/analyses_test_print.html', context)

@login_required
def analyses_test_update_results(request, pk):
    analyses_test = get_object_or_404(AnalysesTest, pk=pk)
    # *** ADDED consultation to context ***
    consultation = analyses_test.consultation
    results = MedicalTestResult.objects.filter(analyses_test=analyses_test)
    
    if request.method == 'POST':
        forms = []
        all_valid = True
        for result in results:
            form_data = {
                'id': result.id,
                'test_result': request.POST.get(f'test_result_{result.id}')
            }
            form = MedicalTestResultForm(data=form_data, instance=result)
            if form.is_valid():
                forms.append(form)
            else:
                all_valid = False
                # Add errors to messages or pass invalid forms back
                for field, errors in form.errors.items():
                    for error in errors:
                        messages.error(request, f"Error for {result.medical_test.name_fr} ({field}): {error}")
            
        if all_valid:
            for form in forms:
                form.save()
            messages.success(request, 'Analyses test results updated successfully!')
            return redirect('analyses:analyses_test_detail', pk=analyses_test.pk)
        else:
            # If not all valid, re-render the form with errors.
            # We need to re-create the form instances with POST data to show errors
            error_forms = []
            for result in results:
                form_data = {
                    'id': result.id,
                    'test_result': request.POST.get(f'test_result_{result.id}')
                }
                # Create form with data to show errors, and instance for context
                error_forms.append(MedicalTestResultForm(data=form_data, instance=result))
            
            return render(request, 'analyses/analyses_test_results_form.html', {
                'analyses_test': analyses_test,
                'forms': error_forms, # Pass forms with errors
                'consultation': consultation, # Pass consultation for sidebar
                'active_tab': 'analyses_update' # For sidebar active state
            })
    else:
        forms = [MedicalTestResultForm(instance=result) for result in results]
    
    return render(request, 'analyses/analyses_test_results_form.html', {
        'analyses_test': analyses_test,
        'forms': forms,
        'consultation': consultation, # Pass consultation for sidebar
        'active_tab': 'analyses_update' # For sidebar active state
    })





@login_required
def patient_analyses_list(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    patient = consultation.patient
    analyses_tests = AnalysesTest.objects.filter(patient=patient).order_by('-created_at')
    return render(request, 'analyses/patient_analyses_list.html', {'analyses_tests': analyses_tests, 'patient': patient,'consultation': consultation, 'active_tab': 'analyses'})

@login_required
def analyses_test_delete(request, pk):
    analyses_test = get_object_or_404(AnalysesTest, pk=pk)
    consultation_id = analyses_test.consultation.id # Get consultation ID before deleting

    if request.method == 'POST':
        analyses_test.delete()
        messages.success(request, 'Analyses test deleted successfully!')
        # Redirect back to the patient's analyses list for the specific consultation
        return redirect('analyses:patient_analyses_list', consultation_id=consultation_id)
    # If not a POST request, it means someone tried to access the delete URL directly,
    # or the modal is being used, which handles the POST.
    # For direct access, we can redirect them or show an error.
    # For now, we'll just redirect to the list.
    return redirect('analyses:patient_analyses_list', consultation_id=consultation_id)

# riskcalculation/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .forms import Score2Form, Score2OPForm, Score2DiabetesForm
from medical_records.models import Consultation, Patient
from .risk_calculators import SCORE2_OP_ENABLED, calculate_score2, calculate_score2_op, calculate_score2_diabetes, get_risk_level_and_class, get_considerations
from datetime import date
from django.contrib import messages
from decimal import Decimal, InvalidOperation  # Import Decimal

def calculate_age(birthdate):
    """Calculates age based on birthdate."""
    today = date.today()
    age = today.year - birthdate.year - ((today.month, today.day) < (birthdate.month, birthdate.day))
    return age

# @login_required
# def calculate_score2_view(request, consultation_id): # <--- ENSURE THIS NAME IS CORRECT
#     consultation = get_object_or_404(Consultation, id=consultation_id)
#     patient = consultation.patient
#     age_patient = calculate_age(patient.date_of_birth) if patient.date_of_birth else None

#     initial_data = {
#         'age': age_patient if age_patient and 40 <= age_patient <= 69 else None, # Added check for age_patient not None
#         'sex': patient.gender if patient.gender else None,
#     }

#     form = Score2Form(initial=initial_data)
#     score2_risk = None
#     score2_level = None
#     score2_color_class = None
#     score2_considerations = None

#     if request.method == 'POST':
#         form = Score2Form(request.POST)
#         if form.is_valid():
#             try:
#                 age = form.cleaned_data['age']
#                 sex = form.cleaned_data['sex']
#                 total_cholesterol = form.cleaned_data['total_cholesterol']
#                 hdl = form.cleaned_data['hdl']
#                 sbp = form.cleaned_data['sbp']
#                 smoker = form.cleaned_data['smoker']
#                 region = form.cleaned_data['region']
#                 smoking_val = 1 if smoker else 0

#                 score2_risk = calculate_score2(age, sex, smoking_val, sbp, total_cholesterol, hdl, region)
#                 has_diabetes = False
#                 score2_level, score2_color_class = get_risk_level_and_class(score2_risk, age, has_diabetes, 'score2')
#                 score2_considerations = get_considerations('score2', score2_risk)

#             except ValueError as e:
#                 messages.error(request, str(e))
#             except Exception as e:
#                 messages.error(request, f"An unexpected error occurred: {str(e)}")
#         else:
#             # Add form errors to messages if form is invalid
#             for field, errors in form.errors.items():
#                 for error in errors:
#                     messages.error(request, f"{form.fields[field].label}: {error}")


#     context = {
#         'form': form,
#         'consultation': consultation,
#         'active_tab': 'score2',
#         'age_patient': age_patient,
#         'score2_risk': score2_risk,
#         'score2_level': score2_level,
#         'score2_color_class': score2_color_class,
#         'score2_considerations': score2_considerations,
#     }
#     return render(request, 'riskcalculation/calculate_score2.html', context)

# riskcalculation/views.py

# ... (imports and calculate_age function remain the same) ...

@login_required
def calculate_score2_view(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    patient = consultation.patient
    age_patient = calculate_age(patient.date_of_birth) if patient.date_of_birth else None

    initial_data = {
        'age': age_patient if age_patient and 40 <= age_patient <= 69 else None,
        'sex': patient.gender if patient.gender else None,
    }

    # Initialize result variables to None
    score2_risk = None
    score2_level = None
    score2_color_class = None
    score2_considerations = None
    form = Score2Form(initial=initial_data) # Initialize form for GET request

    if request.method == 'POST':
        form = Score2Form(request.POST) # Re-bind form with POST data
        print(f"[SCORE2_VIEW] POST data: {request.POST}")
        if form.is_valid():
            print("[SCORE2_VIEW] Form is valid.")
            try:
                age = form.cleaned_data['age']
                sex = form.cleaned_data['sex']
                total_cholesterol = form.cleaned_data['total_cholesterol']
                hdl_cholesterol = form.cleaned_data['hdl'] # Corrected variable name
                sbp = form.cleaned_data['sbp']
                smoker = form.cleaned_data['smoker']
                region = form.cleaned_data['region']
                smoking_val = 1 if smoker else 0

                print(f"[SCORE2_VIEW] Calculating with: age={age}, sex={sex}, smoker={smoking_val}, sbp={sbp}, tc={total_cholesterol}, hdl={hdl_cholesterol}, region={region}")
                
                score2_risk = calculate_score2(age, sex, smoking_val, sbp, total_cholesterol, hdl_cholesterol, region)
                print(f"[SCORE2_VIEW] Calculated risk: {score2_risk}")

                if score2_risk is not None:
                    has_diabetes = False
                    score2_level, score2_color_class = get_risk_level_and_class(score2_risk, age, has_diabetes, 'score2')
                    score2_considerations = get_considerations('score2', score2_level)
                    # messages.success(request, f"SCORE2 risk calculated: {score2_risk}%") # Message is good
                else:
                    messages.warning(request, "SCORE2 calculation did not produce a risk value.")

            except ValueError as e:
                print(f"[SCORE2_VIEW] ValueError during calculation: {e}")
                messages.error(request, str(e))
            except Exception as e:
                print(f"[SCORE2_VIEW] Unexpected error during calculation: {e}, type: {type(e)}")
                messages.error(request, f"An unexpected error occurred: {str(e)}")
        else:
            print("[SCORE2_VIEW] Form is NOT valid.")
            print(f"[SCORE2_VIEW] Form errors: {form.errors.as_json()}")
            for field, errors_list in form.errors.items():
                for error_item in errors_list:
                    field_label = form.fields.get(field).label if form.fields.get(field) else field
                    messages.error(request, f"{field_label}: {error_item}")
            # messages.warning(request, "Please correct the errors in the form and ensure all required fields are filled.")
    # else: # This was for GET request, form already initialized above
    #     form = Score2Form(initial=initial_data)

    context = {
        'form': form, # Pass the form (either initial or with POST data and errors)
        'consultation': consultation,
        'active_tab': 'score2',
        'age_patient': age_patient,
        'score2_risk': score2_risk, # This will be None on GET or if calculation fails
        'score2_level': score2_level,
        'score2_color_class': score2_color_class,
        'score2_considerations': score2_considerations,
    }
    # THIS IS THE KEY: Always render the same template
    return render(request, 'riskcalculation/calculate_score2.html', context)

# ... (calculate_score2_op_view and calculate_score2_diabetes_view remain the same) ...

@login_required
def calculate_score2_op_view(request, consultation_id):
    """Calculates SCORE2-OP risk."""
    consultation = get_object_or_404(Consultation, id=consultation_id)
    if not SCORE2_OP_ENABLED:
        return render(request, 'riskcalculation/calculate_score2_op.html', {
            'consultation': consultation,
            'active_tab': 'score2_op',
            'calculator_disabled': True,
        })

    patient = consultation.patient
    age_patient = calculate_age(patient.date_of_birth) if patient.date_of_birth else None

    initial_data = {
        'age': age_patient if age_patient >= 70 else None,
        'sex': patient.gender if patient.gender else None,
    }
    form = Score2OPForm(initial=initial_data)
    score2_op_risk = None
    score2_op_level = None
    score2_op_color_class = None
    score2_op_considerations = None

    if request.method == 'POST':
        form = Score2OPForm(request.POST)
        if form.is_valid():
            try:
                age = form.cleaned_data['age']
                sex = form.cleaned_data['sex']
                sbp = form.cleaned_data['sbp']
                smoker = form.cleaned_data['smoker']
                region = form.cleaned_data['region']
                smoking = 1 if smoker else 0  # Convert boolean to integer

                score2_op_risk = calculate_score2_op(age, sex, smoking, sbp, region)
                has_diabetes = False  # SCORE2-OP doesn't consider diabetes
                score2_op_level, score2_op_color_class = get_risk_level_and_class(score2_op_risk, age, has_diabetes, 'score2_op')
                score2_op_considerations = get_considerations('score2_op', score2_op_level)

            except ValueError as e:
                messages.error(request, str(e))
            except Exception as e:
                messages.error(request, f"An unexpected error occurred: {str(e)}")

    context = {
        'form': form,
        'consultation': consultation,
        'active_tab': 'score2_op',
        'age_patient': age_patient,
        'score2_op_risk': score2_op_risk,
        'score2_op_level': score2_op_level,
        'score2_op_color_class': score2_op_color_class,
        'score2_op_considerations': score2_op_considerations,
    }
    return render(request, 'riskcalculation/calculate_score2_op.html', context)


@login_required
def calculate_score2_diabetes_view(request, consultation_id):
    """Calculates SCORE2-Diabetes risk."""
    consultation = get_object_or_404(Consultation, id=consultation_id)
    patient = consultation.patient
    age_patient = calculate_age(patient.date_of_birth) if patient.date_of_birth else None

    initial_data = {
        'age': age_patient if 40 <= age_patient <= 69 else None,
        'sex': patient.gender if patient.gender else None,
    }
    form = Score2DiabetesForm(initial=initial_data)
    score2_diabetes_risk = None
    score2_diabetes_level = None
    score2_diabetes_color_class = None
    score2_diabetes_considerations = None

    if request.method == 'POST':
        form = Score2DiabetesForm(request.POST)
        if form.is_valid():
            try:
                age = form.cleaned_data['age']
                sex = form.cleaned_data['sex']
                total_cholesterol = form.cleaned_data['total_cholesterol']
                hdl = form.cleaned_data['hdl']
                sbp = form.cleaned_data['sbp']
                smoker = form.cleaned_data['smoker']
                region = form.cleaned_data['region']
                diabetes_age = form.cleaned_data['diabetes_age']
                hba1c = form.cleaned_data['hba1c']
                egfr = form.cleaned_data['egfr']
                smoking = 1 if smoker else 0  # Convert boolean to integer

                score2_diabetes_risk = calculate_score2_diabetes(age, diabetes_age, sex, smoking, sbp, total_cholesterol, hdl, hba1c, egfr, region)
                has_diabetes = True
                score2_diabetes_level, score2_diabetes_color_class = get_risk_level_and_class(score2_diabetes_risk, age, has_diabetes, 'score2_diabetes')
                score2_diabetes_considerations = get_considerations('score2_diabetes', score2_diabetes_level)

            except ValueError as e:
                messages.error(request, str(e))
            except Exception as e:
                messages.error(request, f"An unexpected error occurred: {str(e)}")

    context = {
        'form': form,
        'consultation': consultation,
        'active_tab': 'score2_diabetes',
        'age_patient': age_patient,
        'score2_diabetes_risk': score2_diabetes_risk,
        'score2_diabetes_level': score2_diabetes_level,
        'score2_diabetes_color_class': score2_diabetes_color_class,
        'score2_diabetes_considerations': score2_diabetes_considerations,
    }
    return render(request, 'riskcalculation/calculate_score2_diabetes.html', context)
"""Calculs de risque : mêmes étapes pour tous, chaque résultat est gardé dans le dossier."""
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from analyses.services import ckd_epi_2021, egfr_stage
from medical_records.models import Consultation

from .forms import Cha2ds2VascForm, EgfrForm, HasBledForm, Score2DiabetesForm, Score2Form
from .models import RiskAssessment
from .risk_calculators import (
    calculate_score2, calculate_score2_diabetes, cha2ds2_vasc, get_considerations, has_bled, risk_level)
from .services import prefill

LEVEL_COLORS = {'Très élevé': 'danger', 'Élevé': 'warning', 'Modéré': 'info'}


def _score2_risk(kind, data):
    common = {name: data[name] for name in ('age', 'sex', 'sbp', 'total_cholesterol', 'region')}
    if kind == 'score2':
        return calculate_score2(smoking=int(data['smoker']), hdl_cholesterol=data['hdl'], **common)
    return calculate_score2_diabetes(
        smoking=int(data['smoker']), hdl_cholesterol=data['hdl'], age_diabetes=data['diabetes_age'],
        a1c=data['hba1c'], egfr=data['egfr'], **common)


def _simulate(kind, data, risk):
    """[(changement, risque), …] : même personne, un facteur à la fois, puis les deux."""
    changes, target = [], data.get('target_sbp')
    if data['smoker']:
        changes.append(("Sans tabac", {'smoker': False}))
    if target and target < data['sbp']:
        changes.append((f"Tension à {target} mmHg", {'sbp': target}))
    if len(changes) == 2:
        changes.append(("Sans tabac et tension à " + f"{target} mmHg", {'smoker': False, 'sbp': target}))
    return [{'label': label, 'risk': _score2_risk(kind, {**data, **change})} for label, change in changes]


def _score2(kind, data):
    risk = _score2_risk(kind, data)
    level = risk_level(risk, data['age'], kind)
    return {'result': risk, 'level': level, 'considerations': get_considerations(kind, level),
            'simulations': _simulate(kind, data, risk)}


def _cha2ds2_vasc(kind, data):
    score, without_sex = cha2ds2_vasc(**data)
    advice = ("anticoagulation recommandée" if without_sex >= 2 else
              "anticoagulation à envisager" if without_sex == 1 else "risque faible, pas d'anticoagulation pour ce seul score")
    return {'result': score, 'level': f"CHA₂DS₂-VA {without_sex}", 'considerations': [
        f"CHA₂DS₂-VA (sans le sexe, ESC 2024) : {without_sex}. {advice[0].upper()}{advice[1:]}, "
        "en l'absence de contre-indication."]}


def _has_bled(kind, data):
    score = has_bled(**data)
    return {'result': score, 'level': "Risque élevé de saignement" if score >= 3 else "Risque non élevé",
            'color': 'danger' if score >= 3 else 'success', 'considerations': [
                "Un score de 3 ou plus demande un suivi rapproché et la correction des facteurs modifiables. "
                "À lui seul, il n'interdit pas l'anticoagulation."]}


def _egfr(kind, data):
    divisor = {'mg/dL': 1, 'mg/L': 10, 'µmol/L': 88.42}[data['unit']]
    value = round(ckd_epi_2021(float(data['creatinine']) / divisor, data['age'], data['sex']))
    stage = egfr_stage(value)
    return {'result': value, 'level': stage, 'color': 'danger' if value < 30 else 'warning' if value < 60 else 'success',
            'considerations': [
                f"Stade {stage}. Une maladie rénale chronique se confirme sur plus de 3 mois.",
                "Formule faite pour une créatinine stable : elle ne convient pas à une insuffisance rénale aiguë, "
                "à la grossesse ou à une masse musculaire très inhabituelle."]}


CALCULATORS = {
    'score2': {
        'title': 'SCORE2', 'form': Score2Form, 'compute': _score2, 'ages': (40, 69),
        'lead': "Risque d'accident cardiovasculaire à 10 ans", 'suffix': ' %',
        'source': "SCORE2, Eur Heart J 2021;42:2439. Niveaux : ESC 2021.", 'doi': '10.1093/eurheartj/ehab309'},
    'score2_diabetes': {
        'title': 'SCORE2-Diabetes', 'form': Score2DiabetesForm, 'compute': _score2, 'ages': (40, 69),
        'lead': "Risque d'accident cardiovasculaire à 10 ans, diabète de type 2", 'suffix': ' %',
        'source': "SCORE2-Diabetes, Eur Heart J 2023;44:2544. Niveaux : ESC 2023.", 'doi': '10.1093/eurheartj/ehad260'},
    'cha2ds2_vasc': {
        'title': 'CHA₂DS₂-VASc', 'form': Cha2ds2VascForm, 'compute': _cha2ds2_vasc, 'ages': (18, 120),
        'lead': "Risque d'AVC dans la fibrillation atriale", 'suffix': ' sur 9',
        'source': "Lip, Chest 2010;137:263. Seuils : ESC 2024.", 'doi': '10.1378/chest.09-1584'},
    'has_bled': {
        'title': 'HAS-BLED', 'form': HasBledForm, 'compute': _has_bled, 'ages': (18, 120),
        'lead': "Risque de saignement sous anticoagulant", 'suffix': ' sur 9',
        'source': "Pisters, Chest 2010;138:1093.", 'doi': '10.1378/chest.10-0134'},
    'egfr': {
        'title': 'DFG estimé', 'form': EgfrForm, 'compute': _egfr, 'ages': (18, 120),
        'lead': "Fonction rénale, équation CKD-EPI 2021", 'suffix': ' mL/min/1,73 m²',
        'source': "Inker, N Engl J Med 2021;385:1737 (créatinine, sans origine ethnique).", 'doi': '10.1056/NEJMoa2102953'},
}


def _save(user, consultation, kind, data, outcome):
    """Garde le résultat, sauf s'il vient d'être enregistré à l'identique (double clic, page renvoyée)."""
    inputs = {name: float(value) if isinstance(value, Decimal) else value for name, value in data.items()
              if name != 'target_sbp'}
    result = Decimal(str(outcome['result']))
    last = consultation.patient.risk_assessments.filter(kind=kind).first()
    if (last and last.inputs == inputs and last.consultation_id == consultation.pk
            and timezone.localdate(last.created_at) == timezone.localdate()):
        return False
    RiskAssessment.objects.create(
        patient=consultation.patient, consultation=consultation, author=user, kind=kind,
        result=result, level=outcome['level'], inputs=inputs)
    return True


def _calculator(request, consultation_id, kind):
    consultation = get_object_or_404(Consultation.objects.select_related('patient'), id=consultation_id)
    patient, calculator = consultation.patient, CALCULATORS[kind]
    initial, notes, warnings = prefill(kind, patient, request.user)
    form, outcome, saved = calculator['form'](request.POST if request.method == 'POST' else None, initial=initial), None, False
    if request.method == 'POST' and form.is_valid():
        outcome = calculator['compute'](kind, form.cleaned_data)
        outcome.setdefault('color', LEVEL_COLORS.get(outcome['level'], 'success'))
        saved = _save(request.user, consultation, kind, form.cleaned_data, outcome)

    history = list(patient.risk_assessments.filter(kind=kind).select_related('author'))
    low, high = calculator['ages']
    age = initial.get('age')
    return render(request, 'riskcalculation/calculator.html', {
        'consultation': consultation,
        'patient': patient,
        'calculator': calculator,
        'active_tab': kind,
        'form': form,
        'notes': notes,
        'warnings': warnings,
        'age': age,
        'out_of_range': age is not None and not low <= age <= high,
        'ages': (low, high),
        'outcome': outcome,
        'saved': saved,
        'history': history,
        'chart': [{'name': calculator['title'], 'unit': calculator['suffix'].strip(), 'low': None, 'high': None,
                   'labels': [f"{timezone.localtime(item.created_at):%d/%m/%y}" for item in reversed(history)],
                   'values': [float(item.result) for item in reversed(history)]}] if len(history) > 1 else [],
    })


@login_required
def calculate_score2_view(request, consultation_id):
    return _calculator(request, consultation_id, 'score2')


@login_required
def calculate_score2_diabetes_view(request, consultation_id):
    return _calculator(request, consultation_id, 'score2_diabetes')


@login_required
def cha2ds2_vasc_view(request, consultation_id):
    return _calculator(request, consultation_id, 'cha2ds2_vasc')


@login_required
def has_bled_view(request, consultation_id):
    return _calculator(request, consultation_id, 'has_bled')


@login_required
def egfr_view(request, consultation_id):
    return _calculator(request, consultation_id, 'egfr')


@login_required
def calculate_score2_op_view(request, consultation_id):
    """Désactivé tant que les coefficients de la publication (doi:10.1093/eurheartj/ehab312) ne sont pas vérifiés."""
    return render(request, 'riskcalculation/calculate_score2_op.html', {
        'consultation': get_object_or_404(Consultation, id=consultation_id), 'active_tab': 'score2_op'})


@login_required
@require_POST
def assessment_delete(request, assessment_id):
    assessment = get_object_or_404(RiskAssessment, pk=assessment_id)
    names = {'score2': 'calculate_score2', 'score2_diabetes': 'calculate_score2_diabetes'}
    assessment.delete()
    messages.success(request, "Calcul supprimé du dossier.")
    return redirect('riskcalculation:' + names.get(assessment.kind, assessment.kind),
                    consultation_id=assessment.consultation_id)

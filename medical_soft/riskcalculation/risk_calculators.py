# riskcalculation/risk_calculators.py
import math
from decimal import Decimal # Import Decimal if you need to work with it, but we'll convert to float

def calculate_score2(age, sex, smoking, sbp, total_cholesterol, hdl_cholesterol, region):
    """
    Calculate the SCORE2 10-year CVD risk based on given input parameters.
    """
    # --- CONVERT DECIMAL INPUTS TO FLOAT ---
    total_cholesterol = float(total_cholesterol)
    hdl_cholesterol = float(hdl_cholesterol)
    # --- END CONVERSION ---

    # Define model coefficients
    coefficients = {
        'male': {
            'age': 0.3742, 'smoking': 0.6012, 'sbp': 0.2777,
            'diabetes': 0.6457, 'total_cholesterol': 0.1458, 'hdl_cholesterol': -0.2698,
            'smoking_age_interaction': -0.0755, 'sbp_age_interaction': -0.0255,
            'total_cholesterol_age_interaction': -0.0281, 'hdl_cholesterol_age_interaction': 0.0426,
            'diabetes_age_interaction': -0.0983, 'baseline_survival': 0.9605
        },
        'female': {
            'age': 0.4648, 'smoking': 0.7744, 'sbp': 0.3131,
            'diabetes': 0.8096, 'total_cholesterol': 0.1002, 'hdl_cholesterol': -0.2606,
            'smoking_age_interaction': -0.1088, 'sbp_age_interaction': -0.0277,
            'total_cholesterol_age_interaction': -0.0226, 'hdl_cholesterol_age_interaction': 0.0613,
            'diabetes_age_interaction': -0.1272, 'baseline_survival': 0.9776
        }
    }

    # Define regional scaling factors
    scaling_factors = {
        'low': {'male': (-0.5699, 0.7476), 'female': (-0.7380, 0.7019)},
        'moderate': {'male': (-0.1565, 0.8009), 'female': (-0.3143, 0.7701)},
        'high': {'male': (0.3207, 0.9360), 'female': (0.5710, 0.9369)},
        'very_high': {'male': (0.5836, 0.8294), 'female': (0.9412, 0.8329)}
    }

    sex = sex.lower()
    if sex not in ['male', 'female'] or region not in scaling_factors:
        raise ValueError("Sexe ou région invalide")

    # Centering transformations
    cage = (age - 60) / 5
    csbp = (sbp - 120) / 20
    ctchol = (total_cholesterol - 6) / 1 # Now total_cholesterol is float
    chdl = (hdl_cholesterol - 1.3) / 0.5 # Now hdl_cholesterol is float

    # Compute the linear predictor
    coeff = coefficients[sex]
    LP = (
        coeff['age'] * cage + coeff['smoking'] * smoking + coeff['sbp'] * csbp +
        coeff['diabetes'] * 0 + coeff['total_cholesterol'] * ctchol + coeff['hdl_cholesterol'] * chdl +
        coeff['smoking_age_interaction'] * cage * smoking +
        coeff['sbp_age_interaction'] * cage * csbp +
        coeff['total_cholesterol_age_interaction'] * cage * ctchol +
        coeff['hdl_cholesterol_age_interaction'] * cage * chdl +
        coeff['diabetes_age_interaction'] * cage * 0
    )

    # Compute uncalibrated risk
    baseline_survival = coeff['baseline_survival']
    # Ensure LP is not too large to cause math.exp overflow
    try:
        exp_lp = math.exp(LP)
    except OverflowError:
        # Handle overflow, e.g., by capping LP or returning a max risk
        # For now, let's re-raise or return a specific error/value
        raise ValueError("Valeurs hors des limites du calcul.")


    uncalibrated_risk = 1 - (baseline_survival ** exp_lp)

    # Apply regional calibration
    # Ensure uncalibrated_risk is within (0, 1) to avoid math domain errors with log
    if not (0 < uncalibrated_risk < 1):
        # Handle edge cases: if risk is 0 or 1, log will fail.
        # This might indicate extreme input values or issues with the model formula at boundaries.
        # For SCORE2, risk values are typically within (0,1) but not exactly 0 or 1.
        # If uncalibrated_risk is 0, calibrated risk should also be 0.
        # If uncalibrated_risk is 1 (or very close to 1), calibrated risk should also be 1 (or very close).
        if uncalibrated_risk <= 0: return 0.0
        if uncalibrated_risk >= 1: return 100.0 # or 99.99 to be safe with further logs if any

    scale1, scale2 = scaling_factors[region][sex]
    try:
        ln_ln_term = math.log(-math.log(1 - uncalibrated_risk))
        calibrated_risk = 1 - math.exp(-math.exp(scale1 + scale2 * ln_ln_term))
    except ValueError as e:
        # This could happen if (1 - uncalibrated_risk) is <= 0 or -math.log(...) is <=0
        # Decide on a fallback: e.g., return uncalibrated risk or a specific error indicator
        return round(uncalibrated_risk * 100, 2) # Fallback to uncalibrated if calibration math fails


    return round(calibrated_risk * 100, 2)  # Return as percentage

def calculate_score2_diabetes(age, age_diabetes, sex, smoking, sbp, total_cholesterol, hdl_cholesterol, a1c, egfr, region):
    """
    Calculate the SCORE2-Diabetes 10-year CVD risk based on given input parameters.
    """
    # Convert Decimal values to float
    total_cholesterol = float(total_cholesterol)
    hdl_cholesterol = float(hdl_cholesterol)
    a1c = float(a1c)
    # No need to convert egfr if it's already an int from the form
    # age = int(age)
    # age_diabetes = int(age_diabetes)
    # sbp = int(sbp)


    # Define model coefficients
    coefficients = {
        'male': {
            'age': 0.5368, 'smoking': 0.4774, 'sbp': 0.1322,
            'diabetes': 0.6457, 'total_cholesterol': 0.1102, 'hdl_cholesterol': -0.1087,
            'smoking_age_interaction': -0.0672, 'sbp_age_interaction': -0.0268,
            'diabetes_age_interaction': -0.0983, 'total_cholesterol_age_interaction': -0.0181,
            'hdl_cholesterol_age_interaction': 0.0095, 'age_diabetes_interaction': -0.0998,
            'a1c': 0.0955, 'egfr': -0.0591, 'egfr2': 0.0058,
            'a1c_age_interaction': -0.0134, 'egfr_age_interaction': 0.0115,
            'baseline_survival': 0.9605
        },
        'female': {
            'age': 0.6624, 'smoking': 0.6139, 'sbp': 0.1421,
            'diabetes': 0.8096, 'total_cholesterol': 0.1127, 'hdl_cholesterol': -0.1568,
            'smoking_age_interaction': -0.1122, 'sbp_age_interaction': -0.0167,
            'diabetes_age_interaction': -0.1272, 'total_cholesterol_age_interaction': -0.0200,
            'hdl_cholesterol_age_interaction': 0.0186, 'age_diabetes_interaction': -0.1180,
            'a1c': 0.1173, 'egfr': -0.0640, 'egfr2': 0.0062,
            'a1c_age_interaction': -0.0196, 'egfr_age_interaction': 0.0169,
            'baseline_survival': 0.9776
        }
    }

    # Define regional scaling factors
    scaling_factors = {
        'low': {'male': (-0.5699, 0.7476), 'female': (-0.7380, 0.7019)},
        'moderate': {'male': (-0.1565, 0.8009), 'female': (-0.3143, 0.7701)},
        'high': {'male': (0.3207, 0.9360), 'female': (0.5710, 0.9369)},
        'very_high': {'male': (0.5836, 0.8294), 'female': (0.9412, 0.8329)}
    }

    sex = sex.lower()
    if sex not in ['male', 'female'] or region not in scaling_factors:
        raise ValueError("Sexe ou région invalide")

    # Centering transformations
    cage = (age - 60) / 5
    csbp = (sbp - 120) / 20
    ctchol = total_cholesterol - 6
    chdl = (hdl_cholesterol - 1.3) / 0.5
    ca1c = (a1c - 31) / 9.34
    
    # Ensure egfr > 0 for math.log
    if egfr <= 0:
        raise ValueError("Le DFG estimé doit être supérieur à 0.")
    cegfr = (math.log(egfr) - 4.5) / 0.15
    
    cegfr2 = cegfr ** 2
    cagediab = 1 * ((age_diabetes - 50) / 5)

    # Compute the linear predictor
    coeff = coefficients[sex]
    LP = (
        coeff['age'] * cage + coeff['smoking'] * smoking + coeff['sbp'] * csbp +
        coeff['diabetes'] * 1 + coeff['total_cholesterol'] * ctchol + coeff['hdl_cholesterol'] * chdl +
        coeff['smoking_age_interaction'] * smoking * cage +
        coeff['sbp_age_interaction'] * csbp * cage +
        coeff['diabetes_age_interaction'] * 1 * cage +
        coeff['total_cholesterol_age_interaction'] * ctchol * cage +
        coeff['hdl_cholesterol_age_interaction'] * chdl * cage +
        coeff['age_diabetes_interaction'] * cagediab +
        coeff['a1c'] * ca1c + coeff['egfr'] * cegfr + coeff['egfr2'] * cegfr2 +
        coeff['a1c_age_interaction'] * ca1c * cage +
        coeff['egfr_age_interaction'] * cegfr * cage
    )

    # Compute uncalibrated risk
    baseline_survival = coeff['baseline_survival']
    try:
        exp_lp = math.exp(LP)
    except OverflowError:
        raise ValueError("Valeurs hors des limites du calcul.")

    uncalibrated_risk = 1 - (baseline_survival ** exp_lp)

    # Apply regional calibration
    if not (0 < uncalibrated_risk < 1):
        if uncalibrated_risk <= 0: return 0.0
        if uncalibrated_risk >= 1: return 100.0

    scale1, scale2 = scaling_factors[region][sex]
    try:
        ln_ln_term = math.log(-math.log(1 - uncalibrated_risk))
        calibrated_risk = 1 - math.exp(-math.exp(scale1 + scale2 * ln_ln_term))
    except ValueError as e:
        return round(uncalibrated_risk * 100, 2)


    return round(calibrated_risk * 100, 2)  # Return as percentage

def get_considerations(risk_type, level):
    """Phrase d'aide qui correspond au niveau affiché."""
    texts = {
        'score2': {
            'Très élevé': "Risque très élevé : traitement hypolipémiant intensif recommandé.",
            'Élevé': "Risque élevé : envisager un traitement hypolipémiant.",
            'Faible à modéré': "Risque faible à modéré : mesures hygiéno-diététiques recommandées.",
        },
        'score2_diabetes': {
            'Très élevé': "Risque très élevé : contrôle intensif de la glycémie et des facteurs de risque.",
            'Élevé': "Risque élevé : intensifier la prise en charge des facteurs de risque ; envisager un iSGLT2 ou un aGLP-1.",
            'Modéré': "Risque modéré : prise en charge habituelle du diabète et des facteurs de risque.",
            'Faible': "Risque faible : prise en charge habituelle du diabète.",
        },
    }
    text = texts.get(risk_type, {}).get(level)
    return [text] if text else []


def risk_level(risk, age, risk_type):
    """Niveau de risque : ESC 2021 pour SCORE2 (seuils selon l'âge), ESC 2023 pour SCORE2-Diabetes."""
    if risk_type == 'score2_diabetes':
        for limit, level in ((20, 'Très élevé'), (10, 'Élevé'), (5, 'Modéré')):
            if risk >= limit:
                return level
        return 'Faible'
    high, very_high = (2.5, 7.5) if age < 50 else (5, 10)
    return 'Très élevé' if risk >= very_high else 'Élevé' if risk >= high else 'Faible à modéré'


CHA2DS2_VASC_POINTS = [
    ('heart_failure', 1), ('hypertension', 1), ('diabetes', 1), ('stroke', 2), ('vascular', 1)]


def cha2ds2_vasc(age, sex, **factors):
    """(CHA₂DS₂-VASc, CHA₂DS₂-VA). Le second, sans le sexe, est celui de l'ESC 2024."""
    score = sum(points for name, points in CHA2DS2_VASC_POINTS if factors.get(name))
    score += 2 if age >= 75 else 1 if age >= 65 else 0
    return score + (sex == 'female'), score


HAS_BLED_FACTORS = [
    'uncontrolled_bp', 'kidney', 'liver', 'stroke', 'bleeding', 'labile_inr', 'elderly', 'drugs', 'alcohol']


def has_bled(**factors):
    return sum(bool(factors.get(name)) for name in HAS_BLED_FACTORS)

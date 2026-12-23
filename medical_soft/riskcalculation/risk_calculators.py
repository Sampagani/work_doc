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
        raise ValueError("Invalid sex or region specified")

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
        raise ValueError("Linear predictor too large, potential overflow in risk calculation.")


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
        print(f"Math domain error during calibration: uncalibrated_risk={uncalibrated_risk}, error={e}")
        # Decide on a fallback: e.g., return uncalibrated risk or a specific error indicator
        return round(uncalibrated_risk * 100, 2) # Fallback to uncalibrated if calibration math fails


    return round(calibrated_risk * 100, 2)  # Return as percentage

# SCORE2-OP est désactivé : ses coefficients de région donnent des résultats
# incohérents (risque plus haut en région « high » que « very high »).
# Ne passer à True qu'après les avoir remplacés par ceux de la publication
# (doi:10.1093/eurheartj/ehab312) et fait valider les résultats par un médecin.
SCORE2_OP_ENABLED = False


def calculate_score2_op(age, sex, smoking, sbp, region):
    """
    Calculate the SCORE2-OP 10-year CVD risk based on given input parameters.
    """
    # No DecimalFields in Score2OPForm by default, so no explicit conversion needed here
    # unless sbp or age could come as Decimal from somewhere else.
    # For safety, you could add:
    # age = int(age)
    # sbp = int(sbp)

    # Define model coefficients
    coefficients = {
        'male': {
            'age': 0.0634, 'smoking': 0.3524, 'sbp': 0.0094,
            'diabetes': 0.4245, 'total_cholesterol': 0.0850, 'hdl_cholesterol': -0.3564,
            'smoking_age_interaction': -0.0247, 'sbp_age_interaction': -0.0005,
            'total_cholesterol_age_interaction': 0.0073, 'hdl_cholesterol_age_interaction': 0.0091,
            'diabetes_age_interaction': -0.0174, 'baseline_survival': 0.7576, 'mean_LP': 0.0929
        },
        'female': {
            'age': 0.0789, 'smoking': 0.4921, 'sbp': 0.0102,
            'diabetes': 0.6010, 'total_cholesterol': 0.0605, 'hdl_cholesterol': -0.3040,
            'smoking_age_interaction': -0.0255, 'sbp_age_interaction': -0.0004,
            'total_cholesterol_age_interaction': -0.0009, 'hdl_cholesterol_age_interaction': 0.0154,
            'diabetes_age_interaction': -0.0107, 'baseline_survival': 0.8082, 'mean_LP': 0.229
        }
    }

    # Define regional scaling factors
    scaling_factors = {
        'low': {'male': (-0.61, 0.89), 'female': (-0.85, 0.82)},
        'moderate': {'male': (0.01, 1.25), 'female': (-0.1, 1.1)},
        'high': {'male': (0.08, 0.15), 'female': (0.38, 1.09)},
        'very_high': {'male': (0.05, 0.7), 'female': (0.38, 0.69)}
    }

    sex = sex.lower()
    if sex not in ['male', 'female'] or region not in scaling_factors:
        raise ValueError("Invalid sex or region specified")

    # Centering transformations
    cage = age - 73
    csbp = sbp - 150
    ctchol = 0 # Not used in SCORE2-OP direct inputs
    chdl = 0   # Not used in SCORE2-OP direct inputs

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
    mean_LP = coeff['mean_LP']
    try:
        exp_lp_mean_lp = math.exp(LP - mean_LP)
    except OverflowError:
        raise ValueError("Linear predictor too large for SCORE2-OP, potential overflow.")
    
    uncalibrated_risk = 1 - (baseline_survival ** exp_lp_mean_lp)

    # Apply regional calibration
    if not (0 < uncalibrated_risk < 1):
        if uncalibrated_risk <= 0: return 0.0
        if uncalibrated_risk >= 1: return 100.0

    scale1, scale2 = scaling_factors[region][sex]
    try:
        ln_ln_term = math.log(-math.log(1 - uncalibrated_risk))
        calibrated_risk = 1 - math.exp(-math.exp(scale1 + scale2 * ln_ln_term))
    except ValueError as e:
        print(f"Math domain error during SCORE2-OP calibration: uncalibrated_risk={uncalibrated_risk}, error={e}")
        return round(uncalibrated_risk * 100, 2)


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
        raise ValueError("Invalid sex or region specified")

    # Centering transformations
    cage = (age - 60) / 5
    csbp = (sbp - 120) / 20
    ctchol = total_cholesterol - 6
    chdl = (hdl_cholesterol - 1.3) / 0.5
    ca1c = (a1c - 31) / 9.34
    
    # Ensure egfr > 0 for math.log
    if egfr <= 0:
        raise ValueError("eGFR must be greater than 0 for SCORE2-Diabetes calculation.")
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
        raise ValueError("Linear predictor too large for SCORE2-Diabetes, potential overflow.")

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
        print(f"Math domain error during SCORE2-Diabetes calibration: uncalibrated_risk={uncalibrated_risk}, error={e}")
        return round(uncalibrated_risk * 100, 2)


    return round(calibrated_risk * 100, 2)  # Return as percentage

def get_considerations(risk_type, level):
    """Returns a list of clinical considerations matching the displayed risk level."""
    considerations = []

    if risk_type == 'score2':
        if level == 'Very High':
            considerations.append("Very High Risk: Intensive lipid-lowering therapy recommended.")
        elif level == 'High':
            considerations.append("High Risk: Consider lipid-lowering therapy.")
        elif level == 'Low to Moderate':
            considerations.append("Low to Moderate Risk: Lifestyle modifications recommended.")

    elif risk_type == 'score2_op':
        if level == 'Very High':
            considerations.append("Very High Risk: Intensive risk factor management.")
        elif level == 'High':
            considerations.append("High Risk: Consider pharmacological intervention.")
        elif level == 'Low to Moderate':
            considerations.append("Low to Moderate Risk: Lifestyle modifications.")

    elif risk_type == 'score2_diabetes':
        if level == 'Very High':
            considerations.append("Very High Risk: Intensive glucose and risk factor control.")
        elif level == 'High':
            considerations.append("High Risk: Intensify risk factor management; consider SGLT2i or GLP-1 RA.")
        elif level == 'Low to Moderate':
            considerations.append("Low to Moderate Risk: Standard diabetes management.")

    return considerations

def get_risk_level_and_class(risk, age, has_diabetes, risk_type):
    """Determines risk level and CSS class based on risk, age, and diabetes status."""
    if risk is None:
        return "N/A", "risk-unknown"

    # Ensure age is int for comparison
    try:
        age = int(age)
    except (ValueError, TypeError):
         return "Invalid Age", "risk-unknown"


    if risk_type == 'score2':
        if age < 50:
            if risk >= 7.5: return "Very High", "score2-very-high"
            if 2.5 <= risk < 7.5: return "High", "score2-high"
            if risk < 2.5: return "Low to Moderate", "score2-low-moderate"
        elif 50 <= age <= 69:
            if risk >= 10: return "Very High", "score2-very-high"
            if 5 <= risk < 10: return "High", "score2-high"
            if risk < 5: return "Low to Moderate", "score2-low-moderate"
        # Fallback for ages outside 40-69, though form should validate this.
        # However, if age_patient was None and a default age was used by the form, this could be hit.
        return "Age Out of Range", "risk-unknown"


    elif risk_type == 'score2_op':
        if not (70 <= age <= 89): return "Age Out of Range", "risk-unknown" # Validate age for OP
        if risk >= 15: return "Very High", "score2-op-very-high"
        if 7.5 <= risk < 15: return "High", "score2-op-high"
        if risk < 7.5: return "Low to Moderate", "score2-op-low-moderate"

    elif risk_type == 'score2_diabetes':
        if not (40 <= age <= 69): return "Age Out of Range", "risk-unknown" # Validate age for Diabetes
        if age < 50:
            if risk >= 15: return "Very High", "score2-diabetes-very-high"
            if 7.5 <= risk < 15: return "High", "score2-diabetes-high"
            if risk < 7.5: return "Low to Moderate", "score2-diabetes-low-moderate"
        elif 50 <= age <= 69:
            if risk >= 20: return "Very High", "score2-diabetes-very-high"
            if 10 <= risk < 20: return "High", "score2-diabetes-high"
            if risk < 10: return "Low to Moderate", "score2-diabetes-low-moderate"

    return "Unknown", "risk-unknown"
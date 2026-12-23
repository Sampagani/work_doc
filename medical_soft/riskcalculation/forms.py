# riskcalculation/forms.py
from django import forms

class Score2Form(forms.Form):
    age = forms.IntegerField(
        label='Age',
        min_value=40,
        max_value=69,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '40-69 years'})
    )
    sex = forms.ChoiceField(
        label='Sex',
        choices=[('', 'Select biological sex'), ('male', 'Male'), ('female', 'Female')],
        help_text="SCORE2 n'est défini que pour ces deux valeurs : pour un patient enregistré « Other », c'est au médecin de choisir.",
        required=True
    )
    smoker = forms.BooleanField(label='Smoker', required=False)
    region = forms.ChoiceField(
        label='Region',
        choices=[
            ('low', 'Low Risk'),
            ('moderate', 'Moderate Risk'),
            ('high', 'High Risk'),
            ('very_high', 'Very High Risk'),
        ],
        required=True
    )
    sbp = forms.IntegerField(
        label='Systolic Blood Pressure (mmHg)',
        min_value=100,
        max_value=225,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '100-225 mmHg'})
    )
    total_cholesterol = forms.DecimalField(
        label='Total Cholesterol (mmol/L)',
        min_value=3.0,
        max_value=9.0,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '3.0-9.0 mmol/L'})
    )
    hdl = forms.DecimalField(
        label='HDL Cholesterol (mmol/L)',
        min_value=0.65,
        max_value=1.94,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '0.65-1.94 mmol/L'})
    )

class Score2OPForm(forms.Form):
    age = forms.IntegerField(
        label='Age',
        min_value=70,
        max_value=89,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '70-89 years'})
    )
    sex = forms.ChoiceField(
        label='Sex',
        choices=[('', 'Select biological sex'), ('male', 'Male'), ('female', 'Female')],
        help_text="SCORE2 n'est défini que pour ces deux valeurs : pour un patient enregistré « Other », c'est au médecin de choisir.",
        required=True
    )
    smoker = forms.BooleanField(label='Smoker', required=False)
    region = forms.ChoiceField(
        label='Region',
        choices=[
            ('low', 'Low Risk'),
            ('moderate', 'Moderate Risk'),
            ('high', 'High Risk'),
            ('very_high', 'Very High Risk'),
        ],
        required=True
    )
    sbp = forms.IntegerField(
        label='Systolic Blood Pressure (mmHg)',
        min_value=100,
        max_value=225,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '100-225 mmHg'})
    )

class Score2DiabetesForm(forms.Form):
    age = forms.IntegerField(
        label='Age',
        min_value=40,
        max_value=69,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '40-69 years'})
    )
    sex = forms.ChoiceField(
        label='Sex',
        choices=[('', 'Select biological sex'), ('male', 'Male'), ('female', 'Female')],
        help_text="SCORE2 n'est défini que pour ces deux valeurs : pour un patient enregistré « Other », c'est au médecin de choisir.",
        required=True
    )
    smoker = forms.BooleanField(label='Smoker', required=False)
    region = forms.ChoiceField(
        label='Region',
        choices=[
            ('low', 'Low Risk'),
            ('moderate', 'Moderate Risk'),
            ('high', 'High Risk'),
            ('very_high', 'Very High Risk'),
        ],
        required=True
    )
    sbp = forms.IntegerField(
        label='Systolic Blood Pressure (mmHg)',
        min_value=100,
        max_value=225,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '100-225 mmHg'})
    )
    total_cholesterol = forms.DecimalField(
        label='Total Cholesterol (mmol/L)',
        min_value=3.0,
        max_value=9.0,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '3.0-9.0 mmol/L'})
    )
    hdl = forms.DecimalField(
        label='HDL Cholesterol (mmol/L)',
        min_value=0.65,
        max_value=1.94,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '0.65-1.94 mmol/L'})
    )
    diabetes_age = forms.IntegerField(
        label="Age of Diabetes Diagnosis",
        min_value=0,
        required=True,
        help_text="Required if patient has diabetes",
        widget=forms.NumberInput(attrs={'placeholder': 'years'})
    )
    hba1c = forms.DecimalField(
        label="HbA1c (mmol/mol)",
        min_value=20,
        max_value=150,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '20-150 mmol/mol'})
    )
    egfr = forms.IntegerField(
        label="eGFR (mL/min/1.73m²)",
        min_value=15,
        max_value=120,
        required=True,
        widget=forms.NumberInput(attrs={'placeholder': '15-120 mL/min/1.73m²'})
    )
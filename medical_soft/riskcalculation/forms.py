from django import forms

SEX_CHOICES = [('', 'Choisir'), ('male', 'Homme'), ('female', 'Femme')]
SEX_HELP = ("La formule n'est définie que pour ces deux valeurs : pour un patient enregistré « Autre », "
            "c'est au médecin de choisir.")


class SexField(forms.ChoiceField):
    def __init__(self, **kwargs):
        super().__init__(label='Sexe', choices=SEX_CHOICES, help_text=SEX_HELP, **kwargs)


class Score2Form(forms.Form):
    age = forms.IntegerField(label='Âge', min_value=40, max_value=69)
    sex = SexField()
    smoker = forms.BooleanField(label='Fumeur', required=False)
    region = forms.ChoiceField(
        label='Région de risque du pays',
        choices=[('', 'Choisir'), ('low', 'Risque faible'), ('moderate', 'Risque modéré'),
                 ('high', 'Risque élevé'), ('very_high', 'Risque très élevé')],
        help_text="L'ESC (2021) classe l'Algérie en risque très élevé.")
    sbp = forms.IntegerField(label='Tension systolique (mmHg)', min_value=100, max_value=225)
    total_cholesterol = forms.DecimalField(label='Cholestérol total (mmol/L)', min_value=3, max_value=9)
    hdl = forms.DecimalField(label='Cholestérol HDL (mmol/L)', min_value=0.65, max_value=1.94)
    target_sbp = forms.IntegerField(
        label='Tension visée pour la simulation (mmHg)', min_value=100, max_value=225, required=False, initial=130)

    def clean(self):
        data = super().clean()
        if data.get('total_cholesterol') and data.get('hdl') and data['hdl'] >= data['total_cholesterol']:
            self.add_error('hdl', "Le HDL ne peut pas dépasser le cholestérol total.")
        return data


class Score2DiabetesForm(Score2Form):
    diabetes_age = forms.IntegerField(label="Âge au diagnostic du diabète", min_value=0)
    hba1c = forms.DecimalField(
        label="HbA1c (mmol/mol)", min_value=20, max_value=150,
        help_text="Conversion depuis le % : (HbA1c % − 2,15) × 10,929. 7 % = 53 mmol/mol.")
    egfr = forms.IntegerField(label="DFG estimé (mL/min/1,73 m²)", min_value=15, max_value=120)
    field_order = ['age', 'sex', 'smoker', 'region', 'sbp', 'total_cholesterol', 'hdl',
                   'diabetes_age', 'hba1c', 'egfr', 'target_sbp']

    def clean(self):
        data = super().clean()
        if data.get('age') is not None and (data.get('diabetes_age') or 0) > data['age']:
            self.add_error('diabetes_age', "L'âge au diagnostic dépasse l'âge du patient.")
        return data


class Cha2ds2VascForm(forms.Form):
    age = forms.IntegerField(label='Âge', min_value=18, max_value=120)
    sex = SexField()
    heart_failure = forms.BooleanField(label="Insuffisance cardiaque", required=False)
    hypertension = forms.BooleanField(label="Hypertension", required=False)
    diabetes = forms.BooleanField(label="Diabète", required=False)
    stroke = forms.BooleanField(label="AVC, AIT ou embolie artérielle (2 points)", required=False)
    vascular = forms.BooleanField(
        label="Maladie vasculaire", required=False, help_text="Infarctus, artériopathie périphérique, plaque aortique.")


class HasBledForm(forms.Form):
    uncontrolled_bp = forms.BooleanField(label="Hypertension mal contrôlée", required=False, help_text="Systolique > 160 mmHg.")
    kidney = forms.BooleanField(
        label="Atteinte rénale", required=False, help_text="Dialyse, greffe ou créatinine > 200 µmol/L (22,6 mg/L).")
    liver = forms.BooleanField(
        label="Atteinte hépatique", required=False,
        help_text="Cirrhose, ou bilirubine > 2 fois la normale avec ASAT, ALAT ou PAL > 3 fois la normale.")
    stroke = forms.BooleanField(label="Antécédent d'AVC", required=False)
    bleeding = forms.BooleanField(label="Antécédent ou risque de saignement, anémie", required=False)
    labile_inr = forms.BooleanField(label="INR instable", required=False, help_text="Seulement sous antivitamine K.")
    elderly = forms.BooleanField(label="Âge > 65 ans", required=False)
    drugs = forms.BooleanField(label="Antiagrégant ou anti-inflammatoire", required=False)
    alcohol = forms.BooleanField(label="Alcool en excès", required=False)


class EgfrForm(forms.Form):
    LIMITS = {'mg/L': (1, 300), 'mg/dL': (0.1, 30), 'µmol/L': (9, 2700)}
    age = forms.IntegerField(label='Âge', min_value=18, max_value=120)
    sex = SexField()
    creatinine = forms.DecimalField(label='Créatinine sanguine', max_digits=8, decimal_places=3)
    unit = forms.ChoiceField(label='Unité', choices=[('', 'Choisir'), *((unit, unit) for unit in LIMITS)])

    def clean(self):
        data = super().clean()
        if data.get('creatinine') is not None and data.get('unit'):
            low, high = self.LIMITS[data['unit']]
            if not low <= data['creatinine'] <= high:
                self.add_error('creatinine', f"Valeur impossible en {data['unit']} : vérifiez l'unité.")
        return data

"""Catalogue des analyses et de l'imagerie, demandes, résultats et documents du laboratoire."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from simple_history.models import HistoricalRecords

from medical_records.models import Consultation, Patient
from medical_records.validators import validate_medical_file


def number(value):
    """Decimal('7.0000') → « 7 », Decimal('0.4500') → « 0,45 »"""
    return '' if value is None else f"{Decimal(value).normalize():f}".replace('.', ',')


def range_text(low, high, unit=''):
    if low is None and high is None:
        return ''
    if low is None:
        text = f"jusqu'à {number(high)}"
    elif high is None:
        text = f"à partir de {number(low)}"
    else:
        text = f"{number(low)} à {number(high)}"
    return f"{text} {unit}".strip()


class MedicalTest(models.Model):
    CATEGORY_CHOICES = [
        ('hematology', 'Hématologie'),
        ('coagulation', 'Coagulation'),
        ('biochemistry', 'Biochimie'),
        ('lipids', 'Lipides'),
        ('hormones', 'Hormones'),
        ('cardiac', 'Marqueurs cardiaques'),
        ('urine', 'Urines'),
        ('imaging', 'Imagerie'),
        ('', 'Autres'),
    ]
    ROLE_CHOICES = [
        ('', 'Aucun'),
        ('creatinine', 'Créatinine sanguine'),
        ('egfr', 'DFG estimé'),
        ('total_cholesterol', 'Cholestérol total'),
        ('hdl', 'Cholestérol HDL'),
        ('hba1c', 'HbA1c'),
    ]
    name_en = models.CharField(max_length=255, blank=True, null=True, verbose_name="Nom anglais")
    name_fr = models.CharField(max_length=255, verbose_name="Nom français")
    category = models.CharField("Catégorie", max_length=20, choices=CATEGORY_CHOICES, blank=True, default='')
    unit = models.CharField(
        "Unité", max_length=30, blank=True, help_text="Celle de votre laboratoire, par exemple g/L.")
    normal_range = models.CharField(
        max_length=255, blank=True, null=True, verbose_name="Valeurs normales",
        help_text="Texte affiché quand aucune borne n'est enregistrée ci-dessous.")
    role = models.CharField(
        "Utilisée par les calculs", max_length=20, choices=ROLE_CHOICES, blank=True, default='',
        help_text="Le dernier résultat remplit alors seul les scores et le DFG.")
    en_premier = models.BooleanField(default=False, verbose_name="En premier")

    def __str__(self):
        return f"{self.name_en} / {self.name_fr}" if self.name_en else self.name_fr

    @property
    def is_imaging(self):
        return self.category == 'imaging'


class ReferenceRange(models.Model):
    """Bornes d'une analyse pour un sexe et un âge. Copiées dans chaque résultat au moment de la saisie."""
    medical_test = models.ForeignKey(MedicalTest, on_delete=models.CASCADE, related_name='ranges')
    sex = models.CharField(
        "sexe", max_length=10, blank=True, default='', choices=[('', 'Tous'), ('male', 'Homme'), ('female', 'Femme')])
    age_min = models.PositiveSmallIntegerField("âge minimum", blank=True, null=True)
    age_max = models.PositiveSmallIntegerField("âge maximum", blank=True, null=True)
    critical_low = models.DecimalField("critique en dessous de", max_digits=12, decimal_places=4, blank=True, null=True)
    low = models.DecimalField("normal à partir de", max_digits=12, decimal_places=4, blank=True, null=True)
    high = models.DecimalField("normal jusqu'à", max_digits=12, decimal_places=4, blank=True, null=True)
    critical_high = models.DecimalField("critique au-dessus de", max_digits=12, decimal_places=4, blank=True, null=True)

    class Meta:
        ordering = ['sex', 'age_min', 'pk']
        verbose_name = 'bornes'
        verbose_name_plural = 'bornes'

    def __str__(self):
        return f"{self.medical_test.name_fr} : {range_text(self.low, self.high, self.medical_test.unit)}"

    @property
    def text(self):
        if self.low is None and self.high is None:
            return f"critique {'au-dessus' if self.critical_high is not None else 'en dessous'} de " + number(
                self.critical_high if self.critical_high is not None else self.critical_low)
        return range_text(self.low, self.high)

    @property
    def ages(self):
        return range_text(self.age_min, self.age_max, 'ans')

    def clean(self):
        limits = [v for v in (self.critical_low, self.low, self.high, self.critical_high) if v is not None]
        if not limits:
            raise ValidationError("Indiquez au moins une borne.")
        if limits != sorted(limits):
            raise ValidationError("Les bornes doivent aller de la plus basse à la plus haute.")
        if self.age_min is not None and self.age_max is not None and self.age_min > self.age_max:
            raise ValidationError("L'âge minimum dépasse l'âge maximum.")


class TestPanel(models.Model):
    """Bilan groupé : plusieurs analyses cochées en un clic."""
    name = models.CharField("nom du bilan", max_length=100, unique=True)
    tests = models.ManyToManyField(MedicalTest, related_name='panels', verbose_name="analyses")

    class Meta:
        ordering = ['name']
        verbose_name = 'bilan'
        verbose_name_plural = 'bilans'

    def __str__(self):
        return self.name


class AnalysesTest(models.Model):
    KIND_CHOICES = [('lab', 'Analyses'), ('imaging', 'Imagerie')]
    STATUS_LABELS = {
        'requested': 'Demandé',
        'partial': 'Reçu en partie',
        'received': 'Reçu, à lire',
        'read': 'Lu par le médecin',
        'legacy': 'Résultats saisis',  # avant le suivi de lecture : personne ne sait s'ils ont été lus
    }

    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='analyses_tests')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='analyses_tests')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='analyses_tests')
    kind = models.CharField("type", max_length=10, choices=KIND_CHOICES, default='lab')
    urgent = models.BooleanField("urgent", default=False)
    notes = models.TextField(
        "précisions", blank=True, help_text="Imprimées sur la demande : côté, région, question posée.")
    clinical_info = models.TextField(
        "renseignements cliniques", blank=True, help_text="Imprimés pour le laboratoire ou le radiologue.")
    received_at = models.DateTimeField("reçu le", blank=True, null=True, db_index=True)
    read_at = models.DateTimeField("lu le", blank=True, null=True)
    read_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+',
        verbose_name="lu par")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"Analyses for {self.patient} on {self.created_at.date()}"

    @property
    def status(self):
        results = list(self.test_results.all())
        filled = [result for result in results if result.test_result]
        if self.read_at:
            return 'read'
        if self.received_at:
            complete = len(filled) == len(results) or (not filled and self.documents.all())
            return 'received' if complete else 'partial'
        return 'legacy' if filled else 'requested'

    @property
    def status_label(self):
        return self.STATUS_LABELS[self.status]

    @property
    def to_read(self):
        return bool(self.received_at and not self.read_at)

    @property
    def has_critical(self):
        return any(result.is_critical for result in self.test_results.all())

    @property
    def title(self):
        return "Demande d'imagerie" if self.kind == 'imaging' else "Demande d'analyses"


class MedicalTestResult(models.Model):
    FLAG_CHOICES = [
        ('', 'Non évalué'),
        ('critical_low', 'Critique, bas'),
        ('low', 'Bas'),
        ('normal', 'Normal'),
        ('high', 'Élevé'),
        ('critical_high', 'Critique, élevé'),
    ]
    analyses_test = models.ForeignKey(AnalysesTest, on_delete=models.CASCADE, related_name='test_results')
    medical_test = models.ForeignKey(MedicalTest, on_delete=models.PROTECT, related_name='test_results')
    test_result = models.TextField(blank=True, null=True, verbose_name="Résultat")
    # Lus dans le texte à la saisie. Les bornes sont copiées : changer le catalogue ne change pas le dossier.
    value = models.DecimalField("valeur", max_digits=14, decimal_places=4, blank=True, null=True)
    unit = models.CharField("unité", max_length=30, blank=True)
    low = models.DecimalField(max_digits=12, decimal_places=4, blank=True, null=True)
    high = models.DecimalField(max_digits=12, decimal_places=4, blank=True, null=True)
    flag = models.CharField("signalement", max_length=15, choices=FLAG_CHOICES, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ['pk']

    def __str__(self):
        return f"Result for {self.medical_test} in {self.analyses_test}"

    @property
    def is_critical(self):
        return self.flag.startswith('critical')

    @property
    def display(self):
        """Résultat avec son unité, tel qu'il a été compris."""
        return f"{number(self.value)} {self.unit}" if self.value is not None and self.unit else self.test_result or ''

    @property
    def normal_text(self):
        return range_text(self.low, self.high, self.unit) or self.medical_test.normal_range or ''


class LabDocument(models.Model):
    """Compte rendu du laboratoire ou de l'imagerie, joint à la demande."""
    analyses_test = models.ForeignKey(AnalysesTest, on_delete=models.CASCADE, related_name='documents')
    file = models.FileField("fichier", upload_to='lab_documents/', validators=[validate_medical_file])
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')

    class Meta:
        ordering = ['uploaded_at', 'pk']
        verbose_name = 'document de laboratoire'
        verbose_name_plural = 'documents de laboratoire'

    @property
    def name(self):
        return self.file.name.split('/')[-1]

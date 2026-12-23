from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.conf import settings
from simple_history.models import HistoricalRecords
import uuid
from datetime import date, timedelta

from .allergies import normalize
from .validators import validate_medical_file

class Insurer(models.Model):
    """Organisme d'assurance : CNAS, CASNOS, mutuelle…"""
    name = models.CharField("nom", max_length=100, unique=True)
    active = models.BooleanField("utilisé", default=True)

    class Meta:
        ordering = ['name']
        verbose_name = "organisme d'assurance"
        verbose_name_plural = "organismes d'assurance"

    def __str__(self):
        return self.name


class ContactLog(models.Model):
    """Relance d'un patient : qui l'a contacté, quand et comment."""
    CHANNEL_CHOICES = [('phone', 'Téléphone'), ('sms', 'SMS'), ('letter', 'Courrier'), ('other', 'Autre')]
    at = models.DateTimeField("date", auto_now_add=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+', verbose_name="par")
    channel = models.CharField("moyen", max_length=10, choices=CHANNEL_CHOICES, default='phone')
    note = models.CharField("résultat", max_length=255, blank=True)

    class Meta:
        abstract = True
        ordering = ['-at', '-pk']


class Patient(models.Model):
    GENDER_CHOICES = [
        ('male', 'Homme'),
        ('female', 'Femme'),
        ('other', 'Autre'),
    ]
    BLOOD_GROUP_CHOICES = [(group, group) for group in ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')]
    SMOKING_CHOICES = [
        ('never', 'Non-fumeur'),
        ('former', 'Ancien fumeur'),
        ('current', 'Fumeur'),
    ]
    legacy_uuid = models.CharField(
        max_length=36, 
        blank=True, 
        null=True, 
        unique=True, 
        verbose_name="Identifiant de l'ancien logiciel",
        help_text="Référence dans l'ancien logiciel. Facultatif."
    )
    first_name = models.CharField(max_length=100, verbose_name="prénom")
    last_name = models.CharField(max_length=100, verbose_name="nom")
    date_of_birth = models.DateField(verbose_name="date de naissance")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, verbose_name="sexe")
    phone_number = models.CharField(max_length=20, blank=True, null=True, verbose_name="téléphone")
    address = models.CharField(max_length=255, blank=True, null=True, verbose_name="adresse")
    profile_image = models.ImageField(upload_to='patient_images/', blank=True, null=True, verbose_name="photo")
    no_known_allergies = models.BooleanField("aucune allergie connue", default=False)
    archived_at = models.DateTimeField("archivé le", blank=True, null=True, db_index=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='archived_patients', verbose_name="archivé par")
    height = models.CharField(max_length=10, blank=True, null=True, verbose_name="Taille (cm)") 
    blood_group = models.CharField(
        "groupe sanguin", max_length=3, choices=BLOOD_GROUP_CHOICES, blank=True,
        help_text="Déclaré par le patient : ne remplace jamais une carte de groupe avant une transfusion.")
    occupation = models.CharField("profession", max_length=100, blank=True)
    smoking = models.CharField("tabac", max_length=10, choices=SMOKING_CHOICES, blank=True)
    pack_years = models.DecimalField(
        "paquets-années", max_digits=4, decimal_places=1, blank=True, null=True, validators=[MinValueValidator(0)],
        help_text="Paquets par jour × nombre d'années.")
    emergency_contact_name = models.CharField("contact d'urgence", max_length=150, blank=True)
    emergency_contact_phone = models.CharField("téléphone du contact", max_length=20, blank=True)
    treating_doctor = models.CharField("médecin traitant", max_length=150, blank=True)
    insurer = models.ForeignKey(
        Insurer, on_delete=models.PROTECT, blank=True, null=True, related_name='patients', verbose_name="assurance")
    insurance_number = models.CharField("numéro d'assuré", max_length=50, blank=True)
    coverage_rate = models.PositiveSmallIntegerField(
        "taux de prise en charge (%)", blank=True, null=True, validators=[MaxValueValidator(100)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    def clean(self):
        if self.date_of_birth is not None and self.date_of_birth >= timezone.now().date():
            raise ValidationError("La date de naissance doit être dans le passé.")
    
    
    @property
    def age(self):
        """Calculates the patient's age based on their date of birth."""
        if self.date_of_birth:
            today = date.today()
            return today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        return None  # Return None if date_of_birth is not set

class Allergy(models.Model):
    SEVERITY_CHOICES = [
        ('unknown', 'Gravité inconnue'),
        ('mild', 'Légère'),
        ('moderate', 'Modérée'),
        ('severe', 'Grave'),
    ]
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='allergy_list')
    substance = models.CharField('substance', max_length=200)
    reaction = models.CharField('réaction', max_length=200, blank=True)
    severity = models.CharField('gravité', max_length=10, choices=SEVERITY_CHOICES, default='unknown')
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    history = HistoricalRecords()

    class Meta:
        ordering = ['substance']
        verbose_name = 'allergie'

    def __str__(self):
        return self.substance


class WaitingList(models.Model):
    PRIORITY_CHOICES = [(0, 'Normal'), (1, 'Prioritaire'), (2, 'Urgent')]
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name='waiting_list_entry')
    added_at = models.DateTimeField("arrivé à", auto_now_add=True)
    priority = models.PositiveSmallIntegerField("priorité", choices=PRIORITY_CHOICES, default=0)

    def __str__(self):
        return f"{self.patient.first_name} {self.patient.last_name}"
    
    class Meta:
        # Les urgences d'abord, puis l'ordre d'arrivée.
        ordering = ['-priority', 'added_at']

    @property
    def minutes_waiting(self):
        return max(0, int((timezone.now() - self.added_at).total_seconds() // 60))

    @property
    def wait_label(self):
        hours, minutes = divmod(self.minutes_waiting, 60)
        return f"{hours} h {minutes:02d}" if hours else f"{minutes} min"

class MedicalHistory(models.Model):
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name='medical_history')
    serious_conditions = models.TextField(
        "Maladies graves à signaler", blank=True, null=True,
        help_text="Affichées dans le bandeau rouge sur toutes les pages du patient.")
    past_illnesses = models.TextField(blank=True, null=True, verbose_name="maladies passées")
    surgeries = models.TextField(blank=True, null=True, verbose_name="chirurgies")
    allergies = models.TextField(blank=True, null=True, verbose_name="allergies")
    vaccinations = models.TextField(blank=True, null=True, verbose_name="vaccinations")
    family_history = models.TextField(blank=True, null=True, verbose_name="antécédents familiaux")
    alcohol = models.CharField("alcool", max_length=200, blank=True)
    physical_activity = models.CharField("activité physique", max_length=200, blank=True)
    diet = models.CharField("alimentation", max_length=200, blank=True)
    pregnancies = models.PositiveSmallIntegerField("grossesses", blank=True, null=True)
    deliveries = models.PositiveSmallIntegerField("accouchements", blank=True, null=True)
    miscarriages = models.PositiveSmallIntegerField("fausses couches", blank=True, null=True)
    contraception = models.CharField("contraception", max_length=200, blank=True)
    obstetric_notes = models.TextField("autres antécédents obstétricaux", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"Medical History for {self.patient}"
    

class Consultation(models.Model):
    CONSULTATION_TYPE_CHOICES = [
        ('general', 'Générale'),
        ('specialist', 'Spécialiste'),
        ('follow_up', 'Suivi'),
    ]
    CONSULTATION_STATUS_CHOICES = [
        ('scheduled', 'Prévue'),
        ('in_progress','En cours'),
        ('completed', 'Terminée'),
        ('cancelled', 'Annulée'),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='patient_consultations')
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='doctor_consultations')
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(blank=True, null=True)
    type = models.CharField(max_length=20, choices=CONSULTATION_TYPE_CHOICES, default='general')
    status = models.CharField(max_length=20, choices=CONSULTATION_STATUS_CHOICES, default='scheduled')
    
    # Vitals
    blood_pressure = models.CharField(max_length=20, blank=True, null=True, verbose_name="tension")
    temperature = models.CharField(max_length=10, blank=True, null=True, verbose_name="température")
    heart_rate = models.IntegerField(blank=True, null=True, verbose_name="fréquence cardiaque")
    weight = models.CharField(max_length=10, blank=True, null=True, verbose_name="poids")
    spo2 = models.PositiveSmallIntegerField("SpO2 (%)", blank=True, null=True)
    glycemia = models.CharField("glycémie (g/L)", max_length=10, blank=True)
    respiratory_rate = models.PositiveSmallIntegerField("fréquence respiratoire (/min)", blank=True, null=True)
    waist = models.CharField("tour de taille (cm)", max_length=10, blank=True)
    pain = models.PositiveSmallIntegerField("douleur (0 à 10)", blank=True, null=True)
    
    # Examination
    chief_complaint = models.TextField(blank=True, null=True, verbose_name="motif de consultation")
    physical_examination = models.TextField(blank=True, null=True, verbose_name="examen physique")
    clinical_notes = models.TextField(blank=True, null=True, verbose_name="notes cliniques")
    diagnosis = models.TextField(blank=True, null=True, verbose_name="diagnostic")

    def __str__(self):
        return f"Consultation for {self.patient} on {self.started_at}"

    @property
    def is_locked(self):
        """Une consultation finie ne se modifie plus : on y ajoute une correction signée."""
        return self.status in ('completed', 'cancelled')


class ConsultationAddendum(models.Model):
    """Correction ajoutée après la fin d'une consultation. Ni modifiable ni supprimable."""
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='addenda')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+', verbose_name="auteur")
    created_at = models.DateTimeField("ajoutée le", auto_now_add=True)
    text = models.TextField("correction")

    class Meta:
        ordering = ['created_at', 'pk']
        verbose_name = 'correction de consultation'
        verbose_name_plural = 'corrections de consultation'

    def __str__(self):
        return f"Correction du {self.created_at:%d/%m/%Y}"


class ConsultationDraft(models.Model):
    """Examen en cours de saisie, pas encore enregistré dans la consultation."""
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='drafts')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['consultation', 'author'], name='one_draft_per_author')]


class DiagnosisCode(models.Model):
    """Catalogue CIM-10. La liste livrée couvre les cas courants ; voir la commande import_cim10."""
    code = models.CharField("code", max_length=10, unique=True)
    label = models.CharField("libellé", max_length=255)
    search_text = models.CharField(max_length=255, editable=False, db_index=True)

    class Meta:
        ordering = ['code']
        verbose_name = 'code CIM-10'
        verbose_name_plural = 'codes CIM-10'

    def __str__(self):
        return f"{self.code} {self.label}"

    def save(self, *args, **kwargs):
        self.search_text = normalize(self.label)[:255]
        super().save(*args, **kwargs)


class ConsultationDiagnosis(models.Model):
    """Diagnostic codé. Code et libellé sont copiés : changer le catalogue ne change pas le dossier."""
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='coded_diagnoses')
    code = models.CharField("code", max_length=10)
    label = models.CharField("libellé", max_length=255)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'pk']
        constraints = [models.UniqueConstraint(fields=['consultation', 'code'], name='one_code_per_consultation')]
        verbose_name = 'diagnostic codé'
        verbose_name_plural = 'diagnostics codés'

    def __str__(self):
        return f"{self.code} {self.label}"


class ConsultationTemplate(models.Model):
    """Trame de consultation par motif : des rubriques à remplir."""
    name = models.CharField("nom du modèle", max_length=100, unique=True)
    chief_complaint = models.TextField("motif de consultation", blank=True)
    physical_examination = models.TextField("examen physique", blank=True)
    clinical_notes = models.TextField("notes cliniques", blank=True)
    diagnosis = models.TextField("diagnostic", blank=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'modèle de consultation'
        verbose_name_plural = 'modèles de consultation'

    def __str__(self):
        return self.name


class Problem(models.Model):
    """Maladie chronique ou problème suivi, avec son code, son début et son état."""
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('controlled', 'Stabilisée'),
        ('resolved', 'Guérie'),
    ]
    PRECISION_FORMATS = {'day': '%d/%m/%Y', 'month': '%m/%Y', 'year': '%Y'}

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='problems')
    code = models.CharField("code CIM-10", max_length=10, blank=True)
    label = models.CharField("maladie", max_length=255)
    status = models.CharField("état", max_length=10, choices=STATUS_CHOICES, default='active')
    started_on = models.DateField("début", blank=True, null=True)
    started_precision = models.CharField(
        max_length=5, choices=[('day', 'jour'), ('month', 'mois'), ('year', 'année')], default='day')
    notes = models.CharField("remarques", max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    history = HistoricalRecords()

    class Meta:
        ordering = ['status', 'started_on', 'pk']
        verbose_name = 'maladie suivie'
        verbose_name_plural = 'maladies suivies'

    def __str__(self):
        return f"{self.label} ({self.code})" if self.code else self.label

    @property
    def started_display(self):
        return self.started_on.strftime(self.PRECISION_FORMATS[self.started_precision]) if self.started_on else ''


class Vaccination(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='vaccination_list')
    vaccine = models.CharField("vaccin", max_length=150)
    given_on = models.DateField("fait le")
    dose = models.CharField("dose", max_length=50, blank=True)
    batch_number = models.CharField("n° de lot", max_length=50, blank=True)
    next_due_on = models.DateField("prochain rappel", blank=True, null=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    history = HistoricalRecords()

    class Meta:
        ordering = ['-given_on', '-pk']
        verbose_name = 'vaccination'

    def __str__(self):
        return f"{self.vaccine} ({self.given_on:%d/%m/%Y})"

    def clean(self):
        if self.given_on and self.given_on > timezone.localdate():
            raise ValidationError({'given_on': "La date du vaccin ne peut pas être dans le futur."})
        if self.given_on and self.next_due_on and self.next_due_on <= self.given_on:
            raise ValidationError({'next_due_on': "Le rappel doit être après la date du vaccin."})

class VitalThreshold(models.Model):
    """Limites d'une constante chez l'adulte, réglées par le médecin dans /admin."""
    VITAL_CHOICES = [
        ('systolic', 'Tension : systolique (mmHg)'),
        ('diastolic', 'Tension : diastolique (mmHg)'),
        ('temperature', 'Température (°C)'),
        ('heart_rate', 'Fréquence cardiaque (/min)'),
        ('weight', 'Poids (kg)'),
        ('spo2', 'SpO2 (%)'),
        ('glycemia', 'Glycémie (g/L)'),
        ('respiratory_rate', 'Fréquence respiratoire (/min)'),
        ('waist', 'Tour de taille (cm)'),
        ('pain', 'Douleur (0 à 10)'),
    ]
    vital = models.CharField('constante', max_length=20, choices=VITAL_CHOICES, unique=True)
    minimum = models.DecimalField(
        'refusé en dessous de', max_digits=6, decimal_places=2, help_text="Valeur impossible, erreur de saisie.")
    low = models.DecimalField(
        'signalé en dessous de', max_digits=6, decimal_places=2, blank=True, null=True)
    high = models.DecimalField(
        'signalé à partir de', max_digits=6, decimal_places=2, blank=True, null=True)
    maximum = models.DecimalField(
        'refusé au-dessus de', max_digits=6, decimal_places=2, help_text="Valeur impossible, erreur de saisie.")

    class Meta:
        verbose_name = 'seuil de constante'
        verbose_name_plural = 'seuils des constantes'

    def __str__(self):
        return self.get_vital_display()

    def clean(self):
        limits = [v for v in (self.minimum, self.low, self.high, self.maximum) if v is not None]
        if limits != sorted(limits):
            raise ValidationError("Les limites doivent aller de la plus basse à la plus haute.")


class MedicalAct(models.Model):
    CATEGORY_CHOICES = [
        ('consultation', 'Consultation'),
        ('exploration', 'Exploration (ECG, échographie…)'),
        ('care', 'Soins'),
        ('technical', 'Acte technique'),
        ('document', 'Certificat et document'),
        ('other', 'Autre'),
    ]
    name = models.CharField(max_length=200, verbose_name="nom")
    category = models.CharField("catégorie", max_length=15, choices=CATEGORY_CHOICES, blank=True)
    duration_minutes = models.PositiveSmallIntegerField(
        "durée (minutes)", blank=True, null=True, validators=[MinValueValidator(1), MaxValueValidator(480)])
    description = models.TextField(blank=True, null=True, verbose_name="description")
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name="prix")  # Adding price field
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    def price_for(self, patient):
        """Tarif de l'assurance du patient, sinon prix du catalogue."""
        if patient.insurer_id:
            special = self.insurer_prices.filter(insurer=patient.insurer_id).first()
            if special:
                return special.price
        return self.price


class InsurerPrice(models.Model):
    """Tarif d'un acte pour les patients d'un organisme."""
    medical_act = models.ForeignKey(MedicalAct, on_delete=models.CASCADE, related_name='insurer_prices')
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name='prices', verbose_name="assurance")
    price = models.DecimalField("prix", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    history = HistoricalRecords()

    class Meta:
        ordering = ['insurer__name']
        constraints = [models.UniqueConstraint(
            fields=['medical_act', 'insurer'], name='one_price_per_insurer',
            violation_error_message="Ce tarif existe déjà pour cette assurance.")]
        verbose_name = "tarif par assurance"
        verbose_name_plural = "tarifs par assurance"

    def __str__(self):
        return f"{self.insurer} : {self.price}"

class ConsultationAct(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE)
    medical_act = models.ForeignKey(MedicalAct, on_delete=models.CASCADE, verbose_name="acte médical")
    performed_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name="prix")

    def __str__(self):
        return f"{self.medical_act.name} during {self.consultation}"

class MedicalTest(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.name

class TestOrder(models.Model):
    TEST_STATUS_CHOICES = [
        ('ordered', 'Demandée'),
        ('in_progress', 'En cours'),
        ('completed', 'Terminée'),
        ('cancelled', 'Annulée'),
    ]
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE,related_name='test_orders')
    test = models.ForeignKey(MedicalTest, on_delete=models.CASCADE)
    ordered_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=TEST_STATUS_CHOICES, default='ordered')
    results = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.test.name} for {self.consultation}"

class Medicine(models.Model):
    Nom = models.CharField(max_length=255,  blank=True, null=True)
    Dci = models.CharField(max_length=255, blank=True, null=True, verbose_name="DCI")
    Classe_therapeutique = models.CharField(max_length=255, blank=True, null=True, verbose_name="classe thérapeutique")
    Classe_pharmacologique = models.CharField(max_length=255, blank=True, null=True, verbose_name="classe pharmacologique")
    Dosage = models.CharField(max_length=255, blank=True, null=True)
    Princeps = models.CharField(max_length=255, blank=True, null=True)
    Conditionnement = models.CharField(max_length=255, blank=True, null=True)
    # N_denregistrement = models.CharField(max_length=255, blank=True, null=True)
    Laboratoire = models.CharField(max_length=255, blank=True, null=True)
    Fome_galenique = models.CharField(max_length=255, blank=True, null=True, verbose_name="forme galénique")
    # Liste = models.CharField(max_length=255, blank=True, null=True)
    Prix = models.CharField(max_length=255, blank=True, null=True)
    # PDF_Link = models.URLField(blank=True, null=True)
    # Image_Link = models.URLField(blank=True, null=True)
    Type = models.CharField(max_length=255, blank=True, null=True)
    # Pays = models.CharField(max_length=255, blank=True, null=True)
    Remboursable = models.CharField(max_length=255, blank=True, null=True)
    registration_number = models.CharField("numéro d'enregistrement", max_length=100, blank=True, db_index=True)
    withdrawn_at = models.DateField(
        "retiré du marché le", blank=True, null=True,
        help_text="Un médicament retiré n'est plus proposé. Les anciennes ordonnances le gardent.")

    def __str__(self):
        return self.Nom
    
class ECG(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='ecgs', null=True, blank=True)
    RHYTHM_CHOICES = [
        ('sinus', 'Sinusal'),
        ('af', 'Fibrillation atriale'),
        ('flutter', 'Flutter atrial'),
        ('junctional', 'Jonctionnel'),
        ('paced', 'Électro-entraîné'),
        ('other', 'Autre'),
    ]
    AXIS_CHOICES = [
        ('normal', 'Normal'),
        ('left', 'Dévié à gauche'),
        ('right', 'Dévié à droite'),
        ('extreme', 'Extrême'),
    ]
    ecg_pdf = models.FileField(upload_to='ecg_pdfs/', blank=True, null=True, validators=[validate_medical_file])
    rhythm = models.CharField("rythme", max_length=12, choices=RHYTHM_CHOICES, blank=True, default='')
    rate = models.PositiveSmallIntegerField("fréquence (/min)", blank=True, null=True)
    axis = models.CharField("axe", max_length=10, choices=AXIS_CHOICES, blank=True, default='')
    pr = models.PositiveSmallIntegerField("PR (ms)", blank=True, null=True)
    qrs = models.PositiveSmallIntegerField("QRS (ms)", blank=True, null=True)
    qt = models.PositiveSmallIntegerField("QT mesuré (ms)", blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"ECG for {self.consultation}" if self.consultation else "ECG (No Consultation)"

    @property
    def qtc(self):
        """QT corrigé par la formule de Fridericia, ou None."""
        return round(self.qt / (60 / self.rate) ** (1 / 3)) if self.qt and self.rate else None

    @property
    def findings(self):
        """[(mesure, valeur, anomalie ou ''), …] : seulement ce qui est renseigné."""
        rows = []
        if self.rhythm:
            rows.append(('Rythme', self.get_rhythm_display(), ''))
        if self.rate:
            rows.append(('Fréquence', f"{self.rate}/min", ''))
        if self.axis:
            rows.append(('Axe', self.get_axis_display(), ''))
        if self.pr:
            rows.append(('PR', f"{self.pr} ms", 'long' if self.pr > 200 else 'court' if self.pr < 120 else ''))
        if self.qrs:
            rows.append(('QRS', f"{self.qrs} ms", 'large' if self.qrs >= 120 else ''))
        if self.qtc:
            # Seuils AHA/ACCF/HRS 2009. Un QRS large allonge le QT : le seuil ne s'applique plus tel quel.
            gender = self.consultation.patient.gender if self.consultation else ''
            limit = 460 if gender == 'female' else 450
            abnormal = 'très allongé' if self.qtc >= 500 else 'allongé' if self.qtc >= limit else ''
            if abnormal and self.qrs and self.qrs >= 120:
                abnormal += ', à interpréter avec le QRS large'
            rows.append(('QTc', f"{self.qtc} ms", abnormal))
        elif self.qt:
            rows.append(('QT', f"{self.qt} ms", ''))
        return rows

    @property
    def summary(self):
        return ', '.join(f"{label} {value}{f' ({abnormal})' if abnormal else ''}" for label, value, abnormal in self.findings)


class ConsultationFile(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='files')
    file = models.FileField(upload_to='consultation_files/', validators=[validate_medical_file])
    description = models.TextField(blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"File for {self.consultation} - {self.file.name}"
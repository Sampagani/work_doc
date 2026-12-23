"""Carnet de confrères, lettres d'orientation, certificats et leurs modèles."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from billing.models import Counter
from medical_records.models import Consultation, Patient
from medical_records.validators import validate_medical_file

from .certificate_text import DEFAULTS, PLACEHOLDERS, fill, values_of, words_of


class Colleague(models.Model):
    """Confrère à qui l'on adresse des patients."""
    name = models.CharField("nom", max_length=150)
    speciality = models.CharField("spécialité", max_length=100, blank=True)
    phone = models.CharField("téléphone", max_length=50, blank=True)
    email = models.EmailField("e-mail", blank=True)
    address = models.CharField("adresse", max_length=255, blank=True)
    notes = models.CharField("remarques", max_length=255, blank=True)
    active = models.BooleanField("proposé dans les lettres", default=True)

    class Meta:
        ordering = ['speciality', 'name']
        verbose_name = 'confrère'

    def __str__(self):
        return ', '.join(filter(None, (self.name, self.speciality)))


class OrientationLetter(models.Model):
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orientation_letters')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='orientation_letters')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='orientation_letters')
    referral_date = models.DateField(auto_now_add=True)
    colleague = models.ForeignKey(
        Colleague, on_delete=models.SET_NULL, blank=True, null=True, related_name='letters', verbose_name="confrère")
    # Copie : la lettre garde son destinataire même si le carnet change.
    recipient = models.CharField("destinataire", max_length=400, blank=True, editable=False)
    patient_age = models.IntegerField(blank=True, null=True, verbose_name="âge du patient")
    atcds = models.TextField(blank=True, null=True, verbose_name="Antécédents")
    motif = models.TextField(blank=True, null=True, verbose_name="Motif", default="Motif d'orientation")
    object_of_orientation = models.TextField(verbose_name="Objet de l'orientation", default="À préciser")
    with_treatment = models.BooleanField("traitement en cours", default=False)
    with_analyses = models.BooleanField("derniers résultats d'analyses", default=False)
    with_ecg = models.BooleanField("dernier ECG", default=False)
    # Éléments joints, copiés à l'enregistrement : la lettre ne change pas avec le dossier.
    attached = models.JSONField(default=dict, blank=True, editable=False)
    reply_expected = models.BooleanField("réponse attendue", default=False)
    replied_on = models.DateField("réponse reçue le", blank=True, null=True)
    reply_text = models.TextField("réponse du confrère", blank=True)
    reply_file = models.FileField(
        "courrier reçu", upload_to='letter_replies/', blank=True, validators=[validate_medical_file])
    reply_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Orientation Letter for {self.patient} on {self.referral_date}"

    class Meta:
        ordering = ['-referral_date']

    @property
    def reply_state(self):
        return 'received' if self.replied_on else 'waiting' if self.reply_expected else ''

    @property
    def days_waiting(self):
        return (timezone.localdate() - self.referral_date).days


class CertificateTemplate(models.Model):
    """Modèle de certificat, modifiable dans l'application."""
    kind = models.CharField(max_length=20, default='other', editable=False)
    name = models.CharField("nom du modèle", max_length=100, unique=True)
    title = models.CharField("titre imprimé", max_length=100, default='CERTIFICAT MÉDICAL')
    body = models.TextField("texte", max_length=5000)
    centered = models.BooleanField("texte centré", default=False)
    active = models.BooleanField("proposé dans la liste", default=True)
    position = models.PositiveSmallIntegerField(default=100, editable=False)

    class Meta:
        ordering = ['position', 'name']
        verbose_name = 'modèle de certificat'
        verbose_name_plural = 'modèles de certificat'

    def __str__(self):
        return self.name

    def clean(self):
        unknown = [word for word in words_of(self.body) if word not in PLACEHOLDERS]
        if unknown:
            raise ValidationError({'body': "Mot inconnu : " + ', '.join(f'{{{word}}}' for word in unknown)})


class MedicalCertificate(models.Model):
    CERTIFICATE_TYPE_CHOICES = [
        ('general', 'Certificat médical général'),
        ('sick_leave', 'Arrêt de travail'),
        ('chronic_illness', 'Maladie chronique'),
        ('good_heart', 'Bonne santé cardiaque'),
        ('no_contraindication', 'Absence de contre-indication'),
        ('return_work', 'Reprise du travail'),
        ('other', 'Autre certificat'),
    ]

    number = models.CharField("numéro", max_length=20, unique=True, null=True, editable=False)
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='medical_certificates')
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='medical_certificates')
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='medical_certificates')
    certificate_date = models.DateField(auto_now_add=True)
    certificate_type = models.CharField(max_length=20, choices=CERTIFICATE_TYPE_CHOICES, default='general', verbose_name="type de certificat")
    template = models.ForeignKey(
        CertificateTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='certificates',
        verbose_name="modèle")
    # Copies : changer un modèle ne change aucun certificat déjà écrit.
    name = models.CharField(max_length=100, blank=True, editable=False)
    title = models.CharField(max_length=100, blank=True, editable=False)
    text = models.TextField(blank=True, editable=False)
    centered = models.BooleanField(default=False, editable=False)
    # Avant la numérotation, on ne sait pas si un original est déjà sorti.
    printed_before = models.BooleanField(default=False, editable=False)
    cancelled_at = models.DateTimeField("annulé le", blank=True, null=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    cancel_reason = models.CharField("motif de l'annulation", max_length=255, blank=True)

    # Common Fields
    diagnosis = models.TextField(blank=True, null=True, verbose_name="diagnostic")
    notes = models.TextField(blank=True, null=True)

    # Sick Leave Specific Fields
    sick_leave_start_date = models.DateField(blank=True, null=True, verbose_name="Date de début ou de reprise")
    sick_leave_end_date = models.DateField(blank=True, null=True, verbose_name="Date de fin")
    sick_leave_reason = models.TextField(blank=True, null=True, verbose_name="Motif de l'arrêt")

    # Chronic Illness Specific Fields
    chronic_illness_pathology = models.TextField(blank=True, null=True, verbose_name="Maladie chronique")
    chronic_illness_treatments = models.TextField(blank=True, null=True, verbose_name="Traitements")
    number_of_day = models.IntegerField(blank=True, null=True, verbose_name="Nombre de jours")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        # Le premier et le dernier jour comptent.
        self.number_of_day = None
        if self.sick_leave_start_date and self.sick_leave_end_date:
            self.number_of_day = (self.sick_leave_end_date - self.sick_leave_start_date).days + 1
        with transaction.atomic():
            if not self.number:
                year = timezone.localdate().year
                self.number = f"{year}-{Counter.next(f'certificat-{year}'):04d}"
            super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.label} for {self.patient} on {self.certificate_date}"

    class Meta:
        ordering = ['-certificate_date']

    @property
    def label(self):
        return self.name or self.get_certificate_type_display()

    @property
    def printed(self):
        """(titre, texte, centré). Un certificat d'avant les modèles garde le texte d'origine."""
        if self.text:
            return self.title, self.text, self.centered
        _, title, body, centered = DEFAULTS.get(self.certificate_type, DEFAULTS['general'])
        return title, fill(body, values_of(self, self.certificate_date or timezone.localdate())), centered

    def write_from(self, template):
        """Copie le texte du modèle, rempli avec les champs du certificat."""
        if self.sick_leave_start_date and self.sick_leave_end_date:
            self.number_of_day = (self.sick_leave_end_date - self.sick_leave_start_date).days + 1
        self.template, self.certificate_type = template, template.kind
        self.name, self.title, self.centered = template.name, template.title, template.centered
        self.text = fill(template.body, values_of(self, self.certificate_date or timezone.localdate()))

    @property
    def is_issued(self):
        """Déjà imprimé : son texte ne change plus."""
        from documents.models import DocumentPrint
        return self.printed_before or DocumentPrint.objects.filter(
            document__kind='certificate', document__record_id=self.pk).exists()

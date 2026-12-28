from datetime import datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

WEEKDAYS = [
    (0, 'Lundi'), (1, 'Mardi'), (2, 'Mercredi'), (3, 'Jeudi'),
    (4, 'Vendredi'), (5, 'Samedi'), (6, 'Dimanche'),
]


HEADER_LEFT = "{cabinet}\n{adresse}\nTél. : {telephone}"
HEADER_RIGHT = "Dr {medecin}\n{specialite}\nN° d'ordre : {ordre}"


def default_opening_time():
    return settings.CLINIC_OPENING_TIME


def default_closing_time():
    return settings.CLINIC_CLOSING_TIME


def default_closed_weekdays():
    return sorted(settings.CLINIC_CLOSED_WEEKDAYS)


class ClinicSettings(models.Model):
    """Réglages du cabinet : une seule ligne, lue avec ClinicSettings.load()."""
    name = models.CharField('nom du cabinet', max_length=150, blank=True)
    address = models.CharField('adresse', max_length=255, blank=True)
    phone = models.CharField('téléphone', max_length=100, blank=True)
    logo = models.ImageField('logo', upload_to='cabinet/', blank=True)
    print_header = models.BooleanField(
        "imprimer l'en-tête du cabinet", default=False,
        help_text="En haut des ordonnances, analyses, lettres et certificats. "
                  "À laisser décoché si votre papier porte déjà un en-tête. Les factures et les reçus l'ont toujours.")
    header_left = models.TextField('texte à gauche', max_length=300, blank=True, default=HEADER_LEFT)
    header_right = models.TextField('texte à droite', max_length=300, blank=True, default=HEADER_RIGHT)
    logo_position = models.CharField(
        'place du logo', max_length=6, choices=[('left', 'À gauche'), ('center', 'Au centre')], default='left')
    header_image = models.ImageField(
        "image à la place de l'en-tête", upload_to='cabinet/', blank=True,
        help_text="Un en-tête déjà dessiné, par exemple en français et en arabe. Il remplace le logo et les deux textes.")
    print_footer = models.BooleanField('imprimer le pied de page', default=True)
    footer_text = models.TextField(
        'texte du pied de page', max_length=300, blank=True, help_text="En bas de chaque page, au centre.")
    footer_image = models.ImageField(
        'image à la place du pied de page', upload_to='cabinet/', blank=True)
    paper_format = models.CharField(
        "format du papier", max_length=2, choices=[('A5', 'A5'), ('A4', 'A4')], default='A5')
    public_url = models.URLField(
        "adresse Internet de l'application", blank=True,
        help_text="Par exemple https://cabinet.example.dz. Laissez vide tant que l'application n'est pas en ligne : "
                  "elle sert au QR code qui permet à un pharmacien de vérifier un document.")
    consent_text = models.TextField(
        "texte du consentement aux données de santé", blank=True, max_length=5000,
        help_text="Proposé pour chaque nouveau patient. À faire valider selon la loi de votre pays. "
                  "Vide : texte fourni par l'application.")
    legal_ids = models.CharField(
        'identifiants à imprimer sur les factures', max_length=255, blank=True,
        help_text="Par exemple : n° d'ordre, NIF, NIS, article d'imposition. Voyez avec votre comptable.")
    auto_missed = models.BooleanField(
        "marquer « manqué » en fin de journée", default=True,
        help_text="Un rendez-vous sans consultation ce jour-là devient « Manqué » après la fermeture.")
    opening_time = models.TimeField('ouverture', default=default_opening_time)
    closing_time = models.TimeField('fermeture', default=default_closing_time)
    closed_weekdays = models.JSONField('jours fermés', default=default_closed_weekdays, blank=True)
    first_weekday = models.PositiveSmallIntegerField(
        "premier jour de la semaine dans l'agenda", choices=WEEKDAYS, default=5)
    appointment_minutes = models.PositiveSmallIntegerField(
        "durée d'un rendez-vous (minutes)", default=20,
        validators=[MinValueValidator(5), MaxValueValidator(240)])
    require_two_factor = models.BooleanField(
        "double authentification obligatoire pour les médecins et les administrateurs", default=False,
        help_text="À cocher avant toute mise en ligne. Chacun associera son téléphone à sa prochaine page.")
    staff_discount_percent = models.PositiveSmallIntegerField(
        "remise maximale sans le médecin (%)", default=10, validators=[MaxValueValidator(100)],
        help_text="Pour la secrétaire, l'infirmier et le comptable, en pourcentage du total de la facture. "
                  "0 : seul un médecin ou l'administrateur accorde une remise. 100 : pas de limite.")
    show_obstetrics = models.BooleanField(
        "afficher les antécédents obstétricaux", default=True,
        help_text="Dans les antécédents, sauf pour les hommes. Décochez si votre spécialité n'en a pas besoin.")

    class Meta:
        verbose_name = 'réglages du cabinet'
        verbose_name_plural = 'réglages du cabinet'

    def __str__(self):
        return self.name or 'Réglages du cabinet'

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def clean(self):
        # Sans un seul créneau possible dans la semaine, la recherche d'un créneau libre ne finirait jamais.
        if len(set(self.closed_weekdays or [])) >= 7:
            raise ValidationError({'closed_weekdays': 'Laissez au moins un jour ouvert.'})
        if self.opening_time and self.closing_time and self.appointment_minutes:
            day = datetime.min
            opening = datetime.combine(day, self.opening_time)
            closing = datetime.combine(day, self.closing_time)
            if opening + self.appointment_duration > closing:
                raise ValidationError({
                    'closing_time': "La fermeture doit laisser le temps d'au moins un rendez-vous après l'ouverture."})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @property
    def appointment_duration(self):
        return timedelta(minutes=self.appointment_minutes)

# accounts/models.py
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.utils import timezone
from simple_history.models import HistoricalRecords 

from .pictures import validate_picture


class UserProfile(AbstractUser):
    USER_TYPE_CHOICES = [
        ('doctor', 'Médecin'),
        ('replacement', 'Médecin remplaçant'),
        ('nurse', 'Infirmier'),
        ('secretary', 'Secrétaire'),
        ('accountant', 'Comptable'),
        ('patient', 'Patient'),
    ]
    user_type = models.CharField(max_length=20, choices=USER_TYPE_CHOICES, default='patient', verbose_name="rôle")
    profile_image = models.ImageField(upload_to='profile_images/', blank=True, null=True, verbose_name="photo")
    phone_number = models.CharField(max_length=20, blank=True, null=True, verbose_name="téléphone")
    address = models.CharField(max_length=255, blank=True, null=True, verbose_name="adresse")
    social_media_accounts = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()
    
    groups = models.ManyToManyField(
        'auth.Group',
        verbose_name='groups',
        blank=True,
        help_text='The groups this user belongs to. A user will get all permissions granted to each of their groups.',
        related_name="user_profiles_groups", # Added related_name
        related_query_name="user_profile",
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        verbose_name='user permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        related_name="user_profiles_permissions", # Added related_name
        related_query_name="user_profile",
    )
    
    def __str__(self):
        return self.username

    @property
    def display_name(self):
        return self.get_full_name() or self.username

class Doctor(models.Model):
    user_profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE, primary_key=True, related_name='doctor_profile')
    speciality = models.CharField(max_length=100, verbose_name="spécialité")
    order_number = models.CharField("numéro d'ordre", max_length=50, blank=True)
    stamp_image = models.ImageField(
        "cachet", upload_to='signatures/', blank=True, validators=[validate_picture],
        help_text="Image PNG ou JPEG, de préférence sur fond transparent ou blanc.")
    signature_image = models.ImageField(
        "signature", upload_to='signatures/', blank=True, validators=[validate_picture],
        help_text="Image PNG ou JPEG. Seul ce médecin peut l'ouvrir.")
    staff_may_sign = models.BooleanField(
        "l'équipe peut imprimer mon cachet et ma signature", default=False,
        help_text="Décoché : ils ne sont ajoutés que si le médecin imprime lui-même.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()
    
    def __str__(self):
        return f"Dr. {self.user_profile.first_name} {self.user_profile.last_name}"
    


class Secretary(models.Model):
    user_profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE, primary_key=True, related_name='secretary_profile')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()
    
    def __str__(self):
        return f"Secretary {self.user_profile.first_name} {self.user_profile.last_name}"


class TwoFactor(models.Model):
    """Téléphone associé à un compte. Sans date de confirmation, la double authentification n'est pas active."""
    user = models.OneToOneField(UserProfile, on_delete=models.CASCADE, related_name='two_factor')
    secret = models.CharField(max_length=32)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_step = models.BigIntegerField(default=0)  # un code déjà utilisé est refusé
    recovery_codes = models.JSONField(default=list)  # empreintes seulement


class LoginFailure(models.Model):
    """Échec de connexion, gardé un jour, pour bloquer les essais répétés."""
    username = models.CharField(max_length=150)
    ip_address = models.CharField(max_length=45, blank=True)
    failed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"{self.username} ({self.failed_at:%d/%m/%Y %H:%M})"


class AccessLog(models.Model):
    """Qui a ouvert, modifié ou imprimé quel dossier, et quand."""
    ACTION_CHOICES = [
        ('view', 'Ouverture'),
        ('change', 'Modification'),
        ('print', 'Impression'),
        ('file', 'Ouverture de fichier'),
        ('delete', 'Suppression'),
        ('export', 'Export'),
        ('denied', 'Accès refusé'),
    ]
    at = models.DateTimeField('date', auto_now_add=True, db_index=True)
    user = models.ForeignKey(
        UserProfile, on_delete=models.SET_NULL, null=True, related_name='access_logs', verbose_name='compte')
    # Copies : le journal reste lisible après la suppression du compte ou du patient.
    username = models.CharField('utilisateur', max_length=150)
    patient_id = models.BigIntegerField('n° patient', db_index=True)
    patient_name = models.CharField('patient', max_length=255)
    action = models.CharField('action', max_length=10, choices=ACTION_CHOICES)
    page = models.CharField('page', max_length=100)
    detail = models.CharField('détail', max_length=50, blank=True)
    ip_address = models.GenericIPAddressField('adresse IP', null=True, blank=True)

    class Meta:
        ordering = ['-at', '-pk']
        verbose_name = "accès à un dossier"
        verbose_name_plural = "journal d'accès"

    def __str__(self):
        return f"{self.at:%d/%m/%Y %H:%M} {self.username} : {self.get_action_display()} {self.patient_name}"

import datetime
from pathlib import Path

from django.conf import settings
from django.db import models


class BackupSettings(models.Model):
    """Réglages des sauvegardes : une seule ligne, lue avec BackupSettings.load()."""
    # La clé est gardée ici pour les sauvegardes automatiques. Elle doit aussi exister sur papier, hors de ce poste.
    key = models.CharField(max_length=60, blank=True, editable=False)
    key_confirmed = models.BooleanField(default=False, editable=False)
    automatic = models.BooleanField("sauvegarde automatique chaque jour", default=True)
    hour = models.TimeField(
        "à partir de", default=datetime.time(18, 0),
        help_text="Si le poste est éteint à cette heure, la sauvegarde se fait au prochain démarrage.")
    folder = models.CharField(
        "dossier sur ce poste", max_length=500, blank=True,
        help_text="Vide : dossier « sauvegardes » de l'application.")
    second_folder = models.CharField(
        "dossier de la copie hors du cabinet", max_length=500, blank=True,
        help_text="Disque externe que vous emportez, ou dossier synchronisé (OneDrive, Google Drive…). "
                  "Le fichier est chiffré : personne ne le lit sans la clé.")

    class Meta:
        verbose_name = 'réglages des sauvegardes'
        verbose_name_plural = 'réglages des sauvegardes'

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


class Backup(models.Model):
    STATUS_CHOICES = [('running', 'En cours'), ('ok', 'Réussie et vérifiée'), ('failed', 'Échec')]
    COPY_CHOICES = [('', 'Pas de second dossier'), ('ok', 'Copiée'), ('failed', 'Copie impossible')]
    started_at = models.DateTimeField('date', auto_now_add=True, db_index=True)
    finished_at = models.DateTimeField('fin', null=True, blank=True)
    automatic = models.BooleanField('automatique', default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    status = models.CharField('état', max_length=10, choices=STATUS_CHOICES, default='running')
    message = models.CharField('message', max_length=500, blank=True)
    file_name = models.CharField('fichier', max_length=100, blank=True)
    folder = models.CharField(max_length=500, blank=True)
    size = models.BigIntegerField('taille', default=0)
    patients = models.PositiveIntegerField('patients', default=0)
    files = models.PositiveIntegerField('fichiers', default=0)
    copy_status = models.CharField('copie', max_length=10, choices=COPY_CHOICES, blank=True, default='')
    copy_folder = models.CharField(max_length=500, blank=True)
    tested_at = models.DateTimeField('dernier test', null=True, blank=True)
    test_ok = models.BooleanField(default=False)
    test_message = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['-started_at', '-pk']
        verbose_name = 'sauvegarde'
        verbose_name_plural = 'sauvegardes'

    def __str__(self):
        return f"Sauvegarde du {self.started_at:%d/%m/%Y %H:%M}"

    @property
    def path(self):
        return Path(self.folder) / self.file_name if self.file_name else None

    @property
    def on_disk(self):
        return bool(self.path and self.path.is_file())


class TaskLock(models.Model):
    """Empêche deux programmes de faire le même travail automatique en même temps."""
    name = models.CharField(max_length=30, unique=True)
    locked_until = models.DateTimeField()

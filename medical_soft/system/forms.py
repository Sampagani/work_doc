import os
from pathlib import Path

from django import forms
from django.conf import settings

from .models import BackupSettings


class BackupSettingsForm(forms.ModelForm):
    class Meta:
        model = BackupSettings
        fields = ['automatic', 'hour', 'folder', 'second_folder']
        widgets = {'hour': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
                   'folder': forms.TextInput(attrs={'placeholder': str(settings.BACKUP_FOLDER)}),
                   'second_folder': forms.TextInput(attrs={'placeholder': r'E:\Sauvegardes'})}

    def _folder(self, name):
        text = self.cleaned_data[name].strip().strip('"')
        if not text:
            return ''
        path = Path(text)
        if not path.is_absolute():
            raise forms.ValidationError(r"Écrivez le chemin complet, par exemple E:\Sauvegardes.")
        if not path.is_dir():
            raise forms.ValidationError("Ce dossier n'existe pas. Créez-le ou branchez le disque.")
        path = path.resolve()
        for private in (Path(settings.MEDIA_ROOT), Path(settings.STATIC_ROOT)):
            if private.resolve() in (path, *path.parents):
                raise forms.ValidationError("Choisissez un dossier hors des fichiers de l'application.")
        if not os.access(path, os.W_OK):
            raise forms.ValidationError("L'application ne peut pas écrire dans ce dossier.")
        return str(path)

    def clean_folder(self):
        return self._folder('folder')

    def clean_second_folder(self):
        return self._folder('second_folder')

    def clean(self):
        data = super().clean()
        first = Path(data.get('folder') or settings.BACKUP_FOLDER).resolve()
        if data.get('second_folder') and Path(data['second_folder']) == first:
            self.add_error('second_folder', "Choisissez un autre dossier que le premier.")
        return data

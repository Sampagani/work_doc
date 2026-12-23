"""Page « Sauvegardes », réservée à l'administrateur (voir accounts/permissions.py)."""
from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import connection
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.audit import note_export

from .backup import BackupError, backup_state, main_folder, make_backup, run_test
from .crypto import clean_key, new_key
from .forms import BackupSettingsForm
from .models import Backup, BackupSettings


def _page(request, form=None, shown_key='', status=200):
    config = BackupSettings.load()
    return render(request, 'system/backups.html', {
        'config': config, 'form': form or BackupSettingsForm(instance=config), 'shown_key': shown_key,
        'state': backup_state(), 'folder': main_folder(config),
        'page_obj': Paginator(Backup.objects.select_related('created_by'), 20).get_page(request.GET.get('page')),
        'database': 'PostgreSQL' if connection.vendor == 'postgresql' else 'SQLite',
        'development': settings.DEBUG}, status=status)


def backups(request):
    if request.method == 'POST':
        form = BackupSettingsForm(request.POST, instance=BackupSettings.load())
        if form.is_valid():
            form.save()
            messages.success(request, "Réglages enregistrés.")
            return redirect('system:backups')
        messages.error(request, "Corrigez les erreurs ci-dessous.")
        return _page(request, form)
    return _page(request)


@never_cache
@require_POST
def key_create(request):
    config = BackupSettings.load()
    if config.key:
        messages.error(request, "La clé existe déjà.")
        return redirect('system:backups')
    config.key = new_key()
    config.save()
    note_export(request, 'clé de sauvegarde créée')
    return _page(request, shown_key=config.key)


@never_cache
@require_POST
def key_show(request):
    if not request.user.check_password(request.POST.get('password', '')):
        messages.error(request, "Mot de passe incorrect.")
        return redirect('system:backups')
    note_export(request, 'clé de sauvegarde affichée')
    return _page(request, shown_key=BackupSettings.load().key)


@require_POST
def key_confirm(request):
    config = BackupSettings.load()
    if config.key and clean_key(request.POST.get('key')) == clean_key(config.key):
        config.key_confirmed = True
        config.save()
        messages.success(request, "Clé notée. Gardez le papier hors du cabinet.")
    else:
        messages.error(request, "Ce n'est pas la bonne clé. Recopiez-la depuis votre papier.")
    return redirect('system:backups')


@require_POST
def backup_now(request):
    try:
        backup = make_backup(request.user)
    except BackupError as error:
        messages.error(request, str(error))
        return redirect('system:backups')
    if backup.status != 'ok':
        messages.error(request, f"Sauvegarde impossible : {backup.message}")
    else:
        messages.success(request, "Sauvegarde faite et vérifiée.")
        if backup.copy_status == 'failed':
            messages.warning(request, backup.message)
    return redirect('system:backups')


@require_POST
def backup_test(request, backup_id):
    backup = get_object_or_404(Backup, pk=backup_id, status='ok')
    if run_test(backup):
        messages.success(request, f"Test réussi : {backup.test_message}")
    else:
        messages.error(request, f"Test en échec : {backup.test_message}")
    return redirect('system:backups')


def backup_download(request, backup_id):
    backup = get_object_or_404(Backup, pk=backup_id, status='ok')
    if not backup.on_disk:
        raise Http404
    note_export(request, 'sauvegarde chiffrée téléchargée')
    return FileResponse(backup.path.open('rb'), as_attachment=True, filename=backup.file_name)
